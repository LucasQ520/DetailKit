# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar navigation and ownership-aware links to existing tools."""
import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator, PropertyGroup, WindowManager

SECTIONS={
    "HOME":("Home",""),
    "LIBRARY":("Library","Browse props, decals, and presets"),
    "GENERATORS":("Generate","Build pipes, cables, and fixtures"),
    "ARRANGE":("Arrange","Place, fill, stack, and paint objects"),
    "DECALS":("Decals","Project images and add signs"),
    "ENVIRONMENT":("Environment","Dress a scene using zones"),
}
ICONS={"HOME":"HOME","LIBRARY":"ASSET_MANAGER","GENERATORS":"MOD_BUILD","ARRANGE":"ORIENTATION_NORMAL","DECALS":"IMAGE_DATA","ENVIRONMENT":"SCENE_DATA"}
GENERATORS={"PIPE":"Pipe Builder","CABLE":"Cable Builder","VENT":"Ventilation","DRAIN":"Drainage",
            "STRUCTURE":"Structures","UTILITY":"Utilities","MICRO":"Micro Details"}
PLACE={"SURFACE":"Place Objects","PATH":"Repeat Along Path"}
CLUTTER={"FILL":"Fill a Surface","STACK":"Stack Objects","BRUSH":"Paint Objects"}
ARRANGE={key:(PLACE|CLUTTER)[key] for key in ("SURFACE","FILL","STACK","BRUSH","PATH")}
DECALS={"PLACE":"Place","BRUSH":"Paint","SIGN":"Text & Sign","MEDIA":"Manage Decals",
        "EDIT":"Edit Selected Decal"}
GENERATOR_DEFAULTS={"VENT":"RECT_DUCT","DRAIN":"FLOOR_DRAIN","STRUCTURE":"SAFETY_RAIL",
                    "UTILITY":"JUNCTION_BOX","MICRO":"HEX_BOLT"}


def section_items():
    return [(key,label,description,ICONS[key],i) for i,(key,(label,description)) in enumerate(SECTIONS.items())]


def items(options):
    return [(key,label,"") for key,label in options.items()]


def generator_changed(state,context):
    if not context or not context.scene:
        return
    from .architecture import schema
    key=state.generator
    if key in GENERATOR_DEFAULTS:
        draft=schema.draft(context.scene,key)
        if not draft.component:
            schema.configure(draft,GENERATOR_DEFAULTS[key])


def reset_decal_page(state,_context):
    state.decal_page=0


def reset_generator_page(state,_context):
    state.generator_page=0


class DetailKitNavigation(PropertyGroup):
    section: EnumProperty(name="Section",items=section_items(),default="HOME")
    generator: EnumProperty(name="Tool",items=items(GENERATORS),default="PIPE",update=generator_changed)
    arrange: EnumProperty(name="Action",items=items(ARRANGE),default="SURFACE")
    generator_picking: BoolProperty(default=True)
    generator_query: StringProperty(name="Search Components",update=reset_generator_page)
    generator_category: StringProperty()
    generator_page: IntProperty(min=0)
    decal_query: StringProperty(name="Search Decals",update=reset_decal_page)
    decal_category: StringProperty()
    decal_page: IntProperty(min=0)
    decal_edit_mix: BoolProperty(name="Choose Mix",description="Tap thumbnails to add or remove decals from the brush mix")
    decals: EnumProperty(name="Tool",items=items(DECALS),default="PLACE")


def page(context):
    return context.window_manager.detailkit_navigation


def show(context,section,tool=None):
    state=page(context)
    if section in {"PLACEMENT","CLUTTER"}:
        return state.section=="ARRANGE" and (state.arrange==tool if tool else
            state.arrange in (PLACE if section=="PLACEMENT" else CLUTTER))
    if state.section!=section:
        return False
    if section=="GENERATORS" and tool and state.generator_picking:
        return False
    prop={"GENERATORS":"generator","ARRANGE":"arrange","DECALS":"decals"}.get(section)
    return tool is None or prop is not None and getattr(state,prop)==tool


def open_tool(context,section,tool=None):
    nav=page(context)
    section="ARRANGE" if section in {"PLACEMENT","CLUTTER"} else section
    nav.section=section
    if tool:
        setattr(nav,{"GENERATORS":"generator","ARRANGE":"arrange","DECALS":"decals"}[section],tool)
        if section=="GENERATORS":
            nav.generator_picking=False


def clear_previews(context):
    from .placement import preview
    from .environment import overlay
    preview.clear_preview(context)
    overlay.clear(context)


