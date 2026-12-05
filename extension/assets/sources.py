# SPDX-License-Identifier: GPL-3.0-or-later
"""On-demand native data loading and adapters for the existing placement planner."""
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from . import catalog
from ..placement import model


CACHE = "detailkit_library_source"
ORIGIN = "detailkit_library_origin"
NATIVE_SOURCE = "detailkit_native_source"


@contextmanager
def native_reader(path, *, trusted=False, **kwargs):
    """Read selected datablocks only. Keep Blender's auto-execute switch disabled during append."""
    if not path.is_file():
        raise ValueError(f"Missing asset source: {path.name}. Reinstall the pack or restore the source.")
    prefs=bpy.context.preferences.filepaths
    setting=prefs.use_scripts_auto_execute
    tracked=() if trusted else tuple(getattr(bpy.data,prop.identifier)
                                    for prop in bpy.data.bl_rna.properties if prop.type=='COLLECTION')
    before={block.session_uid for group in tracked for block in group if isinstance(block,bpy.types.ID)}
    if not trusted:
        prefs.use_scripts_auto_execute=False
    try:
        load=bpy.data.libraries.load
        if "reuse_local_id" in (load.__doc__ or ""):
            kwargs["reuse_local_id"]=True
        with load(str(path),link=False,**kwargs) as (available,loaded):
            dependency_listing=hasattr(available,"libraries")
            if not trusted and dependency_listing and available.libraries:
                raise ValueError("Pack and user asset files must be self-contained Blender libraries.")
            yield available,loaded
        if not trusted and not dependency_listing:
            check_legacy_dependencies(path,tracked,before)
    except (OSError,RuntimeError) as error:
        raise ValueError(f"Blender could not read {path.name}: {error}") from error
    finally:
        if not trusted:
            try:
                sanitize(tracked,before)
            finally:
                prefs.use_scripts_auto_execute=setting


def check_legacy_dependencies(path,collections,before):
    # Blender 4.5 does not expose a dependency list before appending.
    source=path.resolve()
    libraries={library for library in bpy.data.libraries if library.session_uid not in before
               and Path(bpy.path.abspath(library.filepath,library=library.parent)).resolve()!=source}
    linked={block for group in collections for block in group
            if isinstance(block,bpy.types.ID) and block.library}
    if not libraries and not linked:
        return
    fresh={block for group in collections for block in group
           if isinstance(block,bpy.types.ID) and block.session_uid not in before}
    reused_dependency=any(users & fresh for users in bpy.data.user_map(subset=linked).values())
    if libraries or linked & fresh or reused_dependency:
        bpy.data.batch_remove(ids=fresh)
        raise ValueError("Pack and user asset files must be self-contained Blender libraries.")


def sanitize(collections,before):
    for group in collections:
        for data in list(group):
            if not isinstance(data,bpy.types.ID) or data.session_uid in before or data.library:
                continue
            if isinstance(data,bpy.types.Text):
                bpy.data.texts.remove(data)
                continue
            if getattr(data,"animation_data",None):
                data.animation_data_clear()
            tree=getattr(data,"node_tree",None)
            if tree and tree.animation_data:
                tree.animation_data_clear()
            if isinstance(data,bpy.types.NodeTree):
                tree=data
            if tree:
                for node in list(tree.nodes):
                    if node.bl_idname=="ShaderNodeScript":
                        tree.nodes.remove(node)


def set_placement_rules(obj,row):
    values=catalog.rules(row)
    target=obj.detailkit_asset_rules
    for key in ("upright","align","stackable","weight","scale_min","scale_max","spacing",
                "surface","contact_offset","nest","max_height","cluster"):
        setattr(target,key,values[key])
    target.axes=values["rotation_axes"]
    target.library_modes=",".join(values["modes"])
    target.library_scale_limit=bool({"scale_min","scale_max"} & row.get("rules",{}).keys())


def local_transform(obj):
    if not obj.parent:
        return obj.matrix_basis.copy()
    return local_transform(obj.parent) @ obj.matrix_parent_inverse @ obj.matrix_basis


