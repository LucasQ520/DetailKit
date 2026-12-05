# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture artist-owned models into the durable user library without modifying their originals."""
import os
from pathlib import Path
from uuid import uuid4

import bpy
from mathutils import Matrix, Vector

from . import catalog, sources

VISIBLE_TYPES={"MESH","CURVE","SURFACE","FONT","META"}
USER_CATALOG="b9e22807-503b-483d-b03d-5870852e970d"


def bounds(meshes):
    coordinates=[vertex.co for mesh in meshes for vertex in mesh.vertices]
    if not coordinates:
        raise ValueError("The selected objects have no usable surface geometry.")
    low=Vector([min(co[i] for co in coordinates) for i in range(3)])
    high=Vector([max(co[i] for co in coordinates) for i in range(3)])
    return low,high


def thumbnail(context, mesh, filepath):
    """Render an Eevee inspection thumbnail in a disposable scene."""
    scene=bpy.data.scenes.new("DetailKit Thumbnail")
    window=context.window
    previous=window.scene
    assets=[]
    lights=[]
    cam_data=bpy.data.cameras.new("DetailKit Thumbnail Camera")
    obj=bpy.data.objects.new("DetailKit Thumbnail Object",mesh)
    camera=bpy.data.objects.new("DetailKit Thumbnail Camera",cam_data)
    assets.extend((obj,camera))
    scene.collection.objects.link(obj)
    scene.collection.objects.link(camera)
    low,high=bounds([mesh])
    size=max((high-low).length,.01)
    center=(high+low)*.5
    camera.location=center+Vector((2,-3,2.2))*size
    camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.type='ORTHO'
    camera.data.ortho_scale=size*1.13
    camera.data.clip_end=max(50,20*size)
    camera.data.clip_start=max(.001,size/200)
    scene.camera=camera
    for name,position,power,color in (("Softbox",(1,-3,5),900,(1,.89,.74)),
                                      ("Fill",(-4,-1,1.5),420,(.66,.82,1)),
                                      ("Rim",(2,4,3),690,(1,.94,.87))):
        light=bpy.data.lights.new("DetailKit "+name,'AREA')
        lights.append(light)
        light.energy=power*size*size
        light.color=color
        light.size=2.7*size
        spot=bpy.data.objects.new(light.name,light)
        assets.append(spot)
        scene.collection.objects.link(spot)
        spot.location=center+Vector(position)*size
        spot.rotation_euler=(center-spot.location).to_track_quat('-Z','Y').to_euler()
    world=bpy.data.worlds.new("DetailKit Thumbnail World")
    scene.world=world
    world.use_nodes=True
    world.node_tree.nodes["Background"].inputs[0].default_value=(.34,.38,.45,1)
    world.node_tree.nodes["Background"].inputs[1].default_value=.6
    scene.render.engine='BLENDER_EEVEE_NEXT' if bpy.app.version < (5,0,0) else 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples=12
    scene.render.film_transparent=True
    scene.render.resolution_x=scene.render.resolution_y=192
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.filepath=str(filepath)
    scene.render.threads_mode='FIXED'
    scene.render.threads=4
    try:
        window.scene=scene
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
    finally:
        window.scene=previous
        bpy.data.scenes.remove(scene)
        for item in assets:
            bpy.data.objects.remove(item,do_unlink=True)
        bpy.data.cameras.remove(cam_data)
        bpy.data.worlds.remove(world)
        for light in lights:
            bpy.data.lights.remove(light)


