# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import model, preview
from .. import navigation as nav


def operator(layout, name, kind, text=None, icon='NONE'):
    arguments = {"icon": icon}
    if text is not None:
        arguments["text"] = text
    item = layout.operator("detailkit." + name, **arguments)
    item.kind = kind
    return item


def draw_sources(layout, settings, kind):
    from ..assets import catalog, sources, ui

    assets=model.sources(settings)
    row=layout.row(align=True)
    choose=row.operator("detailkit.asset_browser",text="Choose Assets",icon='ASSET_MANAGER')
    choose.tool=kind
    choose.direct=True
    operator(row,"capture_sources",kind,text="Use Selected",icon='RESTRICT_SELECT_OFF')
    if not assets:
        layout.label(text="Browse or use selected meshes.",icon='INFO')
        return
    cards=layout.row(align=True)
    index=catalog.records() if any(asset.get(sources.ORIGIN) for asset in assets[:4]) else {}
    for obj in assets[:4]:
        entry=index.get(obj.get(sources.ORIGIN))
        icon=ui.icon_for(entry) if entry else 0
        if icon:
            cards.template_icon(icon_value=icon,scale=1.45)
        else:
            cards.label(text="",icon='MESH_DATA')
    cards.label(text=f"{len(assets)} selected")


def draw_target(layout, settings, kind):
    operator(layout,"capture_target",kind,text="Use Selected Surface" if kind=="FILL" else "Use Selected Base",
             icon='FACESEL')
    if settings.target:
        row = layout.row(align=True)
        suffix = f" · {len(settings.faces)} faces" if settings.faces else ""
        row.label(text=settings.target.name + suffix)
        operator(row, "clear_placement_target", kind, text="", icon='X')
    elif kind == 'STACK':
        layout.label(text="Base: 3D Cursor")
    else:
        layout.label(text="Select a shelf or floor first.",icon='INFO')


def draw_saved(layout, context, kind, interactive=False):
    group = model.edit_root(context, kind)
    active_preview = preview.preview_kind(context) == kind
    if not interactive or group:
        row=layout.row(align=True)
        settings=model.current(context,kind)
        ready=bool(model.sources(settings)) and (kind!="FILL" or bool(settings.target)) and (
            kind!="PATH" or any(ref.object for ref in settings.paths))
        preview_row=row.row(align=True)
        preview_row.enabled=bool(ready or active_preview)
        operator(preview_row, "placement_preview", kind, text="Clear Preview" if active_preview else "Preview",
                 icon='X' if active_preview else 'HIDE_OFF')
        action=row.row(align=True)
        action.enabled=ready
        action.scale_y=1.17
        operator(action, "placement_generate", kind, text="Regenerate" if group else "Generate",
                 icon='FILE_REFRESH' if group else 'CHECKMARK')
    if group:
        box = layout.box()
        box.label(text=f"{len(model.registered_outputs(group))} placed objects", icon='OUTLINER_OB_EMPTY')
        if model.pinned(context, kind):
            operator(box, "placement_pin", kind, text="Unpin Group", icon='PINNED')
        else:
            operator(box, "placement_pin", kind, text="Pin Group", icon='UNPINNED')
        row = box.column(align=True)
        operator(row, "placement_group_action", kind, text="Select Results", icon='RESTRICT_SELECT_OFF').action = 'SELECT'
        operator(row, "placement_group_action", kind, text="Make Meshes Independent", icon='MESH_DATA').action = 'EDITABLE'
        operator(box, "placement_group_action", kind, text="Delete Group", icon='TRASH').action = 'DELETE'


class PlacementPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "DetailKit"


class DKP_PT_placement(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_placement"
    bl_parent_id = "DETAILKIT_PT_home"
    bl_label = "Arrange"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"ARRANGE")

    def draw(self, context):
        self.layout.prop(nav.page(context),"arrange",text="")


