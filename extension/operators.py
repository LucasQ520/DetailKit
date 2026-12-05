# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
import gpu
from bpy.props import EnumProperty
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import intersect_line_plane

from . import cable, pipe, ports, rigs, viewport
from .geometry import EPSILON

BUILDERS = {'PIPE': pipe.build, 'CABLE': cable.build}


def legacy_profile(owner,kind):
    size=rigs.options(owner,kind).diameter
    return (kind,'ROUND' if kind=='PIPE' else 'CABLE',size,size)


def import_source(context):
    obj = context.active_object
    return (obj if obj and obj.type == 'CURVE' and obj.select_get()
            and not obj.get(rigs.RIG) and not obj.get(rigs.OUTPUT) else None)


def selected_anchors(context):
    objects = context.selected_objects
    active = context.active_object
    if len(objects) == 2 and active in objects and not any(
        obj.get(rigs.RIG) or obj.get(rigs.OUTPUT) for obj in objects
    ):
        first = next(obj for obj in objects if obj != active)
        return [first.matrix_world.translation, active.matrix_world.translation]
    return None


class DETAILKIT_OT_draw(bpy.types.Operator):
    bl_idname = "detailkit.draw"
    bl_label = "Place Points"
    bl_description = "Place points on surfaces or on the view plane through the 3D Cursor"
    bl_options = {'UNDO'}

    kind: EnumProperty(
        items=[('PIPE', 'Pipe', ""), ('CABLE', 'Cable', "")], options={'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        self.area = context.area
        if len(context.space_data.region_quadviews):
            self.report({'WARNING'}, "Exit Quad View before placing points.")
            return {'CANCELLED'}
        self.region = next(region for region in self.area.regions if region.type == 'WINDOW')
        self.view = context.space_data.region_3d
        self.cursor = context.scene.cursor.location.copy()
        key = "detailkit_" + self.kind.lower() + "_offset"
        self.offset = getattr(context.scene, key)
        self.points = []
        self.bindings = []
        self.snapping = context.scene.detailkit_snap_ports
        self.port_config = legacy_profile(context.scene,self.kind)
        self.matches = ports.candidates(context,*self.port_config) if self.snapping else []
        self.hover_port = None
        self.preview = None
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_preview, (), 'WINDOW', 'POST_VIEW')
        self.workspace = context.workspace
        self.workspace.status_text_set(
            ("DetailKit    Click: add point    Enter: finish    Backspace: remove last    Esc: cancel"
             if self.kind == 'PIPE' else
             "DetailKit    Click two cable anchors    Backspace: remove first anchor    Esc: cancel")
            + "    S: toggle port snap"
        )
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def draw_preview(self):
        if bpy.context.region != self.region:
            return
        if self.matches:
            ports.draw(self.matches,self.hover_port)
        points = self.points + ([self.preview] if self.preview is not None else [])
        if not points:
            return
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind()
        shader.uniform_float("color", (0.19, 0.83, 0.95, 1.0))
        if len(points) > 1:
            batch_for_shader(shader, 'LINE_STRIP', {"pos": points}).draw(shader)
        gpu.state.point_size_set(8.0)
        try:
            batch_for_shader(shader, 'POINTS', {"pos": points}).draw(shader)
        finally:
            gpu.state.point_size_set(1.0)

    def point_at(self, context, event):
        mouse = viewport.position(self.area,self.region,event)
        self.hover_port = None
        if mouse is None:
            return None
        if self.matches:
            self.hover_port = ports.nearest(self.matches,self.region,self.view,mouse)
            if self.hover_port:
                return ports.world(self.hover_port).point
        origin,ray = viewport.ray(self.region,self.view,mouse)
        hit, location, normal, *_ = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, ray)
        if hit:
            return location + normal * self.offset
        plane_normal = self.view.view_rotation @ Vector((0, 0, 1))
        return intersect_line_plane(origin, origin + ray, self.cursor, plane_normal)

    def cleanup(self):
        if getattr(self, "handle", None):
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
            self.handle = None
            self.workspace.status_text_set(None)
            self.area.tag_redraw()

    def cancel(self, context):
        self.cleanup()

    def finish(self, context):
        self.cleanup()
        try:
            root=rigs.create(context, self.kind, points=self.points, build=BUILDERS[self.kind])
            for index,match in enumerate(self.bindings):
                ports.bind(root,index,match)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        self.report({'INFO'}, "Created an editable " + rigs.TOOLS[self.kind].lower() + " path.")
        return {'FINISHED'}

    def modal(self, context, event):
        if context.area != self.area or context.mode != 'OBJECT':
            self.cleanup()
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self.cleanup()
            return {'CANCELLED'}
        if event.type == 'MOUSEMOVE':
            self.preview = self.point_at(context, event)
            self.area.tag_redraw()
            return {'PASS_THROUGH'}
        if event.value != 'PRESS':
            return {'PASS_THROUGH'}
        if event.type == 'S':
            self.snapping = not self.snapping
            self.matches = ports.candidates(context,*self.port_config) if self.snapping else []
            self.preview = self.point_at(context,event)
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'BACK_SPACE':
            if self.points:
                self.points.pop()
                self.bindings.pop()
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type in {'RET', 'NUMPAD_ENTER'}:
            if len(self.points) < 2:
                self.report({'WARNING'}, "Place at least two points.")
                return {'RUNNING_MODAL'}
            return self.finish(context)
        if event.type == 'LEFTMOUSE' and not (event.alt or event.oskey or event.ctrl or event.shift):
            point = self.point_at(context, event)
            if point is None:
                return {'RUNNING_MODAL'}
            if not self.points or (point - self.points[-1]).length > EPSILON:
                self.points.append(point)
                self.bindings.append(self.hover_port)
            if self.kind == 'CABLE' and len(self.points) == 2:
                return self.finish(context)
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


