# SPDX-License-Identifier: GPL-3.0-or-later
from math import radians

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy_extras import view3d_utils

from .. import rigs
from . import model, preview
from .planners import Planner, Stamp

KIND_ITEMS = [(key, label, "") for key, label in model.KINDS.items()]


def kind_property():
    return EnumProperty(items=KIND_ITEMS, options={'SKIP_SAVE'})


def store_stamp(settings, stamp):
    stamp.save(settings.stamps.add())


class DKP_OT_capture_sources(bpy.types.Operator):
    bl_idname = "detailkit.capture_sources"
    bl_label = "Use Selected Meshes"
    bl_description = "Capture the selected original meshes as asset variations"
    bl_options = {'UNDO'}
    kind: kind_property()

    def execute(self, context):
        settings=model.current(context,self.kind)
        selected=sorted((obj for obj in context.selected_objects
                         if obj!=settings.target and model.eligibility(obj)),key=lambda obj:obj.name_full)
        if not selected:
            self.report({'ERROR'}, "Select one or more original meshes in Object Mode.")
            return {'CANCELLED'}
        settings.sources.clear()
        for obj in selected:
            settings.sources.add().object = obj
        settings.source_mode = 'OBJECTS'
        settings.rule_object = selected[0]
        preview.clear_preview(context)
        self.report({'INFO'}, f"Captured {len(selected)} source meshes.")
        return {'FINISHED'}


class DKP_OT_capture_target(bpy.types.Operator):
    bl_idname = "detailkit.capture_target"
    bl_label = "Use Active Mesh / Selected Faces"
    bl_description = "Capture the active mesh or, in Mesh Edit Mode, the selected faces only"
    bl_options = {'UNDO'}
    kind: kind_property()

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != 'MESH' or obj.get(model.OUTPUT) or obj.get(rigs.OUTPUT):
            self.report({'ERROR'}, "Make a target mesh active. To use specific faces, select them in Edit Mode.")
            return {'CANCELLED'}
        indices = []
        if context.mode == 'EDIT_MESH':
            bm = bmesh.from_edit_mesh(obj.data)
            bm.faces.index_update()
            indices = [face.index for face in bm.faces if face.select and not face.hide]
            if not indices:
                self.report({'ERROR'}, "Select at least one visible face of the target mesh.")
                return {'CANCELLED'}
        elif context.mode != 'OBJECT':
            self.report({'ERROR'}, "Capture a target in Object Mode or Mesh Edit Mode.")
            return {'CANCELLED'}
        settings = model.current(context, self.kind)
        settings.target = obj
        settings.faces.clear()
        for index in indices:
            settings.faces.add().index = index
        preview.clear_preview(context)
        self.report({'INFO'}, f"Captured {len(indices)} faces." if indices else f"Target: {obj.name}.")
        return {'FINISHED'}


class DKP_OT_capture_paths(bpy.types.Operator):
    bl_idname = "detailkit.capture_paths"
    bl_label = "Use Selected Curves"
    bl_description = "Capture selected open or cyclic Poly or Bézier curves as editable sources"
    bl_options = {'UNDO'}

    def execute(self, context):
        selected = sorted((obj for obj in context.selected_objects
                           if obj.type == 'CURVE' and not obj.get(rigs.OUTPUT)), key=lambda obj: obj.name_full)
        if not selected:
            self.report({'ERROR'}, "Select one or more Poly or Bézier curve objects.")
            return {'CANCELLED'}
        settings = model.current(context, 'PATH')
        settings.paths.clear()
        for obj in selected:
            settings.paths.add().object = obj
        preview.clear_preview(context)
        return {'FINISHED'}


class DKP_OT_clear_target(bpy.types.Operator):
    bl_idname = "detailkit.clear_placement_target"
    bl_label = "Clear Target"
    bl_description = "Clear the target and any captured faces"
    bl_options = {'UNDO'}
    kind: kind_property()

    def execute(self, context):
        settings = model.current(context, self.kind)
        settings.target = None
        settings.faces.clear()
        preview.clear_preview(context)
        return {'FINISHED'}


