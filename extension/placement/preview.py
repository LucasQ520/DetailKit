# SPDX-License-Identifier: GPL-3.0-or-later
from math import cos, pi, sin

import bpy
import gpu
from bpy.app.handlers import persistent
from gpu_extras.batch import batch_for_shader

from ..geometry import frame

_PREVIEWS = {}
_MODAL = {}
_HANDLE = None


def key(context):
    return context.scene.as_pointer()


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def signature(context,kind):
    from . import model
    owner=model.edit_root(context,kind)
    settings=model.current(context,kind)
    fields=("source_mode","copy_mode","use_library_rules","align","follow_target","collision","offset",
            "spacing","count","seed","scale_variation","rotation","density","padding","layout","layers",
            "stack_count","max_height","stagger","path_mode","path_spacing","start","end","tangent",
            "projection","projection_range")
    objects=tuple((ref.object.as_pointer() if ref.object else 0,ref.weight) for ref in settings.sources)
    collection=settings.source_collection
    target=settings.target
    return (owner.as_pointer() if owner else 0,tuple(getattr(settings,field) for field in fields),
            tuple(settings.orientation),objects,collection.as_pointer() if collection else 0,target.as_pointer() if target else 0,
            tuple(ref.index for ref in settings.faces),
            tuple(ref.object.as_pointer() for ref in settings.paths if ref.object))


def set_preview(context, kind, items):
    _PREVIEWS[key(context)] = (kind, Overlay(items),signature(context,kind))
    redraw()


def preview_kind(context):
    shown = _PREVIEWS.get(key(context))
    if shown and shown[2]!=signature(context,shown[0]):
        _PREVIEWS.pop(key(context),None)
        return None
    return shown[0] if shown else None


def clear_preview(context):
    _PREVIEWS.pop(key(context), None)
    redraw()


def begin(context, area, overlay):
    _MODAL[area.as_pointer()] = (key(context), overlay)


def end(area_pointer):
    _MODAL.pop(area_pointer, None)
    redraw()


class Overlay:
    def __init__(self, items=()):
        self.items = items
        self.hover = None
        self.valid = True
        self.circle = None
        self.batches = {}

    def asset(self, shader, item, tint):
        cache_key = item.asset
        batch = self.batches.get(cache_key)
        if batch is None:
            batch = batch_for_shader(shader, 'TRIS', {"pos": item.asset.vertices},
                                     indices=item.asset.triangles)
            self.batches[cache_key] = batch
        with gpu.matrix.push_pop():
            gpu.matrix.multiply_matrix(item.matrix)
            shader.uniform_float("color", tint)
            batch.draw(shader)

    def draw(self):
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.blend_set('ALPHA')
        shader.bind()
        try:
            items = self.items.values() if hasattr(self.items, "values") else self.items
            for item in items:
                self.asset(shader, item, (0.18, 0.72, 0.82, 0.30))
            if self.hover:
                color = (0.22, 0.86, 0.86, 0.58) if self.valid else (0.93, 0.26, 0.20, 0.60)
                self.asset(shader, self.hover, color)
            if self.circle:
                point, normal, radius, erase = self.circle
                u, v = frame(normal)
                points = [point + normal * 0.002 + radius * (cos(i*pi/32) * u + sin(i*pi/32) * v)
                          for i in range(65)]
                shader.uniform_float("color", (1.0, 0.30, 0.24, 1.0) if erase else (0.23, 0.9, 0.95, 1.0))
                batch_for_shader(shader, 'LINE_STRIP', {"pos": points}).draw(shader)
        finally:
            gpu.state.blend_set('NONE')
            gpu.state.depth_test_set('NONE')


def draw():
    context = bpy.context
    if not context.scene or not context.area:
        return
    modal = _MODAL.get(context.area.as_pointer())
    if modal and modal[0] == key(context):
        modal[1].draw()
    elif preview_kind(context):
        _PREVIEWS[key(context)][1].draw()


@persistent
def clear_all(*_args):
    _PREVIEWS.clear()
    _MODAL.clear()


@persistent
def changed(scene,graph):
    if scene.as_pointer() not in _PREVIEWS:
        return
    if any((item.is_updated_transform or item.is_updated_geometry)
           and isinstance(item.id,(bpy.types.Object,bpy.types.Mesh,bpy.types.Curve))
           and (not isinstance(item.id,bpy.types.Object) or item.id.original.name in scene.objects)
           for item in graph.updates):
        _PREVIEWS.pop(scene.as_pointer(),None)


def register():
    global _HANDLE
    bpy.app.handlers.depsgraph_update_post.append(changed)
    if not bpy.app.background:
        _HANDLE = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_VIEW')
    bpy.app.handlers.load_pre.append(clear_all)
    bpy.app.handlers.undo_pre.append(clear_all)
    bpy.app.handlers.redo_pre.append(clear_all)


def unregister():
    global _HANDLE
    bpy.app.handlers.depsgraph_update_post.remove(changed)
    for handler in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        handler.remove(clear_all)
    if _HANDLE is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_HANDLE, 'WINDOW')
        _HANDLE = None
    clear_all()
