# SPDX-License-Identifier: GPL-3.0-or-later
"""DetailKit Environment panels."""
from pathlib import Path
from textwrap import wrap

import bpy

from . import model, outputs, overlay, presets
from ..ui import ViewportPanel
from .. import navigation as nav

ZONE_ICONS={"WALL":"FACESEL","GROUND":"MESH_PLANE","CEILING":"NORMALS_FACE","EDGE":"EDGESEL",
            "CORNER":"VERTEXSEL","TABLE":"MESH_PLANE","SHELF":"ALIGN_JUSTIFY","UTILITY":"MOD_BUILD",
            "EXCLUDE":"CANCEL"}
LAYER_ICONS={"ARCH":"MOD_BUILD","UTILITY":"TOOL_SETTINGS","LINES":"CURVE_PATH","CLUTTER":"ASSET_MANAGER",
             "DECALS":"IMAGE_DATA","GROUND":"MESH_PLANE"}


def action(layout,operator,text,choice=None,icon="NONE",**props):
    op=layout.operator("detailkit.environment_"+operator,text=text,icon=icon)
    if choice:
        op.action=choice
    for key,value in props.items():
        setattr(op,key,value)
    return op


def label_lines(layout,text,limit=4):
    for line in wrap(text,width=37)[:limit]:
        layout.label(text=line)


class DKE_UL_zones(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index=0):
        row=layout.row(align=True)
        row.label(text=item.name,icon=ZONE_ICONS[item.kind])
        if item.suggested:
            row.label(text="",icon='QUESTION')
        else:
            row.prop(item,"enabled",text="")


class DKE_UL_layers(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index=0):
        row=layout.row(align=True)
        row.prop(item,"enabled",text="")
        row.label(text=model.LAYERS[item.key],icon=LAYER_ICONS[item.key])
        row.prop(item,"locked",text="",icon='LOCKED' if item.locked else 'UNLOCKED',emboss=False)


def style_icon(identifier):
    from ..assets.ui import icon_for
    key=identifier.rsplit(".",1)[-1]
    return icon_for({"_root":Path(__file__).with_name("previews"),"thumbnail":key+".jpg"})


class DKE_PT_style_picker(ViewportPanel,bpy.types.Panel):
    bl_idname="DKE_PT_style_picker"
    bl_label="Choose Style"
    bl_options={'INSTANCED'}
    bl_ui_units_x=24

    def draw(self,context):
        current=model.settings(context.scene).preset
        styles=list(presets.available().values())
        for start in range(0,len(styles),3):
            row=self.layout.row(align=True)
            for style in styles[start:start+3]:
                tile=row.box().column(align=True)
                icon=style_icon(style["id"])
                if icon:
                    image=tile.row()
                    image.alignment='CENTER'
                    image.template_icon(icon_value=icon,scale=3.5)
                op=tile.operator("detailkit.environment_preset",text=style["name"],depress=style["id"]==current)
                op.preset=style["id"]
            for _ in range(3-len(styles[start:start+3])):
                row.column().separator()


def summary(layout,state,context):
    if not state.report:
        return
    parts=state.report.split(" · ")
    if len(parts)<2:
        layout.label(text=state.report)
        return
    result=parts[1].split()
    if not result or not result[0].isdigit():
        return
    count=int(result[0])
    requested=int(parts[2].split()[0]) if len(parts)>2 and parts[2].split()[0].isdigit() else count
    if parts[0]=="Preview" and not overlay.live_preview(context):
        layout.label(text="Preview again after changes.",icon='INFO')
    elif parts[0]=="Preview":
        layout.label(text=f"Preview shows {count} details.",icon='INFO')
    elif parts[0]=="Updated":
        layout.label(text=f"{count} details in updated layers.",icon='CHECKMARK')
    elif count:
        layout.label(text=f"{count} details added.",icon='CHECKMARK')
    else:
        layout.label(text="No details fit these surfaces.",icon='INFO')
    if requested>count:
        layout.label(text="Some locations were skipped.")
    row=layout.row(align=True)
    action(row,"report","Details",icon='TEXT')
    if parts[0]=="Preview":
        action(row,"run","Clear Preview","CLEAR",icon='X')


class DKE_PT_environment(ViewportPanel,bpy.types.Panel):
    bl_idname="DKE_PT_environment"
    bl_parent_id="DETAILKIT_PT_home"
    bl_label="Environment"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,'ENVIRONMENT')

    def draw(self,context):
        state=model.settings(context.scene)
        layout=self.layout
        try:
            recipe=presets.get(state.preset)
        except (ValueError,OSError):
            name="Choose a Style"
        else:
            name=recipe["name"]
        style=layout.row(align=True)
        preview=style_icon(state.preset)
        if preview:
            style.template_icon(icon_value=preview,scale=2.25)
        settings=style.column(align=True)
        settings.label(text=name)
        settings.popover(panel="DKE_PT_style_picker",text="Change Style" if preview else "Choose Style",icon='PRESET')

        approved=sum(zone.enabled and not zone.suggested and zone.kind!="EXCLUDE" for zone in state.zones)
        proposed=sum(zone.suggested for zone in state.zones)
        if approved:
            layout.label(text=f"{approved} approved areas",icon='CHECKMARK')
        else:
            layout.label(text="Select floors, walls, or shelves.",icon='INFO')
        surfaces=layout.row(align=True)
        action(surfaces,"zone_action","Use Selected","USE_SELECTED",icon='RESTRICT_SELECT_OFF')
        action(surfaces,"zone_action","Suggest","SIMPLE_SUGGEST",icon='VIEWZOOM')
        if proposed:
            layout.label(text=f"{proposed} suggestions to review.")
            action(layout,"zone_action","Approve Suggested Areas","ACCEPT_ALL",icon='CHECKMARK')

        density=layout.row(align=True)
        for key,value in model.DENSITY_LEVELS.items():
            op=density.operator("detailkit.environment_density",text=key.title(),depress=abs(state.density-value)<.01)
            op.level=key
        if context.mode=='OBJECT':
            row=layout.row(align=True)
            row.scale_y=1.27
            row.enabled=bool(approved)
            updating=any(layer.enabled and not layer.locked and outputs.owned_roots(context.scene,layer)
                         for layer in state.layers)
            action(row,"run","Preview","PREVIEW_REPLACE" if updating else "PREVIEW",icon='HIDE_OFF',guided=True)
            action(row,"run","Regenerate" if updating else "Generate","REPLACE" if updating else "GENERATE",
                   icon='FILE_REFRESH' if updating else 'PLAY',guided=True)
        summary(layout,state,context)


