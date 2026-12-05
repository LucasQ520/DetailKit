# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from mathutils import Vector

from . import ports
from .geometry import EPSILON, curve_data

RIG = "detailkit_tool"
OUTPUT = "detailkit_generated"
COLLECTION = "detailkit_collection"
TOOLS = {'PIPE': "Pipe", 'CABLE': "Cable"}
SETTING_FIELDS = {
    'PIPE': ("diameter", "corner_radius", "brackets", "bracket_spacing", "mount_distance",
             "wall_direction", "elbows", "connectors", "material", "hardware_material"),
    'CABLE': ("diameter", "sag", "count", "spacing", "layout", "hardware",
              "variation", "seed", "material", "hardware_material"),
}


def active_rig(context):
    obj = context.active_object
    if obj and obj.get(OUTPUT) and obj.parent and obj in generated(obj.parent):
        obj = obj.parent
    if obj and obj.type == 'CURVE' and obj.get(RIG) in TOOLS:
        return obj
    return None


def options(owner, kind):
    return getattr(owner, "detailkit_" + kind.lower())


def material(name,color,metallic,roughness,*,finish=False):
    mat=next((item for item in bpy.data.materials if item.get("detailkit_material")==name
              and bool(item.get("detailkit_surface_finish"))==finish),None)
    if mat:
        return mat
    mat = bpy.data.materials.new("DetailKit • " + name)
    mat["detailkit_material"] = name
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    if finish:
        mat["detailkit_surface_finish"]=True
        nodes,links=mat.node_tree.nodes,mat.node_tree.links
        coords=nodes.new("ShaderNodeTexCoord")
        noise=nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value=240 if metallic>.45 else 105
        links.new(coords.outputs["Object"],noise.inputs["Vector"])
        rough=nodes.new("ShaderNodeMapRange")
        rough.inputs["To Min"].default_value=max(.14,roughness-.075)
        rough.inputs["To Max"].default_value=min(.94,roughness+.10)
        links.new(noise.outputs["Fac"],rough.inputs["Value"])
        links.new(rough.outputs["Result"],shader.inputs["Roughness"])
        bump=nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value=.18 if metallic>.45 else .24
        bump.inputs["Distance"].default_value=.00065 if metallic>.45 else .0012
        links.new(noise.outputs["Fac"],bump.inputs["Height"])
        links.new(bump.outputs["Normal"],shader.inputs["Normal"])
    return mat


def collection_for(scene):
    for collection in scene.collection.children:
        if collection.get(COLLECTION):
            return collection
    collection = bpy.data.collections.new("DetailKit")
    collection[COLLECTION] = True
    scene.collection.children.link(collection)
    return collection


def editable_name(name):
    suffix=" · Editable"
    if bpy.app.version < (5,0,0):
        name=name.encode("utf-8")[:59-len(suffix.encode("utf-8"))].decode("utf-8","ignore")
    return name+suffix


def remove_data(data):
    if data.users == 0:
        if isinstance(data, bpy.types.Curve):
            bpy.data.curves.remove(data)
        else:
            bpy.data.meshes.remove(data)


def remove_object(obj):
    for child in list(obj.children):
        matrix = child.matrix_world.copy()
        child.parent = None
        child.matrix_world = matrix
    data = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    remove_data(data)


def generated(rig):
    return [entry.object for entry in rig.detailkit_outputs
            if entry.object and entry.object.parent == rig and entry.object.get(OUTPUT)]


def replace_outputs(rig, outputs):
    """Link the new set before disposing of the old generation."""
    previous = generated(rig)
    collection = rig.users_collection[0]
    created = []
    try:
        for label, data in outputs:
            child = bpy.data.objects.new(f"{rig.name} · {label}", data)
            created.append(child)
            child[OUTPUT] = label
            collection.objects.link(child)
            child.parent = rig
            child.hide_select = True
    except Exception:
        for child in created:
            bpy.data.objects.remove(child, do_unlink=True)
        raise
    rig.detailkit_outputs.clear()
    for child in created:
        rig.detailkit_outputs.add().object = child
    for child in previous:
        remove_object(child)
    for child in created:
        child.name = f"{rig.name} · {child[OUTPUT]}"


def delete_rig(rig):
    owned = generated(rig)
    rig.detailkit_outputs.clear()
    for child in owned:
        remove_object(child)
    remove_object(rig)


def select(context, rig):
    for obj in context.selected_objects:
        obj.select_set(False)
    rig.select_set(True)
    context.view_layer.objects.active = rig


def copy_curve(source):
    """Copy world-space controls without copying bevels, modifiers, or animation."""
    if not source.data.splines:
        raise ValueError("The selected curve has no splines.")
    for spline in source.data.splines:
        if spline.use_cyclic_u or spline.type not in {'POLY', 'BEZIER'}:
            raise ValueError("Use open Poly or Bézier splines as the pipe source.")
    matrix = source.matrix_world
    origin = matrix.translation.copy()
    data = curve_data("DetailKit Pipe Path", [])
    for spline in source.data.splines:
        target = data.splines.new(spline.type)
        target.resolution_u = max(12, spline.resolution_u)
        if spline.type == 'POLY':
            target.points.add(len(spline.points) - 1)
            for point, original in zip(target.points, spline.points):
                point.co = (*((matrix @ original.co.xyz) - origin), 1.0)
        else:
            target.bezier_points.add(len(spline.bezier_points) - 1)
            for point, original in zip(target.bezier_points, spline.bezier_points):
                # Free handles preserve both the visible source shape and editable tangents.
                point.handle_left_type = point.handle_right_type = 'FREE'
                point.co = matrix @ original.co - origin
                point.handle_left = matrix @ original.handle_left - origin
                point.handle_right = matrix @ original.handle_right - origin
    return origin, data


def create(context, kind, *, points=None, source=None, configure=None, label=None, build):
    if source is not None:
        origin, data = copy_curve(source)
    else:
        points = [Vector(point) for point in points]
        if len(points) < 2 or all((point - points[0]).length <= EPSILON for point in points[1:]):
            raise ValueError("Place at least two different points.")
        origin = points[0].copy()
        data = curve_data("DetailKit " + TOOLS[kind] + " Path", [[point - origin for point in points]])
    rig = bpy.data.objects.new(label or f"DetailKit {TOOLS[kind]} Path", data)
    rig[RIG] = kind
    rig.location = origin
    rig.hide_render = True
    rig.display_type = 'WIRE'
    rig.show_in_front = True
    collection = collection_for(context.scene)
    try:
        collection.objects.link(rig)
        settings = options(rig, kind)
        defaults = options(context.scene, kind)
        for field in SETTING_FIELDS[kind]:
            setattr(settings, field, getattr(defaults, field))
        if configure:
            for field, value in configure.items():
                setattr(settings, field, value)
        regenerate(rig, build)
    except Exception:
        delete_rig(rig)
        if not collection.objects and not collection.children:
            bpy.data.collections.remove(collection)
        raise
    select(context, rig)
    return rig


def regenerate(rig, build):
    # All shape validation runs before replacing the active generation.
    outputs = build(rig.data, options(rig, rig[RIG]))
    try:
        replace_outputs(rig, outputs)
        ports.publish_legacy(rig,rig[RIG],options(rig,rig[RIG]).diameter)
    except Exception:
        for _, data in outputs:
            remove_data(data)
        raise
