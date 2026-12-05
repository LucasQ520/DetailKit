# SPDX-License-Identifier: GPL-3.0-or-later
"""Zone outlines and world-space previews for the Environment viewport."""
from bpy.app.handlers import persistent
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from . import model, zones

EDGES=((0,1),(0,2),(0,4),(1,3),(1,5),(2,3),(2,6),(3,7),(4,5),(4,6),(5,7),(6,7))
COLORS={
    "ARCH":(.24,.62,1,.88),"UTILITY":(.13,.95,.90,.92),"LINES":(1,.66,.16,.9),
    "CLUTTER":(.47,.94,.31,.9),"DECALS":(.91,.45,.98,.91),"GROUND":(.77,.88,.42,.91),
}
_zone_colors={"WALL":(.39,.71,.99,.56),"GROUND":(.37,.75,.46,.7),"TABLE":(.38,.87,.78,.65),
              "SHELF":(.46,.91,.77,.65),"CEILING":(.65,.54,1,.62),"EDGE":(.86,.77,.42,.76),
              "CORNER":(.95,.65,.28,.84),"UTILITY":(1,.70,.30,.80),"EXCLUDE":(1,.28,.28,.88)}
_previews={}
_zone_lines={}
_handler=None


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':
                area.tag_redraw()


def box_lines(corners):
    return [corners[i] for a,b in EDGES for i in (a,b)]


def polyline(points):
    return [co for pair in zip(points,points[1:]) for co in pair]


def settings_signature(state):
    return (state.preset,state.seed,state.density,state.spacing,state.cleanliness,state.organization,
            state.clustering,state.variation,state.layer_index,
            tuple((item.key,item.enabled,item.locked,item.density) for item in state.layers),zone_signature(state))


def live_preview(context):
    cached=_previews.get(context.scene.as_pointer())
    if not cached:
        return {}
    signature,colors=cached
    if signature!=settings_signature(model.settings(context.scene)):
        _previews.pop(context.scene.as_pointer(),None)
        return {}
    return colors


def set_preview(context,result):
    colors={}
    budget=60_000
    for key,jobs in result.jobs.items():
        edges,outline,triangles=[],[],[]
        for job in jobs[:400]:
            for component in job.children or [job]:
                path=component.draw_points()
                if path:
                    edges.extend(polyline(path))
                    outline.extend(polyline(path))
                for occupied in component.occupied[:50]:
                    bounds=box_lines(occupied.corners)
                    edges.extend(bounds)
                    geometry=occupied.asset.triangles
                    shape=component.kind not in {"ROUTE","DECAL","SIGN"} and 0<len(geometry)<=min(4000,budget)
                    if not shape:
                        if not path:
                            outline.extend(bounds)
                        continue
                    world=[tuple(occupied.matrix@vertex) for vertex in occupied.asset.vertices]
                    triangles.extend(world[index] for face in geometry for index in face)
                    budget-=len(geometry)
        colors[key]={"bounds":edges,"lines":outline,"triangles":triangles,"batches":{}}
    _previews[context.scene.as_pointer()]=(settings_signature(model.settings(context.scene)),colors)
    redraw()


def clear(context):
    _previews.pop(context.scene.as_pointer(),None)
    _zone_lines.pop(context.scene.as_pointer(),None)
    redraw()


def zone_signature(state):
    return tuple((row.uid,row.kind,row.binding,row.suggested,row.enabled,tuple(row.center),tuple(row.size),
                  tuple(row.rotation),tuple(row.facing),tuple(row.first),tuple(row.second),
                  tuple((item.index,item.vertices) for item in row.faces),
                  row.target.as_pointer() if row.target else 0,row.support.as_pointer() if row.support else 0,
                  row.marker.as_pointer() if row.marker else 0) for row in state.zones)


