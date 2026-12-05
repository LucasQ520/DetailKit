# SPDX-License-Identifier: GPL-3.0-or-later
"""DetailKit actions use the existing generator, placement and decal entry points."""
import bpy

from . import catalog, sources
from ..architecture import schema
from ..decals import library as decals, materials


PLACEMENT_ACTIONS={
    "PLACE":"SURFACE", "FILL":"FILL", "STACK":"STACK", "BRUSH":"BRUSH","PATH":"PATH"
}


def architectural(row):
    return schema.COMPONENTS.get(row.get("generator"))


def place_actions(row,tool=""):
    kind=row["type"]
    if kind in {"MESH","GROUP","SET"}:
        entries=[("PLACE","Place in Scene","Preview and click on a surface"),
                 ("CURSOR","Place at 3D Cursor","Useful in an empty scene"),
                 ("FILL","Add to Smart Fill","Choose shelf or surface faces and generate"),
                 ("BRUSH","Add to Clutter Brush","Paint with the selected assets"),
                 ("STACK","Add to Smart Stack","Set the amount and preview a stack"),
                 ("PATH","Add to Path Placement","Distribute along a curve")]
        compatible=catalog.rules(row)["modes"]
        entries=[item for item in entries
                 if (item[0]!="CURSOR" or kind!="SET")
                 and (item[0]=="CURSOR" or PLACEMENT_ACTIONS[item[0]] in compatible)
                 and (item[0]!="STACK" or catalog.rules(row)["stackable"])]
        if tool:
            eligible=[item for item in entries if PLACEMENT_ACTIONS.get(item[0])==tool]
            entries=[("CHOOSE","Use as Tool Source","Choose the library source and return to the tool")] if eligible else []
        if row.get("_editable") and not tool:
            entries.append(("EDIT","Edit Library Entry","Update metadata and placement rules"))
            entries.append(("COLLECTION","Add to a Collection","Create or update a reusable source set"))
        elif not tool and kind!="SET":
            entries.append(("COLLECTION","Add to a Collection","Create or update a reusable source set"))
        if not tool and kind=="SET":
            entries.append(("COPY_SET","Save Editable Copy","Copy the member references into your own collection"))
        return entries
    if tool:
        return []
    if kind=="DECAL":
        return [("DECAL","Place Decal","Project this image onto a mesh"),
                ("PAINT","Paint Decals","Paint with this image")]
    if kind=="MATERIAL":
        return [("MATERIAL","Use on Selected Meshes","Apply to the active material slot of each selected mesh")]
    spec=architectural(row)
    if spec:
        return [("DRAW" if spec.path else "SURFACE_GEN","Draw Path" if spec.path else "Place on Surface",
                 "Preview in the viewport"),("CREATE","Create Component","Use a selected curve or the 3D Cursor"),
                ("LOAD","Load Defaults","Fill the generator's sidebar settings")]
    return [("DRAW","Draw Path","Draw points in the viewport"),("LOAD","Load Preset" if kind=="PRESET" else "Open Generator",
             "Prepare the tool's sidebar settings")]


def generator(context,row,action):
    key=row["generator"]
    spec=architectural(row)
    from .. import navigation
    navigation.open_tool(context,"GENERATORS",spec.category if spec else key)
    if spec:
        schema.configure(schema.draft(context.scene,spec.category),key)
        if action=="CREATE":
            method="CURVE" if spec.path and context.object and context.object.type=="CURVE" else "CURSOR"
            return bpy.ops.detailkit.arch_create('EXEC_DEFAULT',False,category=spec.category,method=method)
        if action in {"SURFACE_GEN","DRAW"}:
            return bpy.ops.detailkit.arch_interact('INVOKE_DEFAULT',True,category=spec.category)
    else:
        settings=getattr(context.scene,"detailkit_"+key.lower())
        for prop,value in row.get("settings",{}).items():
            setattr(settings,prop,value)
        if action=="DRAW":
            return bpy.ops.detailkit.draw('INVOKE_DEFAULT',True,kind=key)
    return {'FINISHED'}