class DKE_PT_zones(ViewportPanel,bpy.types.Panel):
    bl_idname="DKE_PT_zones"
    bl_parent_id="DKE_PT_environment"
    bl_label="Customize Areas"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        s=model.settings(context.scene)
        layout=self.layout
        layout.prop(s,"overlays")
        actions=layout.row(align=True)
        action(actions,"zone","Add Zone",icon='ADD')
        action(actions,"zone_action","Suggest Edges","SUGGEST",icon='VIEWZOOM')
        layout.template_list("DKE_UL_zones","",s,"zones",s,"zone_index",rows=3)
        zone=model.zone(s)
        if not zone:
            layout.label(text="Choose a mesh or open curve.",icon='INFO')
            return
        box=layout.box()
        box.prop(zone,"name",text="")
        box.prop(zone,"kind")
        box.label(text=model.BINDINGS[zone.binding])
        box.prop(zone,"tag")
        if zone.binding in {"BOUNDS","MARKER"}:
            if zone.binding=="BOUNDS":
                box.prop(zone,"center")
                box.prop(zone,"rotation")
            else:
                box.prop(zone,"marker")
            box.prop(zone,"size")
        if zone.binding in {"CURVE","BOUNDS","MARKER"} and zone.kind!="EXCLUDE":
            box.prop(zone,"support")
        if zone.binding in {"FACES","OBJECT","CORNER","EDGE","CURVE"} and not zone.target:
            box.label(text="Target is missing.",icon='ERROR')
        if zone.binding=="FACES":
            action(box,"zone_action","Recapture Faces","RECAPTURE",icon='FACESEL')
        row=layout.row(align=True)
        if zone.suggested:
            action(row,"zone_action","Use Suggestion","ACCEPT",icon='CHECKMARK')
        action(row,"zone_action","Remove Zone","REMOVE",icon='X')


class DKE_PT_layers(ViewportPanel,bpy.types.Panel):
    bl_idname="DKE_PT_layers"
    bl_parent_id="DKE_PT_environment"
    bl_label="Detail Layers"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        s=model.settings(context.scene)
        layout=self.layout
        if not s.layers:
            layout.label(text="Choose a preset or add a zone.",icon='INFO')
            return
        layout.template_list("DKE_UL_layers","",s,"layers",s,"layer_index",rows=6)
        layer=model.layer(s)
        if not layer:
            return
        layout.prop(layer,"density",text="Density")
        row=layout.row(align=True)
        row.enabled=not layer.locked and layer.enabled and context.mode=='OBJECT'
        action(row,"run","Preview Layer","PREVIEW",icon='HIDE_OFF',selected=True)
        action(row,"run","Add to Layer","GENERATE",icon='PLAY',selected=True)
        if outputs.owned_roots(context.scene,layer):
            layout.label(text=layer.summary or model.LAYERS[layer.key])
            if layer.collection:
                action(layout,"layer_action","Show Layer" if layer.collection.hide_viewport else "Hide Layer",
                       "HIDE",icon='HIDE_OFF' if layer.collection.hide_viewport else 'HIDE_ON')
            edits=layout.column(align=True)
            edits.enabled=not layer.locked
            action(edits,"layer_action","Keep Selected Details","KEEP",icon='PINNED')
            action(edits,"run","Preview Replacement","PREVIEW_REPLACE",icon="VIEWZOOM",selected=True)
            action(edits,"run","Replace Layer","REPLACE",icon='FILE_REFRESH',selected=True)
            action(edits,"layer_action","Convert Layer","CONVERT",icon='OUTLINER_OB_MESH')
            action(edits,"layer_action","Delete Layer Output","DELETE",icon='TRASH')


class DKE_PT_advanced(ViewportPanel,bpy.types.Panel):
    bl_idname="DKE_PT_advanced"
    bl_parent_id="DKE_PT_environment"
    bl_label="Advanced Settings"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        s=model.settings(context.scene)
        layout=self.layout
        layout.prop(s,"preview_style")
        for key in ("density","seed","variation","spacing","cleanliness","organization","clustering"):
            layout.prop(s,key)
        layout.separator()
        action(layout,"custom","Duplicate Preset","COPY",icon='DUPLICATE')
        action(layout,"custom","Create Custom Preset","NEW",icon='ADD')
        action(layout,"custom","Edit Custom Rules","EDIT",icon='TEXT')
        action(layout,"custom","Save Layer Settings","CURRENT",icon='FILE_TICK')
        action(layout,"import","Import Preset",icon='IMPORT')
        action(layout,"export","Export Preset",icon='EXPORT')


CLASSES=(DKE_UL_zones,DKE_UL_layers,DKE_PT_style_picker,DKE_PT_environment,DKE_PT_zones,DKE_PT_layers,DKE_PT_advanced)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