class DKP_PT_clutter(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_clutter"
    bl_parent_id = "DETAILKIT_PT_home"
    bl_label = "Clutter"
    @classmethod
    def poll(cls,context):
        return False

    def draw(self,context):
        pass


class DKP_PT_surface(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_surface"
    bl_parent_id = "DKP_PT_placement"
    bl_label = "Place Objects"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"PLACEMENT","SURFACE")

    def draw(self, context):
        layout = self.layout
        settings = model.current(context, 'SURFACE')
        draw_sources(layout,settings,'SURFACE')
        row=layout.row()
        row.enabled=bool(model.sources(settings))
        row.scale_y=1.25
        operator(row,"placement_interact",'SURFACE',text="Start Placement",icon='ORIENTATION_NORMAL')
        layout.label(text="Click to place. Enter to apply.")
        draw_saved(layout, context, 'SURFACE', interactive=True)


class DKP_PT_path(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_path"
    bl_parent_id = "DKP_PT_placement"
    bl_label = "Repeat Along Path"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"PLACEMENT","PATH")

    def draw(self, context):
        layout = self.layout
        settings = model.current(context, 'PATH')
        layout.label(text="Select an open curve.")
        layout.operator("detailkit.capture_paths", icon='CURVE_DATA')
        layout.label(text=f"{sum(bool(ref.object) for ref in settings.paths)} captured curves")
        draw_sources(layout, settings, 'PATH')
        layout.prop(settings, "path_mode")
        if settings.path_mode == 'SPACING':
            layout.prop(settings, "path_spacing")
        else:
            layout.prop(settings, "count", text="Object Count")
        layout.prop(settings, "tangent")
        draw_saved(layout, context, 'PATH')


class DKP_PT_fill(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_fill"
    bl_parent_id = "DKP_PT_placement"
    bl_label = "Fill a Surface"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"CLUTTER","FILL")

    def draw(self, context):
        layout = self.layout
        settings = model.current(context, 'FILL')
        draw_target(layout, settings, 'FILL')
        draw_sources(layout, settings, 'FILL')
        layout.prop(settings, "layout")
        layout.prop(settings, "density")
        draw_saved(layout, context, 'FILL')


class DKP_PT_stack(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_stack"
    bl_parent_id = "DKP_PT_placement"
    bl_label = "Stack Objects"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"CLUTTER","STACK")

    def draw(self, context):
        layout = self.layout
        settings = model.current(context, 'STACK')
        draw_target(layout, settings, 'STACK')
        draw_sources(layout, settings, 'STACK')
        layout.prop(settings, "stack_count")
        layout.prop(settings, "max_height")
        draw_saved(layout, context, 'STACK')


class DKP_PT_brush(PlacementPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_brush"
    bl_parent_id = "DKP_PT_placement"
    bl_label = "Paint Objects"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"CLUTTER","BRUSH")

    def draw(self, context):
        layout = self.layout
        settings = model.current(context, 'BRUSH')
        draw_sources(layout, settings, 'BRUSH')
        layout.prop(settings, "brush_mode", expand=True)
        layout.prop(settings, "radius")
        layout.prop(settings, "density")
        row=layout.row()
        row.enabled=bool(model.sources(settings) or settings.brush_mode=="ERASE")
        row.scale_y=1.25
        operator(row,"placement_interact",'BRUSH',text="Start Brush",icon='BRUSH_DATA')
        layout.label(text="Drag to paint. Enter to apply.")
        draw_saved(layout, context, 'BRUSH', interactive=True)


class AdvancedPanel(PlacementPanel):
    bl_label = "Advanced"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        kind = self.tool_kind
        layout = self.layout
        settings = model.current(context, kind)
        layout.prop(settings, "copy_mode")
        layout.prop(settings, "collision")
        layout.prop(settings, "spacing")
        layout.prop(settings, "seed")
        layout.prop(settings, "rotation")
        layout.prop(settings, "scale_variation")
        if kind in {'SURFACE', 'BRUSH'}:
            layout.prop(settings, "follow_target")
        layout.prop(settings,"align")
        layout.prop(settings,"offset")
        if kind=="STACK":
            layout.prop(settings,"stagger")
        layout.prop(settings,"source_mode",text="Source Method")
        if settings.source_mode=="COLLECTION":
            layout.prop(settings,"source_collection",text="Collection")
        if settings.source_mode=="LIBRARY":
            layout.prop(settings,"use_library_rules")
        if kind != 'STACK' and (kind != 'PATH' or settings.path_mode == 'SPACING'):
            layout.prop(settings, "count")
        if kind in {'FILL', 'STACK'}:
            layout.prop(settings, "padding")
        if kind == 'FILL' and settings.layout == 'STACK':
            layout.prop(settings, "layers")
            layout.prop(settings, "max_height")
            layout.prop(settings, "stagger")
        if kind == 'PATH':
            layout.prop(settings, "start")
            layout.prop(settings, "end")
            layout.prop(settings, "orientation")
            layout.prop(settings, "projection")
            if settings.projection:
                layout.prop(settings, "projection_range")
        assets = model.sources(settings)
        if not assets:
            return
        layout.separator()
        box = layout.box()
        box.prop(settings, "rule_object", text="Edit Asset Rules")
        if settings.rule_object in assets:
            asset = settings.rule_object.detailkit_asset_rules
        elif len(assets) == 1:
            asset = assets[0].detailkit_asset_rules
        else:
            box.label(text="Pick one of the source meshes.")
            return
        box.prop(asset, "upright")
        box.prop(asset, "axes")
        box.prop(asset, "align")
        box.prop(asset, "stackable")
        box.prop(asset, "weight")
        box.prop(asset, "scale_min")
        box.prop(asset, "scale_max")
        box.prop(asset, "spacing")


class DKP_PT_surface_advanced(AdvancedPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_surface_advanced"
    bl_parent_id = "DKP_PT_surface"
    tool_kind = 'SURFACE'


class DKP_PT_path_advanced(AdvancedPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_path_advanced"
    bl_parent_id = "DKP_PT_path"
    tool_kind = 'PATH'


class DKP_PT_fill_advanced(AdvancedPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_fill_advanced"
    bl_parent_id = "DKP_PT_fill"
    tool_kind = 'FILL'


class DKP_PT_stack_advanced(AdvancedPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_stack_advanced"
    bl_parent_id = "DKP_PT_stack"
    tool_kind = 'STACK'


class DKP_PT_brush_advanced(AdvancedPanel, bpy.types.Panel):
    bl_idname = "DKP_PT_brush_advanced"
    bl_parent_id = "DKP_PT_brush"
    tool_kind = 'BRUSH'


CLASSES = (DKP_PT_placement, DKP_PT_clutter, DKP_PT_surface, DKP_PT_path, DKP_PT_fill,
           DKP_PT_stack, DKP_PT_brush, DKP_PT_surface_advanced, DKP_PT_path_advanced,
           DKP_PT_fill_advanced, DKP_PT_stack_advanced, DKP_PT_brush_advanced)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