def combined_mesh(name, objects, *, evaluated=None, offset=(0,0,0)):
    """Preserve visible face assignments when flattening a multipart source for the placement planner."""
    vertices,polys,slots,indices,smooth=[],[],[],[],[]
    offset=Vector(offset)
    allowed={"MESH","CURVE","SURFACE","FONT","META"}
    for obj in objects:
        if obj.type not in allowed or obj.hide_render:
            continue
        evaluated_obj=obj.evaluated_get(evaluated) if evaluated else obj
        mesh=evaluated_obj.to_mesh()
        if mesh is None:
            continue
        try:
            transform=evaluated_obj.matrix_world if evaluated else local_transform(obj)
            flip=transform.to_3x3().determinant()<0
            start=len(vertices)
            vertices.extend(transform@vertex.co-offset for vertex in mesh.vertices)
            local_slots=[slot.material for slot in evaluated_obj.material_slots]
            for mat in local_slots or [None]:
                if mat not in slots:
                    slots.append(mat)
            for face in mesh.polygons:
                order=reversed(face.vertices) if flip else face.vertices
                polys.append(tuple(start+i for i in order))
                mat=local_slots[face.material_index] if face.material_index<len(local_slots) else None
                if mat not in slots:
                    slots.append(mat)
                indices.append(slots.index(mat))
                smooth.append(face.use_smooth)
        finally:
            evaluated_obj.to_mesh_clear()
    if not polys:
        raise ValueError("The asset contains no visible mesh faces.")
    result=bpy.data.meshes.new(name)
    result.from_pydata(vertices,[],polys)
    for mat in slots:
        result.materials.append(mat)
    result.polygons.foreach_set("material_index",indices)
    result.polygons.foreach_set("use_smooth",smooth)
    result.validate()
    result.update()
    return result


def variant_data(row,name):
    if not name or name=="Default":
        return {}
    return next((entry for entry in row.get("variants",[]) if entry["name"]==name),{})


def file_revision(path):
    try:
        stat=path.stat()
        return f"{stat.st_mtime_ns}:{stat.st_size}"
    except OSError:
        return "missing"


def key_for(row,name,path):
    values=catalog.rules(row)
    placement_signature=tuple(str(values[key]) for key in catalog.RULE_FIELDS)
    return repr((row["id"],name,str(path),file_revision(path),placement_signature))


def resolve(requests):
    """Return cached normalized sources, batching native reads by filename."""
    output={}
    pending=defaultdict(list)
    existing={obj.get(CACHE):obj for obj in bpy.data.objects if obj.get(CACHE)}
    native={obj[NATIVE_SOURCE]:obj for obj in bpy.data.objects if obj.get(NATIVE_SOURCE)}
    for row,name in requests:
        path=catalog.file_at(row["_root"], row["file"])
        variant=variant_data(row,name)
        key=key_for(row,name,path)
        if key in existing:
            output[row["id"],name]=existing[key]
        else:
            pending[path].append((row,name,variant,key))
    for path,batch in pending.items():
        keys={"objects":set(),"collections":set(),"materials":set()}
        for row,name,variant,key in batch:
            keys["collections" if row["type"]=="GROUP" else "objects"].add(variant.get("datablock",row["datablock"]))
            keys["materials"].update(variant.get("materials",{}).values())
        source_keys={name:repr((str(path),file_revision(path),name)) for name in keys["objects"]}
        reused={name:native[key] for name,key in source_keys.items() if key in native}
        keys["objects"].difference_update(reused)
        with native_reader(path,trusted=path.is_relative_to(catalog.STARTER)) as (available,loaded):
            wanted={kind:sorted(names) for kind,names in keys.items()}
            for kind,names in wanted.items():
                missing=set(names)-set(getattr(available,kind))
                if missing:
                    raise ValueError(f"Missing asset data in {path.name}: {', '.join(sorted(missing))}.")
                setattr(loaded,kind,list(names))
        data={kind:dict(zip(names,getattr(loaded,kind))) for kind,names in wanted.items()}
        if bpy.app.version < (5,0,0):
            for name,obj in data["objects"].items():
                obj[NATIVE_SOURCE]=source_keys[name]
        data["objects"].update(reused)
        for row,name,variant,key in batch:
            block=variant.get("datablock",row["datablock"])
            group=None
            if row["type"]=="GROUP":
                group=data["collections"][block]
                mesh=combined_mesh(row["name"]+" · Placement",group.all_objects,offset=group.instance_offset)
                obj=bpy.data.objects.new(row["name"],mesh)
                obj.detailkit_library_group=group
            else:
                original=data["objects"][block]
                if original.type!="MESH" or not len(original.data.polygons):
                    raise ValueError(f"{row['name']} must reference an object with mesh faces.")
                # Source objects from author files remain intact. Planner uses a normalized copy.
                if original.modifiers or original.constraints or original.parent:
                    raise ValueError(f"Bake modifiers and parenting on {row['name']} in the asset file.")
                obj=bpy.data.objects.new(row["name"]+(f" · {name}" if variant else ""),original.data)
                obj.matrix_basis=original.matrix_basis.copy()
                obj.location=(0,0,0)
                for i,slot in enumerate(original.material_slots):
                    if slot.link=='OBJECT':
                        obj.material_slots[i].link='OBJECT'
                        obj.material_slots[i].material=slot.material
            for i,material in variant.get("materials",{}).items():
                slot=int(i)
                if slot>=len(obj.material_slots):
                    raise ValueError(f"The {name} material variant has an invalid material slot.")
                obj.material_slots[slot].link='OBJECT'
                obj.material_slots[slot].material=data["materials"][material]
            set_placement_rules(obj,row)
            obj[CACHE]=key
            obj[ORIGIN]=row["id"]
            output[row["id"],name]=obj
    return output


