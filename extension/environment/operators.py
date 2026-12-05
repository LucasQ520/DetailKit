# SPDX-License-Identifier: GPL-3.0-or-later
"""User entry points for reviewing zones, previewing, and committing layers."""
from copy import deepcopy
import json
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import model, outputs, overlay, planner, presets, zones
from ..assets import catalog, packs


def state(context):
    return model.initialize(model.settings(context.scene))


def results_message(state,result,prefix):
    state.report=prefix+result.info()
    state.warnings="\n".join(result.reasons()+list(dict.fromkeys(result.notes)))


class DKE_OT_zone(bpy.types.Operator):
    bl_idname="detailkit.environment_zone"
    bl_label="Add Environment Zone"
    bl_description="Capture a target or place a clearly bounded region at the 3D Cursor"
    bl_options={'UNDO'}
    kind: EnumProperty(name="Zone Type",items=model.items(model.ZONE_TYPES))
    method: EnumProperty(name="Source",items=model.items({key:model.BINDINGS[key] for key in
                        ("OBJECT","FACES","CURVE","BOUNDS","MARKER")}))
    name: StringProperty(name="Zone Name")
    tag: StringProperty(name="Zone Label",maxlen=32)
    size: FloatVectorProperty(name="Region Size",size=3,default=(2,1,1),min=.001,subtype='XYZ')
    follow: BoolProperty(name="Follow Selected Object",
                         description="Anchor this region or marker to the selected object's transform")

    def invoke(self,context,event):
        if context.mode=='EDIT_MESH':
            self.method="FACES"
        elif context.object and context.object.type=="CURVE":
            self.method,self.kind="CURVE","UTILITY"
        elif not context.object:
            self.method="MARKER"
        return context.window_manager.invoke_props_dialog(self,width=410,confirm_text="Add Zone")

    def draw(self,context):
        layout=self.layout
        layout.prop(self,"kind")
        layout.prop(self,"method")
        layout.prop(self,"name")
        if self.method in {"BOUNDS","MARKER"}:
            layout.prop(self,"size")
            layout.prop(self,"follow")
            layout.label(text="Aligned to the 3D Cursor.",icon="PIVOT_CURSOR")
        if self.kind in {"UTILITY","EDGE","CEILING"}:
            layout.prop(self,"tag")
            layout.label(text="Route labels include duct, pipe, cable, rail and drain.")

    def execute(self,context):
        try:
            if self.method in {"OBJECT","CURVE"}:
                target_type="MESH" if self.method=="OBJECT" else "CURVE"
                targets=sorted((obj for obj in context.selected_objects if obj.type==target_type),key=lambda obj:obj.name)
                if not targets:
                    raise ValueError("Select a mesh object or curve matching the chosen zone source.")
                if len(targets)>40:
                    raise ValueError("Capture up to 40 selected objects or curves at a time.")
            else:
                targets=[None]
            for target in targets:
                name=self.name+" · "+target.name if self.name and len(targets)>1 else self.name
                zones.capture(context,self.kind,self.method,name=name,size=self.size,attach=self.follow,tag=self.tag,target=target)
            overlay.clear(context)
        except (ValueError,RuntimeError) as error:
            self.report({'WARNING'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class DKE_OT_zone_action(bpy.types.Operator):
    bl_idname="detailkit.environment_zone_action"
    bl_label="Manage Environment Zone"
    bl_options={'UNDO'}
    action: EnumProperty(items=[
        ("SUGGEST","Suggest from Selection","Suggest geometric zones for review"),
        ("SIMPLE_SUGGEST","Suggest Surfaces","Find floors and walls on the selected meshes"),
        ("USE_SELECTED","Use Selected Surfaces","Approve the selected meshes or faces for generation"),
        ("ACCEPT","Use Suggested Zone","Approve the selected suggestion"),
        ("ACCEPT_ALL","Use All Suggestions","Approve all current suggestions"),
        ("REMOVE","Remove Zone","Remove this zone reference from Environment"),
        ("RECAPTURE","Recapture Faces","Replace the selected zone's face references from Edit Mode"),
    ])

    def execute(self,context):
        s=state(context)
        row=model.zone(s)
        try:
            if self.action=="USE_SELECTED":
                count=zones.selected_surfaces(context)
                s.report,s.warnings="",""
                self.report({'INFO'},f"{count} surfaces ready to detail.")
            elif self.action in {"SUGGEST","SIMPLE_SUGGEST"}:
                count=len(zones.suggestions(context,include_edges=self.action=="SUGGEST"))
                s.overlays=True
                self.report({'INFO'},f"{count} suggestions are ready to review.")
            elif self.action=="ACCEPT_ALL":
                for candidate in s.zones:
                    if candidate.suggested:
                        candidate.suggested=False
                        candidate.enabled=True
            elif not row:
                raise ValueError("Select a zone first.")
            elif self.action=="ACCEPT":
                row.suggested=False
                row.enabled=True
            elif self.action=="REMOVE":
                s.zones.remove(s.zone_index)
                s.zone_index=max(0,min(s.zone_index,len(s.zones)-1))
            else:
                old_index=s.zone_index
                uid,name,tag,kind,enabled=row.uid,row.name,row.tag,row.kind,row.enabled
                replacement=zones.capture(context,kind,"FACES",name=name,tag=tag)
                replacement.uid,replacement.enabled=uid,enabled
                s.zones.move(len(s.zones)-1,old_index)
                s.zones.remove(old_index+1)
                s.zone_index=old_index
            overlay.clear(context)
        except (ValueError,RuntimeError) as error:
            self.report({'WARNING'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


_preset_names={}


def picker(self,context):
    try:
        options=presets.available()
        ordered=sorted(options.values(),key=lambda entry:(not entry["id"].startswith("detailkit."),entry["name"]))
        return [_preset_names.setdefault((d["id"],d["name"],d["description"]), (d["id"],d["name"],d["description"]))
                for d in ordered]
    except (ValueError,OSError):
        return [("NONE","Preset data unavailable","")]


class DKE_OT_preset(bpy.types.Operator):
    bl_idname="detailkit.environment_preset"
    bl_label="Choose Environment Preset"
    bl_options={'UNDO'}
    preset: EnumProperty(items=picker)

    def execute(self,context):
        try:
            presets.apply(state(context),presets.get(self.preset))
            overlay.clear(context)
        except (OSError,ValueError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class DKE_OT_density(bpy.types.Operator):
    bl_idname="detailkit.environment_density"
    bl_label="Choose Detail Level"
    bl_options={'UNDO'}
    level: EnumProperty(items=[("LOW","Low",""),("MEDIUM","Medium",""),("HIGH","High","")])

    def execute(self,context):
        s=state(context)
        s.density=model.DENSITY_LEVELS[self.level]
        overlay.clear(context)
        return {'FINISHED'}


class DKE_OT_run(bpy.types.Operator):
    bl_idname="detailkit.environment_run"
    bl_label="Preview or Generate Environment"
    bl_description="Plan details against the approved zones and inspect clearance before generation"
    bl_options={'UNDO'}
    action: EnumProperty(items=[
        ("PREVIEW","Preview", ""),("PREVIEW_REPLACE","Preview Replacement", ""),("GENERATE","Generate and Keep Existing",""),
        ("REPLACE","Replace Generated Layer",""),("CLEAR","Clear Preview",""),
    ])
    selected: BoolProperty(name="Selected Layer Only")
    guided: BoolProperty(options={'HIDDEN','SKIP_SAVE'})

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT'

    def invoke(self,context,event):
        if self.action=="REPLACE":
            return context.window_manager.invoke_confirm(
                self,event,title="Replace Generated Details",
                message="Replace owned output in the selected scope. Use Keep Selected Details to preserve edits first.")
        return self.execute(context)

    def execute(self,context):
        s=state(context)
        if self.action=="CLEAR":
            overlay.clear(context)
            s.report=""
            s.warnings=""
            return {'FINISHED'}
        chosen=model.layer(s)
        eligible=[layer for layer in s.layers if layer.enabled and not layer.locked
                  and (not self.selected or layer==chosen)]
        if not eligible:
            self.report({'WARNING'},"Enable an unlocked layer first.")
            return {'CANCELLED'}
        existing=set()
        for layer in eligible:
            if self.action in {"PREVIEW_REPLACE","REPLACE"}:
                existing.update(outputs.owned(context.scene,layer))
        try:
            placement=planner.Planner(context,[layer.key for layer in eligible],existing)
            plan=placement.run()
            if self.action in {"PREVIEW","PREVIEW_REPLACE"}:
                overlay.set_preview(context,plan)
                results_message(s,plan,"Preview · ")
            else:
                replacing=self.action=="REPLACE"
                roots=outputs.commit(context,plan,replacing)
                removed=outputs.remove_inactive_details(context,eligible,placement.recipe,s.density) if replacing else 0
                overlay.clear(context)
                prefix="Updated · " if replacing and (roots or removed) else (
                    "Generated · " if roots else "Nothing generated · ")
                results_message(s,plan,prefix)
            if self.guided:
                count=plan.accepted.total()
                if self.action in {"PREVIEW","PREVIEW_REPLACE"}:
                    message=f"Preview shows {count} details."
                elif self.action=="REPLACE" and (count or removed):
                    message=f"{count} details in updated layers."
                elif count:
                    message=f"{count} details added."
                else:
                    message="No details fit the approved surfaces."
                self.report({'INFO'},message)
            else:
                self.report({'INFO'},s.report)
            return {'FINISHED'}
        except (OSError,ValueError,RuntimeError,KeyError) as error:
            overlay.clear(context)
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


class DKE_OT_layer(bpy.types.Operator):
    bl_idname="detailkit.environment_layer_action"
    bl_label="Manage Generated Layer"
    bl_options={'UNDO'}
    action: EnumProperty(items=[
        ("HIDE","Show or Hide", ""),("KEEP","Keep Selected Details", ""),
        ("DELETE","Delete Layer Output", ""),("CONVERT","Convert Layer to Ordinary Objects", ""),
    ])

    def invoke(self,context,event):
        if self.action in {"DELETE","CONVERT"}:
            return context.window_manager.invoke_confirm(self,event)
        return self.execute(context)

    def execute(self,context):
        layer=model.layer(state(context))
        if not layer or not outputs.owned_roots(context.scene,layer):
            self.report({'WARNING'},"Select a layer with generated details.")
            return {'CANCELLED'}
        if self.action=="HIDE" and layer.collection:
            collection=layer.collection
            collection.hide_viewport=collection.hide_render=not collection.hide_viewport
            overlay.redraw()
            return {'FINISHED'}
        if layer.locked:
            self.report({'WARNING'},"Unlock this layer first.")
            return {'CANCELLED'}
        try:
            if self.action=="KEEP":
                selected=set(context.selected_objects)
                keep=[root for root in outputs.owned_roots(context.scene,layer)
                      if selected.intersection(outputs.members(root))]
                if not keep:
                    raise ValueError("Select a generated object in this layer.")
                outputs.release(context,layer,keep)
                self.report({'INFO'},f"Preserved {len(keep)} editable controllers outside this layer.")
            elif self.action=="CONVERT":
                count=outputs.ordinary_objects(context,layer)
                self.report({'INFO'},f"Converted {count} ordinary objects.")
            else:
                outputs.forget_layer(context,layer)
            overlay.clear(context)
            return {'FINISHED'}
        except (ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


class DKE_OT_report(bpy.types.Operator):
    bl_idname="detailkit.environment_report"
    bl_label="Environment Generation Report"

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=630,confirm_text="Close")

    def draw(self,context):
        settings=model.settings(context.scene)
        self.layout.label(text=settings.report or "Preview or generate to see placement results.")
        for line in settings.warnings.splitlines()[:22]:
            self.layout.label(text=line[:112])

    def execute(self,context):
        return {'FINISHED'}


def fill_text(block,doc):
    block.clear()
    block.write(json.dumps(doc,ensure_ascii=False,indent=2)+"\n")


class DKE_OT_custom(bpy.types.Operator):
    bl_idname="detailkit.environment_custom"
    bl_label="Manage Custom Environment Preset"
    action: EnumProperty(items=[
        ("COPY","Duplicate Current Preset",""),("NEW","Create Custom Preset",""),
        ("EDIT","Edit Custom Rules",""),("SAVE","Save Edited Preset",""),
        ("CURRENT","Save Current Layer Settings",""),
    ])

    def execute(self,context):
        s=state(context)
        try:
            if self.action=="SAVE":
                if not s.draft:
                    raise ValueError("Create or open a custom preset draft first.")
                recipe=presets.save(presets.decode(s.draft.as_string()),replace=True)
                presets.apply(s,recipe)
                self.report({'INFO'},"Saved "+recipe["name"]+".")
                return {'FINISHED'}
            current=presets.get(s.preset)
            if self.action in {"COPY","NEW"}:
                recipe=presets.save(presets.clone(current,s,blank=self.action=="NEW"))
                presets.apply(s,recipe)
            elif self.action=="CURRENT":
                if s.preset not in presets.custom():
                    raise ValueError("Duplicate the preset before saving your current settings.")
                recipe=deepcopy(current)
                recipe["defaults"]={key:getattr(s,key) for key in presets.DEFAULTS}
                recipe["layers"]={layer.key:{"enabled":layer.enabled,"density":layer.density} for layer in s.layers}
                presets.save(recipe,replace=True)
                self.report({'INFO'},"Saved the current defaults and layer settings.")
                return {'FINISHED'}
            else:
                if s.preset not in presets.custom():
                    raise ValueError("Duplicate or import a custom preset first.")
                recipe=current
            block=bpy.data.texts.new("DetailKit Preset · "+recipe["name"])
            fill_text(block,recipe)
            s.draft=block
            if context.area:
                context.area.type='TEXT_EDITOR'
                context.area.spaces.active.text=block
            self.report({'INFO'},"Edit the preset data, then use Save Edited Preset.")
            return {'FINISHED'}
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


def text_header(self,context):
    if context.space_data.text and context.space_data.text==model.settings(context.scene).draft:
        op=self.layout.operator("detailkit.environment_custom",text="Save Edited Preset",icon='FILE_TICK')
        op.action="SAVE"


class DKE_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname="detailkit.environment_import"
    bl_label="Import Local Environment Preset"
    filter_glob: StringProperty(default="*.json;*.dkpack;*.zip",options={'HIDDEN'})

    def execute(self,context):
        try:
            path=Path(self.filepath)
            if path.suffix.lower() in {".zip",".dkpack"}:
                doc=packs.import_pack(path)
                if doc.get("presets"):
                    presets.apply(state(context),doc["presets"][0])
            else:
                presets.apply(state(context),presets.imported(path))
            overlay.clear(context)
            return {'FINISHED'}
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


class DKE_OT_export(bpy.types.Operator,ExportHelper):
    bl_idname="detailkit.environment_export"
    bl_label="Export Environment Preset"
    filename_ext=".json"
    as_pack: BoolProperty(name="Include Non-starter Assets in Pack")

    def draw(self,context):
        self.layout.prop(self,"as_pack")

    def execute(self,context):
        try:
            recipe=presets.get(model.settings(context.scene).preset)
            path=Path(self.filepath)
            if self.as_pack:
                doc=deepcopy(recipe)
                if doc["id"].startswith("detailkit."):
                    doc["id"]="share.environment."+doc["id"].rsplit(".",1)[-1]
                index=catalog.records(context.scene)
                refs=set(doc.get("dependencies",[]))
                refs.update(ref["id"] for rule in doc["rules"] for ref in rule.get("assets",[]))
                missing=refs-index.keys()
                if missing:
                    raise ValueError("Missing asset dependencies: "+", ".join(sorted(missing)))
                rows=[index[key] for key in sorted(refs) if not key.startswith("detailkit.")]
                packs.export_pack(path.with_suffix(".dkpack"),rows,index,
                                  name=doc["name"],environment_presets=[doc])
            else:
                presets.export(path,recipe)
            return {'FINISHED'}
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


CLASSES=(DKE_OT_zone,DKE_OT_zone_action,DKE_OT_preset,DKE_OT_density,DKE_OT_run,DKE_OT_layer,DKE_OT_report,
         DKE_OT_custom,DKE_OT_import,DKE_OT_export)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.TEXT_HT_header.append(text_header)


def unregister():
    bpy.types.TEXT_HT_header.remove(text_header)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    _preset_names.clear()