class DETAILKIT_OT_section(Operator):
    bl_idname="detailkit.open_section"
    bl_label="Open DetailKit Section"
    bl_description="Open one DetailKit section"
    section: EnumProperty(items=section_items())

    def execute(self,context):
        clear_previews(context)
        open_tool(context,self.section)
        return {'FINISHED'}


def section_button(layout,section):
    label,_=SECTIONS[section]
    layout.operator("detailkit.open_section",text=label,icon=ICONS[section]).section=section


def result(context):
    """Resolve native controllers without treating duplicated output children as owned."""
    from . import rigs
    from .architecture import lifecycle,schema
    from .decals import model as decal
    from .placement import model as placement
    obj=context.active_object
    if not obj:
        return None
    rig=rigs.active_rig(context)
    if rig:
        return rig,"GENERATORS",rig[rigs.RIG],GENERATORS[rig[rigs.RIG]],None
    arch=lifecycle.active(context)
    if arch:
        spec=schema.COMPONENTS.get(arch.detailkit_arch.component)
        if spec:
            native=arch.detailkit_arch
            target=native.repeat_target or native.recess_target
            return arch,"GENERATORS",spec.category,spec.name,target
    decal_root=decal.active(context)
    if decal_root:
        return decal_root,"DECALS","EDIT","Text Sign" if decal_root[decal.TAG]=="SIGN" else "Decal",decal_root.detailkit_decal.target
    group=placement.active_root(context)
    if group:
        key=group[placement.KIND]
        settings=group.detailkit_placement_settings
        target=settings.target or next((ref.object for ref in settings.paths if ref.object),None)
        category="PLACEMENT" if key in PLACE else "CLUTTER"
        return group,category,key,placement.KINDS[key],target
    return None


def environment_layer(context,root):
    from .environment import model
    key=root.get(model.OWNER)
    if key:
        state=model.settings(context.scene)
        for i,layer in enumerate(state.layers):
            if layer.uid==key and any(ref.object==root for ref in layer.roots):
                return i,layer
    return None


class DETAILKIT_OT_focus_result(Operator):
    bl_idname="detailkit.focus_result"
    bl_label="Edit Selected Detail"
    bl_description="Open the tool settings for the selected detail and its controller"
    scope: EnumProperty(items=[("NATIVE","Edit Detail",""),("LAYER","Open Owning Layer",""),("TARGET","Select Target","")])

    @classmethod
    def poll(cls,context):
        return context.mode=="OBJECT" and result(context) is not None

    def execute(self,context):
        from . import rigs
        from .environment import model
        from .placement import model as placement
        root,section,tool,_,target=result(context)
        clear_previews(context)
        if self.scope=="LAYER":
            entry=environment_layer(context,root)
            if not entry:
                return {'CANCELLED'}
            index,_=entry
            open_tool(context,"ENVIRONMENT")
            model.settings(context.scene).layer_index=index
        elif self.scope=="TARGET":
            if not target or target.name not in context.view_layer.objects or not target.visible_get():
                self.report({'WARNING'},"The target is missing or hidden in this view layer.")
                return {'CANCELLED'}
            rigs.select(context,target)
        else:
            rigs.select(context,root)
            if root.get(placement.KIND):
                context.scene.detailkit_placement_edit=root
            open_tool(context,section,tool)
        return {'FINISHED'}


def draw_result(layout,context):
    record=result(context)
    if not record:
        return
    root,section,tool,label,target=record
    state=page(context)
    focused=show(context,section,tool)
    if state.section!="HOME" and not focused:
        op=layout.operator("detailkit.focus_result",text="Edit Detail",icon='GREASEPENCIL')
        op.scope="NATIVE"
        return
    hint=focused and root.get("detailkit_endpoint_hint")
    entry=environment_layer(context,root)
    if focused and not(target or hint or entry or section=="DECALS"):
        return
    box=layout.box()
    if not focused:
        box.label(text=label,icon='OUTLINER_OB_EMPTY')
    row=box.row(align=True)
    if not focused:
        row.operator("detailkit.focus_result",text="Edit Detail",icon='GREASEPENCIL').scope="NATIVE"
    if target:
        op=row.operator("detailkit.focus_result",text="Target",icon='EYEDROPPER')
        op.scope="TARGET"
    elif focused and section=="DECALS":
        box.label(text="Projection target missing",icon='INFO')
    if hint:
        box.label(text="Editable service endpoint",icon='INFO')
    if entry:
        box.operator("detailkit.focus_result",text="Open Environment Layer",icon='OUTLINER_COLLECTION').scope="LAYER"


CLASSES=(DetailKitNavigation,DETAILKIT_OT_section,DETAILKIT_OT_focus_result)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    WindowManager.detailkit_navigation=bpy.props.PointerProperty(type=DetailKitNavigation)


def unregister():
    del WindowManager.detailkit_navigation
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

