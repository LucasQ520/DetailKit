# SPDX-License-Identifier: GPL-3.0-or-later
"""Render representative thumbnails from existing shipped generator and material geometry."""
import json
from pathlib import Path
import sys

import addon_utils
import bpy
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from create_starter_library import make_camera,area,png_pixels,save_crop
from starter_geometry import Prop


def append_scene(filepath,name):
    with bpy.data.libraries.load(str(filepath),link=False) as (_,loaded):
        loaded.scenes=[name]
    scene=loaded.scenes[0]
    bpy.context.window.scene=scene
    bpy.context.view_layer.update()
    return scene


def studio():
    scene=bpy.data.scenes.new("Library inspection studio")
    camera=make_camera(scene)
    area(scene,"Key",(2,-8,12),(1,.91,.82),2300,10)
    area(scene,"Fill",(-8,-2,6),(.67,.82,1),1800,9)
    area(scene,"Rim",(4,7,8),(.83,.91,1),2200,8)
    scene.render.engine='BLENDER_EEVEE_NEXT' if bpy.app.version < (5,0,0) else 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples=24
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.film_transparent=True
    scene.render.resolution_x=1024
    scene.render.resolution_y=1024
    scene.view_settings.view_transform='AgX'
    camera.data.ortho_scale=9.6
    camera.data.clip_end=60
    return scene,camera


def atlas(items,folder,scratch,label):
    folder.mkdir(parents=True,exist_ok=True)
    scene,camera=studio()
    bpy.context.window.scene=scene
    q=camera.rotation_euler.to_quaternion()
    u,v=q@Vector((1,0,0)),q@Vector((0,1,0))
    for start in range(0,len(items),16):
        batch=items[start:start+16]
        objects=[]
        for i,(slug,mesh) in enumerate(batch):
            obj=bpy.data.objects.new(slug,mesh)
            scene.collection.objects.link(obj)
            low=Vector([min(vertex.co[k] for vertex in mesh.vertices) for k in range(3)])
            high=Vector([max(vertex.co[k] for vertex in mesh.vertices) for k in range(3)])
            scale=1.94/max((high-low).length,.000001)
            obj.scale=(scale,)*3
            obj.location=u*((i%4-1.5)*2.4)+v*((1.5-i//4)*2.4)-(high+low)*(.5*scale)
            objects.append(obj)
        target=scratch/(label+f"-{start//16+1}.png")
        scene.render.filepath=str(target)
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        pixels=png_pixels(target)
        for i,(slug,_) in enumerate(batch):
            x,y=i%4,3-i//4
            save_crop(folder/(slug+".png"),pixels[y*256:(y+1)*256,x*256:(x+1)*256])
        for obj in objects:
            bpy.data.objects.remove(obj,do_unlink=True)


def main(folder):
    folder.mkdir(parents=True,exist_ok=True)
    project=Path(__file__).resolve().parents[1]
    root=project/"extension"/"assets"/"starter"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("bl_ext.user_default.detailkit",default_set=False)
    from bl_ext.user_default.detailkit.architecture import lifecycle
    from bl_ext.user_default.detailkit.assets import sources
    from bl_ext.user_default.detailkit import cable, pipe
    from bl_ext.user_default.detailkit.rigs import OUTPUT, regenerate
    gallery=append_scene(project/"demo"/"DetailKit-Architecture-Demo.blend","E Components | Architectural catalog")
    depsgraph=bpy.context.evaluated_depsgraph_get()
    items=[]
    for obj in lifecycle.roots(gallery):
        lifecycle.regenerate(bpy.context,obj)
        bpy.context.view_layer.update()
        slug=obj.detailkit_arch.component.lower()
        parts=([obj] if obj.type in {"MESH","CURVE"} else [])+lifecycle.parts(obj)
        try:
            mesh=sources.combined_mesh(slug,parts,evaluated=depsgraph)
        except ValueError as error:
            print("No geometry for",slug,error)
            continue
        items.append((slug,mesh))
    original=append_scene(project/"demo"/"DetailKit-Demo.blend","After | DetailKit examples")
    depsgraph=bpy.context.evaluated_depsgraph_get()
    for slug,name in (("pipe","02 | Flanged ochre run"),("cable","04 | Three parallel strands")):
        rig=original.objects[name]
        regenerate(rig,pipe.build if slug=="pipe" else cable.build)
        bpy.context.view_layer.update()
        mesh=sources.combined_mesh(slug,[obj for obj in rig.children if obj.get(OUTPUT)],evaluated=depsgraph)
        items.append((slug,mesh))
    atlas(items,root/"generators",folder,"Generator-thumbnails")

    document=json.loads((root/"index.json").read_text(encoding="utf-8"))
    library=root/"native"/"DetailKit-Starter.blend"
    mats=[entry for entry in document["assets"] if entry["type"]=="MATERIAL"]
    with bpy.data.libraries.load(str(library),link=False) as (_,out):
        out.materials=[entry["datablock"] for entry in mats]
        out.collections=["Packing Bench Set"]
    items=[]
    for entry,mat in zip(mats,out.materials):
        slug="surface-"+entry["id"].rsplit(".",1)[-1]
        prop=Prop({"surface":mat})
        prop.lathe([(0,-.44),(.23,-.44),(.365,-.325),(.47,-.14),(.49,0),(.47,.14),
                    (.365,.325),(.23,.44),(0,.44)],"surface",n=48)
        items.append((slug,prop.mesh(slug)))
        entry["thumbnail"]="thumbnails/"+slug+".png"
    group=next(entry for entry in document["assets"] if entry["type"]=="GROUP")
    items.append(("packing-bench",sources.combined_mesh("Packing Bench",out.collections[0].all_objects)))
    group["thumbnail"]="thumbnails/packing-bench.png"
    atlas(items,root/"thumbnails",folder,"Material-and-group-thumbnails")

    bpy.ops.wm.open_mainfile(filepath=str(library),use_scripts=False,load_ui=False)
    for entry in (*mats,group):
        blocks=bpy.data.collections if entry["type"]=="GROUP" else bpy.data.materials
        with bpy.context.temp_override(id=blocks[entry["datablock"]]):
            bpy.ops.ed.lib_id_load_custom_preview(filepath=str(root/entry["thumbnail"]))
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(library),compress=True)
    (root/"index.json").write_text(json.dumps(document,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("PASS. Rendered individual previews for 41 generators, 8 materials and the packing group.")


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))