class TextureCopies:
    """Pack still-image textures on private copies when their original files exist."""
    def __init__(self):
        self.images={}
        self.groups={}
        self.materials={}
        self.missing=set()

    def visit(self,tree):
        if tree.animation_data:
            tree.animation_data_clear()
        for node in list(tree.nodes):
            if node.bl_idname=="ShaderNodeScript":
                tree.nodes.remove(node)
                continue
            image=getattr(node,"image",None)
            if image and not image.packed_file and image.source in {"FILE","TILED"}:
                if image not in self.images:
                    copy=image.copy()
                    copy.filepath=bpy.path.abspath(image.filepath,library=image.library)
                    try:
                        copy.pack()
                    except RuntimeError:
                        self.missing.add(image.name)
                    self.images[image]=copy
                node.image=self.images[image]
            child=getattr(node,"node_tree",None)
            if child:
                if child not in self.groups:
                    self.groups[child]=child.copy()
                    self.visit(self.groups[child])
                node.node_tree=self.groups[child]

    def material(self,material):
        if not material or not material.node_tree:
            return material
        if material not in self.materials:
            clone=material.copy()
            clone.animation_data_clear()
            self.visit(clone.node_tree)
            self.materials[material]=clone
        return self.materials[material]

    def cleanup(self):
        for ids,values in ((bpy.data.materials,self.materials),(bpy.data.node_groups,self.groups),(bpy.data.images,self.images)):
            for data in values.values():
                if data.users==0:
                    ids.remove(data)


def mark(data,name,description,author,tags,license_name,preview):
    data.asset_mark()
    info=data.asset_data
    info.description,info.author,info.license=description,author,license_name
    info.catalog_id=USER_CATALOG
    for tag in tags:
        info.tags.new(tag)
    with bpy.context.temp_override(id=data):
        bpy.ops.ed.lib_id_load_custom_preview(filepath=str(preview))


def native_user_dir():
    root=catalog.user_dir(True)/"native"
    root.mkdir(exist_ok=True)
    path=root/"blender_assets.cats.txt"
    if not path.exists():
        path.write_text(f"VERSION 1\n{USER_CATALOG}:My DetailKit Assets:My DetailKit Assets\n",encoding="utf-8")
    return root


def capture(context,objects,*,name,category,tags,author,license_name,description,
            is_group=False,source="Registered from a Blender scene"):
    if not (name.strip() and category.strip() and author.strip() and license_name.strip()):
        raise ValueError("Enter a name, category, author, and license or usage terms.")
    context.view_layer.update()
    depsgraph=context.evaluated_depsgraph_get()
    objects=[obj for obj in objects if obj.type in VISIBLE_TYPES and not obj.hide_render]
    if not objects:
        raise ValueError("Select an object or collection with visible mesh or curve geometry.")
    if not is_group and len(objects)!=1:
        raise ValueError("Register one model at a time, or register the selection as an object group.")
    root=catalog.user_dir(True)
    models=native_user_dir()
    previews=root/"thumbnails"
    previews.mkdir(exist_ok=True)
    slug=uuid4().hex
    location=models/(slug+".blend")
    preview=previews/(slug+".png")
    snapshots=[]
    meshes=[]
    group=None
    inspection=None
    copies=TextureCopies()
    try:
        for obj in objects:
            evaluated=obj.evaluated_get(depsgraph)
            mesh=bpy.data.meshes.new_from_object(evaluated,preserve_all_data_layers=True,depsgraph=depsgraph)
            if not mesh or not len(mesh.polygons):
                if mesh:
                    bpy.data.meshes.remove(mesh)
                continue
            meshes.append(mesh)
            mesh.name=obj.name+" · Library Mesh"
            negative=evaluated.matrix_world.to_3x3().determinant()<0
            mesh.transform(evaluated.matrix_world)
            if negative:
                mesh.flip_normals()
            for i,slot in enumerate(evaluated.material_slots):
                if i<len(mesh.materials):
                    mesh.materials[i]=copies.material(slot.material)
            mesh.update()
            snapshot=bpy.data.objects.new(obj.name if is_group else name,mesh)
            snapshots.append(snapshot)
        low,high=bounds(meshes)
        bottom=Vector(((low.x+high.x)*.5,(low.y+high.y)*.5,low.z))
        move=Matrix.Translation(-bottom)
        for mesh in meshes:
            mesh.transform(move)
        if is_group:
            group=bpy.data.collections.new(name)
            for obj in snapshots:
                group.objects.link(obj)
            inspection=sources.combined_mesh(name+" · Thumbnail",snapshots)
            data=group
        else:
            inspection=meshes[0]
            data=snapshots[0]
        thumbnail(context,inspection,preview)
        tag_list=list(dict.fromkeys(x.strip() for x in tags.replace(","," ").split() if x.strip()))[:48]
        mark(data,name,description,author,tag_list,license_name,preview)
        bpy.data.libraries.write(str(location),{data},fake_user=True,compress=True,path_remap='ABSOLUTE')
        row={"id":"user."+slug,"type":"GROUP" if is_group else "MESH","name":name,
             "description":description,"category":category,"tags":tag_list,"author":author,
             "license":license_name,"source":source,"dimensions":[round(x,6) for x in high-low],
             "file":location.relative_to(root).as_posix(),"datablock":data.name,
             "thumbnail":preview.relative_to(root).as_posix(),"variants":[]}
        catalog.edit_state(lambda state:state["assets"].append(row))
    except Exception:
        for path in (location,preview):
            if path.is_file():
                path.unlink()
        raise
    finally:
        if group is not None:
            bpy.data.collections.remove(group,do_unlink=True)
        for obj in snapshots:
            bpy.data.objects.remove(obj,do_unlink=True)
        if inspection and inspection not in meshes:
            bpy.data.meshes.remove(inspection)
        for mesh in meshes:
            if mesh.users==0:
                bpy.data.meshes.remove(mesh)
        copies.cleanup()
    return row,sorted(copies.missing)