def configure(context,kind,rows,variant="Default",*,append=False):
    index=catalog.records(context.scene)
    wanted={}
    skipped=[]
    for row in rows:
        for item,weight in catalog.members(row,index,kind):
            rules=catalog.rules(item)
            if kind not in rules["modes"] or kind=="STACK" and not rules["stackable"]:
                skipped.append(item["name"])
                continue
            name=variant if item is row else "Default"
            previous=wanted.get((item["id"],name))
            wanted[item["id"],name]=(item,weight+(previous[1] if previous else 0))
    if not wanted:
        raise ValueError("The selected assets do not support this placement tool.")
    missing=[]
    # Missing files in a set leave its available members usable.
    for key,(row,weight) in list(wanted.items()):
        if not catalog.file_at(row["_root"],row["file"]).is_file():
            missing.append(row["name"])
            del wanted[key]
    if not wanted:
        raise ValueError(f"Missing source for {', '.join(missing)}. Restore the library or pack.")
    loaded=resolve((row,name) for (key,name),(row,weight) in wanted.items())
    settings=model.draft(context.scene,kind)
    if append and settings.source_mode=="LIBRARY":
        refs={ref.object:ref for ref in settings.sources if ref.object}
    else:
        settings.sources.clear()
        refs={}
    settings.source_mode="LIBRARY"
    settings.rule_object=None
    for key,source in loaded.items():
        ref=refs.get(source) or settings.sources.add()
        ref.object=source
        ref.weight=wanted[key][1]
    if len(rows)==1 and rows[0]["type"]=="SET":
        defaults=rows[0].get("defaults",{})
        settings.spacing=defaults.get("spacing",settings.spacing)
        if kind=="FILL" and "layout" in defaults:
            settings.layout=defaults["layout"]
    return skipped+missing


def cursor_place(context,row,variant):
    from .. import rigs
    source=resolve([(row,variant)])[row["id"],variant]
    if source.detailkit_library_group:
        obj=bpy.data.objects.new(row["name"],None)
        obj.instance_type='COLLECTION'
        obj.instance_collection=source.detailkit_library_group
        obj.empty_display_size=.08
    else:
        obj=source.copy()
        obj.name=row["name"]
        del obj[CACHE]
        if obj.detailkit_library_group:
            obj.detailkit_library_group=None
        obj.data=source.data
    rigs.collection_for(context.scene).objects.link(obj)
    obj.location=context.scene.cursor.location
    obj[ORIGIN]=row["id"]
    rigs.select(context,obj)
    return obj


def cleanup():
    """Remove only unreferenced, off-scene placement sources owned by the library."""
    unused=[obj for obj in bpy.data.objects if obj.get(CACHE) and obj.users==0 and not obj.users_collection]
    for obj in unused:
        group=obj.detailkit_library_group
        mesh=obj.data
        bpy.data.objects.remove(obj)
        if group and mesh.users==0:
            bpy.data.meshes.remove(mesh)
    return len(unused)