def select_decal(scene,row):
    if row.get("scene_image"):
        image=row["scene_image"]
        existing=next((asset for asset in scene.detailkit_decal_assets if asset.texture.image==image),None)
        if not existing:
            raise ValueError("This scene decal is no longer available.")
        asset=existing
    elif row.get("builtin_decal"):
        asset=decals.starter(scene,only=row["image"])[row["image"]]
    else:
        folder=row["_root"]
        asset=decals.entry(scene,catalog.file_at(folder,row["image"]),name=row["name"],
                           category=row["category"],tags=" ".join(row.get("tags",())),
                           credit=f"{row['author']} · {row['license']}",pack=True)
        for slot,filename in row.get("maps",{}).items():
            image=decals.open_image(catalog.file_at(folder,filename),pack=True)
            mapped=materials.role_image(image,dict(materials.MAPS)[slot])
            if not mapped.packed_file:
                mapped.pack()
            setattr(asset.texture,slot,mapped)
    index=next(i for i,item in enumerate(scene.detailkit_decal_assets) if item==asset)
    scene.detailkit_decal_active=index
    return index


def use_material(context,row):
    objects=[obj for obj in context.selected_objects if obj.type=="MESH" and not obj.library]
    if not objects:
        raise ValueError("Select at least one editable mesh to apply this material.")
    path=catalog.file_at(row["_root"],row["file"])
    with sources.native_reader(path,trusted=path.is_relative_to(catalog.STARTER)) as (available,loaded):
        if row["datablock"] not in available.materials:
            raise ValueError("The named material is missing from its Blender file.")
        loaded.materials=[row["datablock"]]
    mat=loaded.materials[0]
    for obj in objects:
        if not obj.material_slots:
            if obj.data.users>1:
                obj.data=obj.data.copy()
            obj.data.materials.append(mat)
        item=obj.material_slots[obj.active_material_index]
        item.link='OBJECT'
        item.material=mat
    return {'FINISHED'}


def execute(context,rows,action,variant,*,tool="",append=False):
    row=rows[0]
    if action=="CURSOR":
        sources.cursor_place(context,row,variant)
        result={'FINISHED'}
        message="Placed "+row["name"]+" at the 3D Cursor."
    elif action in PLACEMENT_ACTIONS or action=="CHOOSE":
        kind=tool if action=="CHOOSE" else PLACEMENT_ACTIONS[action]
        if context.mode!='OBJECT':
            raise ValueError("Return to Object Mode before changing the library source.")
        skipped=sources.configure(context,kind,rows,variant,append=append)
        if action=="PLACE" or action=="BRUSH":
            result=bpy.ops.detailkit.placement_interact('INVOKE_DEFAULT',True,kind=kind,new_source=True)
            message=""
        else:
            if action!="CHOOSE" and kind in {"FILL","STACK"} and context.object and context.object.type=='MESH':
                bpy.ops.detailkit.capture_target('EXEC_DEFAULT',False,kind=kind)
            elif action!="CHOOSE" and kind=="PATH" and any(obj.type=='CURVE' for obj in context.selected_objects):
                bpy.ops.detailkit.capture_paths('EXEC_DEFAULT',False,kind=kind)
            from .. import navigation
            if action!="CHOOSE":
                navigation.open_tool(context,"PLACEMENT" if kind in {"SURFACE","PATH"} else "CLUTTER",kind)
            message={
                "FILL":"Smart Fill is ready. Preview or Generate.",
                "PATH":"Path Placement is ready. Capture a curve, then Preview or Generate.",
                "STACK":"Smart Stack is ready. Choose a base or use the 3D Cursor, then Preview or Generate.",
                "SURFACE":"Surface Placement source is ready.",
                "BRUSH":"Clutter Brush source is ready.",
            }[kind]
            result={'FINISHED'}
        if skipped:
            message=(message+" Skipped "+", ".join(skipped)+".").strip()
    elif action in {"DECAL","PAINT"}:
        index=select_decal(context.scene,row)
        result=bpy.ops.detailkit.decal_interact('INVOKE_DEFAULT',True,
                                               mode="IMAGE" if action=="DECAL" else "BRUSH",asset_index=index)
        message=""
    elif action=="MATERIAL":
        result=use_material(context,row)
        message="Applied "+row["name"]+"."
    else:
        result=generator(context,row,action)
        message="Generator settings loaded." if action=="LOAD" else ""
    if result!={'CANCELLED'}:
        try:
            catalog.touch(*(item["id"] for item in rows))
        except OSError:
            message=(message+" Could not write Recent Assets.").strip()
    return result,message

