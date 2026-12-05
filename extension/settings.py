# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Material, Object, PropertyGroup, Scene


class DetailKitPipeSettings(PropertyGroup):
    diameter: FloatProperty(
        name="Diameter", description="Outside diameter of the pipe", default=0.12,
        min=0.002, soft_max=1.0, subtype='DISTANCE',
    )
    corner_radius: FloatProperty(
        name="Corner Radius", description="Centerline bend radius for polyline corners",
        default=0.24, min=0.0, soft_max=2.0, subtype='DISTANCE',
    )
    brackets: BoolProperty(name="Mounting Brackets", default=False)
    bracket_spacing: FloatProperty(
        name="Bracket Spacing", description="Approximate interval along the route",
        default=1.1, min=0.025, soft_max=5.0, subtype='DISTANCE',
    )
    mount_distance: FloatProperty(
        name="Wall Distance", description="Distance from the pipe centerline to the mounting plane",
        default=0.18, min=0.001, soft_max=1.0, subtype='DISTANCE',
    )
    wall_direction: EnumProperty(
        name="Toward Wall", description="Direction from the pipe toward the mounting plane, in path axes",
        items=[(code, label, "") for code, label in (
            ('PX', '+X'), ('NX', '−X'), ('PY', '+Y'), ('NY', '−Y'),
            ('PZ', '+Z'), ('NZ', '−Z'),
        )], default='PY',
    )
    elbows: BoolProperty(
        name="Elbow Fittings", description="Add socket collars and a sleeve to rounded polyline corners",
        default=True,
    )
    connectors: BoolProperty(name="End Flanges", default=True)
    material: PointerProperty(name="Pipe Material", type=Material)
    hardware_material: PointerProperty(name="Fitting Material", type=Material)


class DetailKitCableSettings(PropertyGroup):
    diameter: FloatProperty(
        name="Thickness", description="Outside diameter of one cable", default=0.035,
        min=0.001, soft_max=0.2, subtype='DISTANCE',
    )
    sag: FloatProperty(
        name="Sag", description="Vertical drop at midspan relative to the straight line between the anchors",
        default=0.45, min=0.0, soft_max=3.0, subtype='DISTANCE',
    )
    count: IntProperty(name="Count", description="Number of strands", default=1, min=1, max=32)
    spacing: FloatProperty(
        name="Strand Spacing", description="Center-to-center spacing, raised when needed to fit the strands",
        default=0.075, min=0.0, soft_max=0.4, subtype='DISTANCE',
    )
    layout: EnumProperty(
        name="Layout", items=[
            ('PARALLEL', "Parallel", "A flat row across the span"),
            ('BUNDLE', "Bundle", "A compact hexagonal pack"),
        ], default='PARALLEL',
    )
    hardware: BoolProperty(name="Attachment Hardware", default=True)
    variation: FloatProperty(
        name="Variation", description="Seeded differences in sag and cable drift, with fixed endpoints",
        default=0.0, min=0.0, max=1.0, subtype='FACTOR',
    )
    seed: IntProperty(name="Seed", default=0, min=0)
    material: PointerProperty(name="Cable Material", type=Material)
    hardware_material: PointerProperty(name="Hardware Material", type=Material)


class DetailKitOutputRef(PropertyGroup):
    object: PointerProperty(type=Object)


def register():
    bpy.utils.register_class(DetailKitOutputRef)
    Object.detailkit_outputs = CollectionProperty(type=DetailKitOutputRef)
    bpy.utils.register_class(DetailKitPipeSettings)
    bpy.utils.register_class(DetailKitCableSettings)
    for owner in (Object, Scene):
        owner.detailkit_pipe = PointerProperty(type=DetailKitPipeSettings)
        owner.detailkit_cable = PointerProperty(type=DetailKitCableSettings)
    Scene.detailkit_pipe_offset = FloatProperty(
        name="Surface Offset", description="Distance along the hit surface normal when placing a pipe point",
        default=0.18, min=0.0, subtype='DISTANCE',
    )
    Scene.detailkit_cable_offset = FloatProperty(
        name="Surface Offset", description="Distance along the hit surface normal when placing a cable anchor",
        default=0.04, min=0.0, subtype='DISTANCE',
    )


def unregister():
    del Object.detailkit_outputs
    bpy.utils.unregister_class(DetailKitOutputRef)
    del Scene.detailkit_cable_offset
    del Scene.detailkit_pipe_offset
    for owner in (Scene, Object):
        del owner.detailkit_cable
        del owner.detailkit_pipe
    bpy.utils.unregister_class(DetailKitCableSettings)
    bpy.utils.unregister_class(DetailKitPipeSettings)
