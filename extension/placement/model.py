# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import (BoolProperty, BoolVectorProperty, CollectionProperty, EnumProperty,
                       FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty)
from bpy.types import Collection, Object, PropertyGroup, Scene
from mathutils import Matrix

from .. import rigs

KINDS = {
    'SURFACE': "Surface Placement",
    'PATH': "Path Placement",
    'FILL': "Smart Fill",
    'STACK': "Smart Stack",
    'BRUSH': "Clutter Brush",
}
KIND = "detailkit_placement"
OUTPUT = "detailkit_placed"


def distance(name, default, **kwargs):
    kwargs.setdefault("min", 0.0)
    return FloatProperty(name=name, default=default, subtype='DISTANCE', **kwargs)


class DKP_AssetRules(PropertyGroup):
    upright: BoolProperty(name="Keep Upright", default=True,
                          description="Keep local Z upright or aligned to the surface, without X/Y tilt")
    axes: BoolVectorProperty(name="Allowed Rotation Axes", size=3, default=(False, False, True),
                             subtype='XYZ')
    align: BoolProperty(name="Allow Surface Alignment", default=True)
    stackable: BoolProperty(name="Stackable", default=True,
                            description="Allow this asset in procedural stacks")
    weight: FloatProperty(name="Weight", default=1, min=0, soft_max=10,
                          description="Relative chance of using this source. Zero skips it")
    scale_min: FloatProperty(name="Min Scale", default=1, min=0.01, max=20)
    scale_max: FloatProperty(name="Max Scale", default=1, min=0.01, max=20)
    spacing: distance("Minimum Spacing", 0, soft_max=2)
    surface: EnumProperty(name="Preferred Surface", items=[
        ('ANY',"Any Surface",""),('GROUND',"Upward Surfaces",""),('WALL',"Vertical Surfaces",""),
        ('CEILING',"Downward Surfaces","")])
    contact_offset: distance("Contact Offset",0,min=-1,soft_min=-.10,soft_max=.10)
    nest: distance("Nested Stack Pitch",0,soft_max=.50)
    max_height: distance("Asset Stack Limit",0,soft_max=2)
    cluster: BoolProperty(name="Prefer Brush Clusters")
    library_modes: StringProperty(options={'HIDDEN'})
    library_scale_limit: BoolProperty(options={'HIDDEN'})


class DKP_ObjectRef(PropertyGroup):
    object: PointerProperty(type=Object)
    weight: FloatProperty(default=1,min=0,max=1000)


class DKP_FaceRef(PropertyGroup):
    index: IntProperty(min=0)


class DKP_Stamp(PropertyGroup):
    point: FloatVectorProperty(size=3, subtype='TRANSLATION')
    normal: FloatVectorProperty(size=3, default=(0, 0, 1), subtype='XYZ')
    rotate: FloatVectorProperty(size=3, subtype='EULER')
    scale: FloatProperty(default=1.0, min=0.001)
    erase: BoolProperty(default=False)
    radius: FloatProperty(default=0.0, min=0.0)
    seed: IntProperty(default=0, min=0)
    source: PointerProperty(type=Object)
    target: PointerProperty(type=Object)
    local_point: FloatVectorProperty(size=3, subtype='TRANSLATION')
    local_normal: FloatVectorProperty(size=3, default=(0,0,1), subtype='XYZ')