class DKP_OT_pin(bpy.types.Operator):
    bl_idname = "detailkit.placement_pin"
    bl_label = "Pin Group Settings"
    bl_description = "Keep editing this group while selecting other scene objects"
    kind: kind_property()

    def execute(self, context):
        if model.pinned(context, self.kind):
            context.scene.detailkit_placement_edit = None
        else:
            context.scene.detailkit_placement_edit = model.active_root(context, self.kind)
        return {'FINISHED'}


class DKP_OT_preview(bpy.types.Operator):
    bl_idname = "detailkit.placement_preview"
    bl_label = "Preview"
    bl_description = "Show a temporary viewport preview with the current settings"
    kind: kind_property()

    def execute(self, context):
        if preview.preview_kind(context) == self.kind:
            preview.clear_preview(context)
            return {'FINISHED'}
        if context.mode != 'OBJECT':
            self.report({'ERROR'}, "Return to Object Mode after capturing the faces.")
            return {'CANCELLED'}
        group = model.edit_root(context, self.kind)
        try:
            items = Planner(context, self.kind, model.current(context, self.kind), group).auto()
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        if not items:
            self.report({'WARNING'}, "No placements fit the saved points and settings.")
            return {'CANCELLED'}
        preview.set_preview(context, self.kind, items)
        self.report({'INFO'}, f"Previewing {len(items)} placements.")
        return {'FINISHED'}


class DKP_OT_generate(bpy.types.Operator):
    bl_idname = "detailkit.placement_generate"
    bl_label = "Generate"
    bl_description = "Generate or replace this group's placements using its saved inputs"
    bl_options = {'UNDO'}
    kind: kind_property()

    def execute(self, context):
        if context.mode != 'OBJECT':
            self.report({'ERROR'}, "Return to Object Mode before generating.")
            return {'CANCELLED'}
        group = model.edit_root(context, self.kind)
        settings = model.current(context, self.kind)
        if not group and self.kind in {'SURFACE', 'BRUSH'}:
            self.report({'ERROR'}, "Start the interactive tool to record viewport placements.")
            return {'CANCELLED'}
        try:
            planner = Planner(context, self.kind, settings, group)
            items = planner.auto()
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        if not items and self.kind != 'BRUSH':
            self.report({'WARNING'}, "No placements fit. The previous results are still present.")
            return {'CANCELLED'}
        created = group is None
        if created:
            group = model.create_group(context, self.kind, settings)
            if self.kind == 'STACK' and not settings.target:
                store_stamp(group.detailkit_placement_settings, Stamp(planner.cursor, planner.cursor * 0))
        try:
            model.replace(group, items)
        except Exception:
            if created:
                model.delete(group)
            raise
        rigs.select(context, group)
        preview.clear_preview(context)
        self.report({'INFO'}, f"Generated {len(items)} placements.")
        return {'FINISHED'}