def import_model(context,path,name,category,tags,author,license_name,description,datablock="",group=False):
    suffix=path.suffix.casefold()
    if not path.is_file():
        raise ValueError("Choose an existing Blender, OBJ, glTF or GLB file.")
    window=context.window
    previous=window.scene
    stage=bpy.data.scenes.new("DetailKit Import Inspection")
    before={obj.session_uid for obj in bpy.data.objects}
    collections={col.session_uid for col in bpy.data.collections}
    try:
        window.scene=stage
        if suffix==".blend":
            with sources.native_reader(path,assets_only=not bool(datablock)) as (available,loaded):
                key="collections" if group else "objects"
                entries=getattr(available,key)
                if datablock:
                    if datablock not in entries:
                        raise ValueError("The specified object or collection was not found.")
                    chosen=datablock
                elif len(entries)==1:
                    chosen=entries[0]
                else:
                    raise ValueError("Enter the name of an object or collection. Selection by default needs exactly one marked asset.")
                setattr(loaded,key,[chosen])
            if group:
                stage.collection.children.link(loaded.collections[0])
            else:
                stage.collection.objects.link(loaded.objects[0])
        elif suffix in {".gltf",".glb"}:
            bpy.ops.import_scene.gltf(filepath=str(path))
            group=group or len(stage.objects)>1
        elif suffix==".obj":
            bpy.ops.wm.obj_import(filepath=str(path))
            group=group or len(stage.objects)>1
        else:
            raise ValueError("Supported formats are Blender, OBJ, GLB, and glTF.")
        if not stage.objects:
            raise ValueError("The file did not produce any objects.")
        return capture(bpy.context,list(stage.objects),name=name.strip() or path.stem,
                       category=category,tags=tags,author=author,license_name=license_name,
                       description=description,is_group=group,source="Imported artist asset: "+path.name)
    finally:
        window.scene=previous
        bpy.data.scenes.remove(stage)
        for obj in list(bpy.data.objects):
            if obj.session_uid not in before and not obj.users_collection:
                bpy.data.objects.remove(obj,do_unlink=True)
        for collection in list(bpy.data.collections):
            if collection.session_uid not in collections and collection.users<=int(collection.use_fake_user):
                bpy.data.collections.remove(collection,do_unlink=True)