class DKP_Settings(PropertyGroup):
    source_mode: EnumProperty(name="Source", items=[
        ('OBJECTS', "Selected Objects", "Use captured mesh objects as variations"),
        ('COLLECTION', "Collection", "Use meshes in this collection and its children"),
        ('LIBRARY', "Library", "Use props loaded through the DetailKit Library"),

    ])
    sources: CollectionProperty(type=DKP_ObjectRef)
    use_library_rules: BoolProperty(name="Use Library Placement Rules",default=True,
                                    description="Apply saved rules for library assets. Turn off to use this tool's settings.")
    source_collection: PointerProperty(name="Asset Collection", type=Collection)
    rule_object: PointerProperty(name="Asset Rules", type=Object)
    target: PointerProperty(name="Target Mesh", type=Object)
    faces: CollectionProperty(type=DKP_FaceRef)
    paths: CollectionProperty(type=DKP_ObjectRef)
    stamps: CollectionProperty(type=DKP_Stamp)
    copy_mode: EnumProperty(name="Output", items=[
        ('LINKED', "Linked Instances", "Placed objects share their source mesh and materials"),
        ('COPY', "Independent Copies", "Placed objects get individual editable mesh datablocks"),
    ])
    align: BoolProperty(name="Align to Surface", default=True)
    follow_target: BoolProperty(name="Follow Target on Regenerate", default=False,
                                description="Save new viewport contacts relative to the hit mesh")
    collision: BoolProperty(name="Avoid Collisions", default=True)
    offset: distance("Surface Offset", 0.0, min=-10.0, soft_min=-0.25, soft_max=0.5)
    spacing: distance("Minimum Gap", 0.10, soft_max=2.0)
    count: IntProperty(name="Max Objects", default=60, min=1, max=2000)
    seed: IntProperty(name="Seed", default=0, min=0, max=2147483647)
    scale_variation: FloatProperty(name="Scale Variation", default=0.0, min=0.0, max=0.95,
                                   subtype='FACTOR')
    rotation: FloatProperty(name="Rotation Variation", default=0.0, min=0.0, max=6.2831853,
                            subtype='ANGLE')
    orientation: FloatVectorProperty(name="Orientation Offset", size=3, subtype='EULER')
    density: FloatProperty(name="Density", default=0.78, min=0.01, max=1.0, subtype='FACTOR')
    padding: distance("Edge Padding", 0.04, soft_max=1.0)
    layout: EnumProperty(name="Layout", items=[
        ('GRID', "Grid", "Regular rows"),
        ('RANDOM', "Random", "Distribute individual assets"),
        ('CLUSTER', "Cluster", "Concentrate objects around seeded centers"),
        ('EDGE', "Along Edge", "Follow the perimeter on its inside"),
        ('ALTERNATE', "Alternating", "Alternate the asset variations in rows"),
        ('STACK', "Stack", "Build short stacks across the surface"),
    ])
    layers: IntProperty(name="Layers per Stack", default=3, min=2, max=20)
    stack_count: IntProperty(name="Object Count", default=4, min=1, max=100)
    max_height: distance("Maximum Height", 2.4, min=0.001, soft_max=10)
    stagger: distance("Stagger", 0.025, soft_max=2)
    radius: distance("Brush Radius", 0.65, min=0.01, soft_max=10)
    brush_mode: EnumProperty(name="Brush Mode", items=[
        ('PAINT', "Paint", "Add assets to this brush group"),
        ('ERASE', "Erase", "Erase from this brush group only"),
    ])
    path_mode: EnumProperty(name="Distribution", items=[
        ('SPACING', "Fixed Spacing", "Space objects by distance along the path"),
        ('COUNT', "Fixed Count", "Distribute equally by arc length"),
    ])
    path_spacing: distance("Step Distance", 0.65, min=0.005, soft_max=10)
    start: distance("Start Offset", 0.0, soft_max=10)
    end: distance("End Offset", 0.0, soft_max=10)
    tangent: BoolProperty(name="Follow Tangent", default=True)
    projection: BoolProperty(name="Project Down to Surface", default=False)
    projection_range: distance("Projection Range", 10.0, min=0.01, soft_max=40)


LIST_FIELDS = {
    "sources": ("object","weight"),
    "faces": ("index",),
    "paths": ("object",),
    "stamps": ("point", "normal", "rotate", "scale", "erase", "radius", "seed", "source",
               "target", "local_point", "local_normal"),
}


def clone(source, dest):
    for prop in source.bl_rna.properties:
        name = prop.identifier
        if prop.is_readonly:
            continue
        if name not in LIST_FIELDS:
            setattr(dest, name, getattr(source, name))
    for name, fields in LIST_FIELDS.items():
        collection = getattr(dest, name)
        collection.clear()
        for old in getattr(source, name):
            item = collection.add()
            for field in fields:
                setattr(item, field, getattr(old, field))


def eligibility(obj):
    return obj and obj.type == 'MESH' and not obj.get(OUTPUT) and not obj.get(rigs.OUTPUT) and obj.get("detailkit_arch_part")!='CUTTER'


def sources(settings):
    if settings.source_mode == 'COLLECTION':
        collection = settings.source_collection
        objects = collection.all_objects if collection else ()
    else:
        objects = [ref.object for ref in settings.sources]
    return sorted({obj for obj in objects if eligibility(obj)}, key=lambda obj: obj.name_full)


def draft(scene, kind):
    return getattr(scene, "detailkit_" + kind.lower())


def registered_outputs(root):
    return [ref.object for ref in root.detailkit_placements
            if ref.object and ref.object.parent == root and ref.object.get(OUTPUT)]


def active_root(context, kind=None):
    obj = context.active_object
    if obj and obj.get(OUTPUT) and obj.parent and obj in registered_outputs(obj.parent):
        obj = obj.parent
    if obj and obj.get(KIND) in KINDS and (kind is None or obj[KIND] == kind):
        return obj
    return None


def pinned(context, kind):
    group = context.scene.detailkit_placement_edit
    return group if group and group.get(KIND) == kind and group.name in context.scene.objects else None


def edit_root(context, kind):
    return pinned(context, kind) or active_root(context, kind)


