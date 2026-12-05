# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import navigation as nav, rigs


def tool_owner(context, kind):
    rig = rigs.active_rig(context)
    if rig and rig[rigs.RIG] == kind:
        return rig
    return context.scene


def path_actions(layout, context, label):
    if context.mode != 'OBJECT':
        layout.label(text="Tab to Object Mode to regenerate.", icon='INFO')
        return
    layout.label(text=label)
    row = layout.row(align=True)
    row.operator("detailkit.edit_path", text="Edit Path", icon='EDITMODE_HLT')
    row.operator("detailkit.regenerate", icon='FILE_REFRESH')
    layout.operator("detailkit.delete", icon='TRASH')


class ViewportPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "DetailKit"


class DETAILKIT_PT_home(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_home"
    bl_label = "DetailKit"

    def draw(self, context):
        layout=self.layout
        state=nav.page(context)
        if state.section=="HOME":
            nav.draw_result(layout,context)
            for section,(title,summary) in nav.SECTIONS.items():
                if section!="HOME":
                    col=layout.column(align=True)
                    nav.section_button(col,section)
                    col.label(text=summary)
        else:
            row=layout.row(align=True)
            row.operator("detailkit.open_section",text="",icon='HOME').section="HOME"
            row.operator_menu_enum("detailkit.open_section","section",text=nav.SECTIONS[state.section][0])
            nav.draw_result(layout,context)


class DETAILKIT_PT_generators(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_generators"
    bl_parent_id = "DETAILKIT_PT_home"
    bl_label = "Generate"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"GENERATORS")

    def draw(self, context):
        from . import workflow
        layout=self.layout
        if nav.page(context).generator_picking:
            workflow.draw(layout,context,"GENERATOR")
        else:
            layout.operator("detailkit.browse_components",text="Change Component",icon='ASSET_MANAGER')


class DETAILKIT_PT_pipes_cables(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_pipes_cables"
    bl_parent_id = "DETAILKIT_PT_generators"
    bl_label = "Pipes and Cables"

    @classmethod
    def poll(cls,context):
        return False

    def draw(self, context):
        pass


class DETAILKIT_PT_pipe(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_pipe"
    bl_parent_id = "DETAILKIT_PT_generators"
    bl_label = "Pipe Builder"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"GENERATORS","PIPE")

    def draw(self, context):
        layout = self.layout
        owner = tool_owner(context, 'PIPE')
        settings = owner.detailkit_pipe
        if owner == context.scene:
            layout.label(text="Utility Pipe",icon='CURVE_PATH')
        else:
            path_actions(layout, context, "Move or add route points in Edit Mode.")
        column = layout.column(align=True)
        column.enabled = context.mode == 'OBJECT'
        column.prop(settings, "diameter")
        column.prop(settings,"corner_radius",text="Bend Radius")
        column.prop(settings,"brackets")
        if owner==context.scene:
            action=layout.row()
            action.scale_y=1.25
            action.operator("detailkit.draw",text="Draw Pipe",icon='GREASEPENCIL').kind='PIPE'
            layout.label(text="Click points. Enter to finish.")
        if owner != context.scene and context.mode == 'OBJECT':
            layout.label(text="Regenerate to apply changes.", icon='INFO')


class DETAILKIT_PT_pipe_advanced(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_pipe_advanced"
    bl_parent_id = "DETAILKIT_PT_pipe"
    bl_label = "Advanced"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        owner = tool_owner(context, 'PIPE')
        settings = owner.detailkit_pipe
        layout = self.layout
        layout.enabled = context.mode == 'OBJECT'
        layout.prop(settings, "elbows")
        layout.prop(settings,"connectors")
        if owner==context.scene:
            layout.operator("detailkit.pipe_from_curve",icon='CURVE_DATA')
        if settings.brackets:
            layout.prop(settings, "bracket_spacing")
            layout.prop(settings, "mount_distance")
            layout.prop(settings, "wall_direction")
        layout.prop(settings, "material")
        layout.prop(settings, "hardware_material")
        if owner == context.scene:
            layout.prop(owner, "detailkit_pipe_offset")


class DETAILKIT_PT_cable(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_cable"
    bl_parent_id = "DETAILKIT_PT_generators"
    bl_label = "Cable Builder"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"GENERATORS","CABLE")

    def draw(self, context):
        layout = self.layout
        owner = tool_owner(context, 'CABLE')
        settings = owner.detailkit_cable
        if owner == context.scene:
            layout.operator("detailkit.draw", text="Place Cable Anchors", icon='GREASEPENCIL').kind = 'CABLE'
            layout.label(text="Click the two ends in the viewport.")
            layout.operator("detailkit.cable_from_objects", icon='OBJECT_DATA')
        else:
            path_actions(layout, context, "Move either anchor in Edit Mode.")
        column = layout.column(align=True)
        column.enabled = context.mode == 'OBJECT'
        column.prop(settings, "diameter")
        column.prop(settings, "sag")
        column.prop(settings, "count")
        if settings.count > 1:
            column.prop(settings, "layout")
        column.prop(settings, "hardware")
        if owner != context.scene and context.mode == 'OBJECT':
            layout.label(text="Regenerate to apply changes.", icon='INFO')


class DETAILKIT_PT_cable_advanced(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_cable_advanced"
    bl_parent_id = "DETAILKIT_PT_cable"
    bl_label = "Advanced"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        owner = tool_owner(context, 'CABLE')
        settings = owner.detailkit_cable
        layout = self.layout
        layout.enabled = context.mode == 'OBJECT'
        if settings.count > 1:
            layout.prop(settings, "spacing")
        layout.prop(settings, "variation")
        if settings.variation > 0:
            layout.prop(settings, "seed")
        layout.prop(settings, "material")
        layout.prop(settings, "hardware_material")
        if owner == context.scene:
            layout.prop(owner, "detailkit_cable_offset")


class DETAILKIT_PT_legacy_connections(ViewportPanel, bpy.types.Panel):
    bl_idname = "DETAILKIT_PT_legacy_connections"
    bl_parent_id = "DETAILKIT_PT_generators"
    bl_label = "Connection Points"

    @classmethod
    def poll(cls,context):
        return nav.show(context,"GENERATORS",nav.page(context).generator) and nav.page(context).generator in {"PIPE","CABLE"}
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        self.layout.prop(context.scene, "detailkit_snap_ports")
        self.layout.label(text="Press S while drawing to switch snapping.")
        rig = rigs.active_rig(context)
        if rig and rig.detailkit_port_bindings:
            for binding in rig.detailkit_port_bindings:
                self.layout.label(text=binding.owner_name + " / " + binding.key,
                                  icon='LINKED' if binding.owner else 'ERROR')
            self.layout.operator("detailkit.legacy_disconnect", icon='UNLINKED')


CLASSES = (DETAILKIT_PT_home, DETAILKIT_PT_generators, DETAILKIT_PT_pipes_cables, DETAILKIT_PT_pipe, DETAILKIT_PT_pipe_advanced,
           DETAILKIT_PT_cable, DETAILKIT_PT_cable_advanced, DETAILKIT_PT_legacy_connections)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