class DKP_OT_group_action(bpy.types.Operator):
    bl_idname = "detailkit.placement_group_action"
    bl_label = "Placement Group Action"
    bl_options = {'UNDO'}
    kind: kind_property()
    action: EnumProperty(items=[
        ('SELECT', "Select Results", "Select the registered placed objects"),
        ('EDITABLE', "Make Editable", "Make each registered placement's mesh single-user"),
        ('DELETE', "Delete Group", "Delete the group and its registered outputs"),
    ], options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if self.action == 'DELETE':
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        group = model.edit_root(context, self.kind)
        if not group or context.mode != 'OBJECT':
            self.report({'ERROR'}, "Select a placement group in Object Mode.")
            return {'CANCELLED'}
        if self.action == 'SELECT':
            rigs.select(context, group)
            for obj in model.registered_outputs(group):
                if obj.name in context.view_layer.objects:
                    obj.select_set(True)
        elif self.action == 'EDITABLE':
            model.make_editable(group)
            self.report({'INFO'}, "The result meshes are now independent of their sources.")
        else:
            if context.scene.detailkit_placement_edit == group:
                context.scene.detailkit_placement_edit = None
            selected = context.view_layer.objects.active
            if selected == group or selected in model.registered_outputs(group):
                context.view_layer.objects.active = None
            model.delete(group)
            context.view_layer.update()
        preview.clear_preview(context)
        return {'FINISHED'}


class DKP_OT_interact(bpy.types.Operator):
    bl_idname = "detailkit.placement_interact"
    bl_label = "Start In Viewport"
    bl_description = "Preview on the surface, then click to place or drag to paint"
    bl_options = {'UNDO'}
    kind: kind_property()
    new_source: BoolProperty(default=False,options={'HIDDEN','SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.area is not None and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        if self.kind not in {'SURFACE', 'BRUSH'}:
            return {'CANCELLED'}
        if len(context.space_data.region_quadviews):
            self.report({'ERROR'}, "Exit Quad View before placing assets.")
            return {'CANCELLED'}
        self.area = context.area
        self.area_pointer = self.area.as_pointer()
        self.region = next(region for region in self.area.regions if region.type == 'WINDOW')
        self.space = context.space_data
        self.group = None if self.new_source else model.edit_root(context, self.kind)
        self.settings = self.group.detailkit_placement_settings if self.group else model.draft(context.scene,self.kind)
        self.workspace = context.workspace
        self.hidden = []
        if self.group:
            for obj in model.registered_outputs(self.group):
                if obj.name in context.view_layer.objects:
                    self.hidden.append((obj, obj.hide_get()))
                    obj.hide_set(True)
        try:
            self.planner = Planner(context, self.kind, self.settings, self.group)
            self.planner.replay(self.settings.stamps)
        except ValueError as error:
            self.cleanup()
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        self.edits = []
        self.sequence = len(self.settings.stamps)
        self.brush = self.kind == 'BRUSH'
        self.erase = self.brush and self.settings.brush_mode == 'ERASE'
        self.radius = self.settings.radius
        self.painting = False
        self.last_dab = None
        self.hit = None
        self.axis = 2
        self.rotation = [0.0, 0.0, 0.0]
        self.size_factor = 1.0
        self.variant = -1
        self.overlay = preview.Overlay(self.planner.index.items)
        preview.clear_preview(context)
        preview.begin(context, self.area, self.overlay)
        self.status()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def status(self):
        if self.brush:
            mode = "Erase" if self.erase else "Paint"
            description = f"{mode}  •  Drag: stroke   E: switch mode   [ ]: radius   Enter: apply   Esc: cancel"
        else:
            description = "Click: place   Q/E: rotate   X/Y/Z: axis   [ ]: scale   V: variation   Enter: apply   Esc: cancel"
        self.workspace.status_text_set(description)

    def cleanup(self):
        for obj, hidden in self.hidden:
            obj.hide_set(hidden)
        self.hidden.clear()
        preview.end(self.area_pointer)
        self.workspace.status_text_set(None)

    def cancel(self, context):
        self.cleanup()

    def hit_at(self, event):
        x, y = event.mouse_x, event.mouse_y
        local = (x - self.region.x, y - self.region.y)
        if not (0 <= local[0] < self.region.width and 0 <= local[1] < self.region.height):
            return None
        for overlay in self.area.regions:
            shown = ((overlay.type == 'UI' and self.space.show_region_ui)
                     or (overlay.type == 'TOOLS' and self.space.show_region_toolbar))
            if shown and overlay.x <= x < overlay.x + overlay.width and overlay.y <= y < overlay.y + overlay.height:
                return None
        view = self.space.region_3d
        origin = view3d_utils.region_2d_to_origin_3d(self.region, view, local, clamp=10000.0)
        direction = view3d_utils.region_2d_to_vector_3d(self.region, view, local)
        return self.planner.world.ray(origin, direction)

    def stamp(self):
        point, normal, target = self.hit
        source = self.planner.ordered[self.variant].source if self.variant >= 0 else None
        return Stamp(point.copy(), normal.copy(), tuple(self.rotation), self.size_factor,
                     self.erase, self.radius, self.sequence, source,
                     target if self.settings.follow_target else None)

    def refresh(self):
        self.overlay.hover = None
        self.overlay.circle = None
        if self.hit:
            if self.brush:
                self.overlay.circle = (self.hit[0], self.hit[1], self.radius, self.erase)
            else:
                self.overlay.hover, self.overlay.valid = self.planner.surface(self.stamp(), commit=False)
        self.area.tag_redraw()

    def dab(self):
        point = self.hit[0]
        interval = max(0.01, self.radius * 0.28, self.settings.spacing * 0.5)
        if self.last_dab is not None:
            distance = (self.last_dab - point).length
            if distance < interval:
                return
            count = min(8, int(distance / interval))
        else:
            count = 1
        for index in range(1, count + 1):
            stamp = self.stamp()
            if index != count:
                reach = self.radius * 0.6
                anchor = self.last_dab.lerp(point, index / count)
                hit = self.planner.world.ray(anchor + stamp.normal * reach, -stamp.normal, reach * 2)
                if hit is None or hit[1].dot(stamp.normal) < 0.62:
                    continue
                stamp.point, stamp.normal = hit[:2]
                if self.settings.follow_target:
                    stamp.target = hit[2]
            self.planner.brush_dab(stamp)
            self.edits.append(stamp)
            self.sequence += 1
        self.last_dab = point.copy()

    def finish(self, context):
        self.cleanup()
        if not self.edits or (not self.group and not self.planner.index.items):
            return {'CANCELLED'}
        group = self.group or model.create_group(context, self.kind, self.settings)
        try:
            model.replace(group, self.planner.result)
        except Exception:
            if not self.group:
                model.delete(group)
            raise
        settings = group.detailkit_placement_settings
        for stamp in self.edits:
            store_stamp(settings, stamp)
        if self.brush:
            settings.radius = self.radius
        rigs.select(context, group)
        self.report({'INFO'}, f"Saved {len(self.planner.index.items)} placements.")
        return {'FINISHED'}

    def modal(self, context, event):
        if context.area != self.area or context.mode != 'OBJECT':
            self.cleanup()
            return {'CANCELLED'}
        if event.type == 'MOUSEMOVE':
            self.hit = self.hit_at(event)
            if self.hit and self.painting:
                self.dab()
            self.refresh()
            return {'RUNNING_MODAL'} if self.painting else {'PASS_THROUGH'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.painting = False
            self.last_dab = None
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS':
            return {'PASS_THROUGH'}
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cleanup()
            return {'CANCELLED'}
        if event.type in {'RET', 'NUMPAD_ENTER'}:
            return self.finish(context)
        if event.type in {'LEFT_BRACKET', 'RIGHT_BRACKET'}:
            factor = 1.15 if event.type == 'RIGHT_BRACKET' else 1.0 / 1.15
            if self.brush:
                self.radius = min(100.0, max(0.01, self.radius * factor))
            else:
                self.size_factor = min(20.0, max(0.05, self.size_factor * factor))
        elif self.brush and event.type == 'E':
            self.erase = not self.erase
            self.status()
        elif not self.brush and event.type in {'X', 'Y', 'Z'}:
            self.axis = 'XYZ'.index(event.type)
        elif not self.brush and event.type in {'Q', 'E'}:
            self.rotation[self.axis] += radians(15 if event.type == 'E' else -15)
        elif not self.brush and event.type == 'V':
            self.variant = (self.variant + 1) % len(self.planner.ordered)
        elif event.type == 'LEFTMOUSE' and not (event.shift or event.alt or event.ctrl or event.oskey):
            self.hit = self.hit_at(event)
            if not self.hit:
                return {'RUNNING_MODAL'}
            if self.brush:
                self.painting = True
                self.dab()
            else:
                stamp = self.stamp()
                _, allowed = self.planner.surface(stamp)
                if allowed:
                    self.edits.append(stamp)
                    self.sequence += 1
                else:
                    self.report({'WARNING'}, "There is no clearance here, or the group has reached its limit.")
        else:
            return {'PASS_THROUGH'}
        self.refresh()
        return {'RUNNING_MODAL'}


CLASSES = (DKP_OT_capture_sources, DKP_OT_capture_target, DKP_OT_capture_paths, DKP_OT_clear_target,
           DKP_OT_pin, DKP_OT_preview, DKP_OT_generate, DKP_OT_group_action, DKP_OT_interact)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