def current(context, kind):
    group = edit_root(context, kind)
    return group.detailkit_placement_settings if group else draft(context.scene, kind)


def create_group(context, kind, settings, label=None):
    group = bpy.data.objects.new(label or f"DetailKit {KINDS[kind]}", None)
    group[KIND] = kind
    group["detailkit_placement_layout_version"] = 2
    group.empty_display_type = 'PLAIN_AXES'
    group.empty_display_size = 0.13
    rigs.collection_for(context.scene).objects.link(group)
    clone(settings, group.detailkit_placement_settings)
    return group


def _remove_placement(obj):
    obj_type, data = obj.type, obj.data
    for child in list(obj.children):
        transform = child.matrix_world.copy()
        child.parent = None
        child.matrix_world = transform
    bpy.data.objects.remove(obj, do_unlink=True)
    if obj_type == 'MESH' and data and data.get("detailkit_mesh_copy") and data.users == 0:
        bpy.data.meshes.remove(data)


def replace(group, plan):
    settings = group.detailkit_placement_settings
    previous = registered_outputs(group)
    collection = group.users_collection[0]
    group_inverse = group.matrix_world.inverted_safe()
    created = []
    try:
        for placement in plan:
            source = placement.asset.source
            obj = source.copy()
            created.append(obj)
            obj.animation_data_clear()
            for constraint in list(obj.constraints):
                obj.constraints.remove(constraint)
            for key in list(obj.keys()):
                if key.startswith("detailkit_"):
                    del obj[key]
            obj.detailkit_library_group = None
            if settings.copy_mode == 'COPY':
                obj.data = source.data.copy()
                obj.data["detailkit_mesh_copy"] = True
            collection.objects.link(obj)
            obj.parent = group
            # Store the exact relative matrix, including nonuniform scale and source shear.
            obj.matrix_parent_inverse = group_inverse @ placement.matrix
            obj.delta_location = (0, 0, 0)
            obj.delta_rotation_euler = (0, 0, 0)
            obj.delta_rotation_quaternion = (1, 0, 0, 0)
            obj.delta_scale = (1, 1, 1)
            obj.matrix_basis = Matrix.Identity(4)
            obj.hide_render = False
            obj.hide_viewport = False
            obj.hide_select = False
            if obj.name in bpy.context.view_layer.objects:
                obj.hide_set(False)
            obj[OUTPUT] = True
    except Exception:
        for obj in created:
            _remove_placement(obj)
        raise
    group.detailkit_placements.clear()
    for obj in created:
        group.detailkit_placements.add().object = obj
    for obj in previous:
        _remove_placement(obj)
    for index, (obj, placement) in enumerate(zip(created, plan), start=1):
        obj.name = f"{group.name} · {index:03d} {placement.asset.source.name}"


def delete(group):
    outputs = registered_outputs(group)
    group.detailkit_placements.clear()
    for obj in outputs:
        _remove_placement(obj)
    _remove_placement(group)


def make_editable(group):
    for obj in registered_outputs(group):
        if not obj.data.get("detailkit_mesh_copy") or obj.data.users > 1:
            obj.data = obj.data.copy()
            obj.data["detailkit_mesh_copy"] = True
        # Bake the local transform into ordinary object channels when it has no shear.
        basis = obj.matrix_parent_inverse @ obj.matrix_basis
        location, rotation, scale = basis.decompose()
        channel_matrix = Matrix.LocRotScale(location, rotation, scale)
        if all(abs(basis[i][j] - channel_matrix[i][j]) < 1e-5 for i in range(4) for j in range(4)):
            obj.matrix_parent_inverse = Matrix.Identity(4)
            obj.matrix_basis = channel_matrix
    group.detailkit_placement_settings.copy_mode = 'COPY'


CLASSES = (DKP_AssetRules, DKP_ObjectRef, DKP_FaceRef, DKP_Stamp, DKP_Settings)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    Object.detailkit_asset_rules = PointerProperty(type=DKP_AssetRules)
    Object.detailkit_library_group = PointerProperty(type=Collection)
    Object.detailkit_placement_settings = PointerProperty(type=DKP_Settings)
    Object.detailkit_placements = CollectionProperty(type=DKP_ObjectRef)
    Scene.detailkit_placement_edit = PointerProperty(type=Object)
    for kind in KINDS:
        setattr(Scene, "detailkit_" + kind.lower(), PointerProperty(type=DKP_Settings))


def unregister():
    for kind in KINDS:
        delattr(Scene, "detailkit_" + kind.lower())
    del Scene.detailkit_placement_edit
    del Object.detailkit_placements
    del Object.detailkit_placement_settings
    del Object.detailkit_library_group
    del Object.detailkit_asset_rules
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