def get_zones(context,state):
    key=context.scene.as_pointer()
    sig=(state.zone_index,zone_signature(state))
    cached=_zone_lines.get(key)
    if cached and cached[0]==sig:
        return cached[1]
    depsgraph=context.evaluated_depsgraph_get()
    groups={}
    for i,row in enumerate(state.zones):
        if not row.enabled and not row.suggested:
            continue
        try:
            resolution=zones.resolve(row,depsgraph)
        except (ValueError,RuntimeError,ReferenceError):
            if row.binding!="MARKER" or row.marker is None:
                continue
            volume=zones.Volume.make(row.marker.matrix_world,row.size)
            coord=box_lines(volume.corners)
        else:
            coord=[]
            if resolution.volume:
                coord.extend(box_lines(resolution.volume.corners))
            else:
                for patch in resolution.patches[:20]:
                    for a,b in patch.boundary[:250]:
                        coord.extend((patch.world(a)+patch.normal*.004,patch.world(b)+patch.normal*.004))
            for route in resolution.routes[:12]:
                coord.extend(polyline(route.points[:800]))
            if resolution.anchor is not None and row.kind=="CORNER":
                for axis in (Vector((.10,0,0)),Vector((0,.10,0)),Vector((0,0,.10))):
                    coord.extend((resolution.anchor-axis,resolution.anchor+axis))
        color=_zone_colors[row.kind]
        if row.suggested:
            color=(.54,.56,.61,.62)
        if i==state.zone_index:
            color=(*color[:3],min(1,color[3]+.28))
        groups.setdefault(color,[]).extend(coord)
    _zone_lines[key]=(sig,groups)
    return groups


def draw():
    context=bpy.context
    if not context.scene or context.mode!='OBJECT' or not context.space_data.overlay.show_overlays:
        return
    state=model.settings(context.scene)
    outlines=get_zones(context,state) if state.overlays and state.zones else {}
    results=live_preview(context)
    if not outlines and not results:
        return
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    try:
        gpu.state.depth_test_set('NONE')
        gpu.state.line_width_set(1.0)
        for color,positions in outlines.items():
            if positions:
                shader.bind()
                shader.uniform_float("color",color)
                batch_for_shader(shader,'LINES',{"pos":positions}).draw(shader)
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.line_width_set(2.0)
        for key,data in results.items():
            layer=model.layer(state,key)
            if layer and layer.collection and layer.collection.hide_viewport:
                continue
            styles=(("bounds","LINES",COLORS[key]),) if state.preview_style=="BOUNDS" else (
                ("triangles","TRIS",(*COLORS[key][:3],.55)),("lines","LINES",COLORS[key]))
            for name,mode,color in styles:
                points=data[name]
                if not points:
                    continue
                batch=data["batches"].get(name)
                if not batch:
                    batch=batch_for_shader(shader,mode,{"pos":points})
                    data["batches"][name]=batch
                shader.bind()
                shader.uniform_float("color",color)
                batch.draw(shader)
    finally:
        gpu.state.line_width_set(1.0)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('NONE')


@persistent
def reset(*_):
    _previews.clear()
    _zone_lines.clear()


@persistent
def update(_scene,graph):
    updates=[item for item in graph.updates
             if isinstance(item.id,(bpy.types.Object,bpy.types.Mesh,bpy.types.Curve))]
    if updates:
        _zone_lines.clear()
    if any((item.is_updated_transform or item.is_updated_geometry)
           and (not isinstance(item.id,bpy.types.Object) or item.id.original.name in _scene.objects)
           for item in updates):
        _previews.pop(_scene.as_pointer(),None)


def register():
    global _handler
    _handler=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_VIEW')
    for handlers in (bpy.app.handlers.load_post,bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
        handlers.append(reset)
    bpy.app.handlers.depsgraph_update_post.append(update)


def unregister():
    global _handler
    bpy.types.SpaceView3D.draw_handler_remove(_handler,'WINDOW')
    _handler=None
    for handlers in (bpy.app.handlers.load_post,bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
        handlers.remove(reset)
    bpy.app.handlers.depsgraph_update_post.remove(update)
    reset()