class DETAILKIT_OT_pipe_from_curve(bpy.types.Operator):
    bl_idname = "detailkit.pipe_from_curve"
    bl_label = "Build from Selected Curve"
    bl_description = "Copy the controls of an open Poly or Bézier curve into an editable DetailKit path"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and import_source(context) is not None

    def execute(self, context):
        try:
            rigs.create(context, 'PIPE', source=import_source(context), build=pipe.build)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class DETAILKIT_OT_cable_from_objects(bpy.types.Operator):
    bl_idname = "detailkit.cable_from_objects"
    bl_label = "Build from Two Objects"
    bl_description = "Copy the origins of the two selected objects into an editable cable path"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_anchors(context) is not None

    def execute(self, context):
        try:
            rigs.create(context, 'CABLE', points=selected_anchors(context), build=cable.build)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class DETAILKIT_OT_edit_path(bpy.types.Operator):
    bl_idname = "detailkit.edit_path"
    bl_label = "Edit Path"
    bl_description = "Enter Curve Edit Mode on the selected DetailKit path"

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and rigs.active_rig(context) is not None

    def execute(self, context):
        rigs.select(context, rigs.active_rig(context))
        return bpy.ops.object.mode_set(mode='EDIT')


class DETAILKIT_OT_regenerate(bpy.types.Operator):
    bl_idname = "detailkit.regenerate"
    bl_label = "Regenerate"
    bl_description = "Rebuild this path's generated parts from its current points and settings"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and rigs.active_rig(context) is not None

    def execute(self, context):
        rig = rigs.active_rig(context)
        try:
            with ports.rebase(rig,legacy_profile(rig,rig[rigs.RIG])) as missing:
                rigs.regenerate(rig, BUILDERS[rig[rigs.RIG]])
            if missing:
                self.report({'WARNING'},"Kept last locations for unresolved connections: "+", ".join(missing))
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        rigs.select(context, rig)
        return {'FINISHED'}


class DETAILKIT_OT_delete(bpy.types.Operator):
    bl_idname = "detailkit.delete"
    bl_label = "Delete Detail"
    bl_description = "Delete the selected DetailKit path and the parts generated by it"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and rigs.active_rig(context) is not None

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        rigs.delete_rig(rigs.active_rig(context))
        return {'FINISHED'}


class DETAILKIT_OT_legacy_disconnect(bpy.types.Operator):
    bl_idname="detailkit.legacy_disconnect"
    bl_label="Clear Connections"
    bl_description="Keep the path at its current control points and clear its saved connections"
    bl_options={'UNDO'}

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT' and rigs.active_rig(context) is not None

    def execute(self,context):
        rigs.active_rig(context).detailkit_port_bindings.clear()
        return {'FINISHED'}


CLASSES = (DETAILKIT_OT_legacy_disconnect, DETAILKIT_OT_draw, DETAILKIT_OT_pipe_from_curve, DETAILKIT_OT_cable_from_objects,
           DETAILKIT_OT_edit_path, DETAILKIT_OT_regenerate, DETAILKIT_OT_delete)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
