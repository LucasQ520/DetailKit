# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene-owned zones and layer controls."""
from uuid import uuid4

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy.types import Collection, Object, PropertyGroup, Scene, Text

LAYERS = {
    "ARCH": "Architectural Details",
    "LINES": "Pipes and Cables",
    "UTILITY": "Utility Equipment",
    "CLUTTER": "Surface Clutter",
    "DECALS": "Decals and Signs",
    "GROUND": "Ground Details",
}
ZONE_TYPES = {
    "WALL": "Wall", "GROUND": "Ground", "CEILING": "Ceiling", "CORNER": "Corner",
    "EDGE": "Edge", "TABLE": "Tabletop", "SHELF": "Shelf", "UTILITY": "Utility",
    "EXCLUDE": "Exclusion",
}
BINDINGS = {
    "OBJECT": "Selected Mesh Object", "FACES": "Selected Mesh Faces", "CURVE": "Selected Curve",
    "BOUNDS": "Bounding Region", "MARKER": "Zone Marker", "EDGE": "Mesh Boundary Edge",
    "CORNER": "Mesh Boundary Corner",
}
OWNER = "detailkit_environment_owner"
ROLE = "detailkit_environment_rule"
ROLES = "detailkit_environment_group_rules"
DENSITY_LEVELS = {"LOW": .45, "MEDIUM": 1.0, "HIGH": 1.65}


def density_tier(value):
    if value < .725:
        return 1
    return 2 if value < 1.325 else 3

ORDINARY = "detailkit_environment_baked"


def items(values):
    return [(key, label, "") for key, label in values.items()]


class DKE_Face(PropertyGroup):
    index: IntProperty(min=0)
    vertices: StringProperty()


class DKE_Zone(PropertyGroup):
    uid: StringProperty()
    name: StringProperty(name="Zone Name")
    kind: EnumProperty(name="Zone Type", items=items(ZONE_TYPES))
    binding: EnumProperty(name="Created From", items=items(BINDINGS))
    target: PointerProperty(name="Target", type=Object)
    marker: PointerProperty(name="Marker", type=Object)
    support: PointerProperty(name="Supporting Mesh", type=Object)
    relative: BoolProperty(default=False)
    expected_support: BoolProperty(default=False)
    enabled: BoolProperty(name="Use Zone", default=True)
    suggested: BoolProperty(default=False)
    tag: StringProperty(name="Zone Label", description="Optional matching label for a preset rule")
    center: FloatVectorProperty(name="Center", size=3, subtype='TRANSLATION')
    size: FloatVectorProperty(name="Size", size=3, default=(2, 1, 1), min=.001, subtype='XYZ')
    rotation: FloatVectorProperty(name="Orientation", size=3, subtype='EULER')
    facing: FloatVectorProperty(size=3, default=(0, -1, 0))
    first: FloatVectorProperty(size=3, subtype='TRANSLATION')
    second: FloatVectorProperty(size=3, subtype='TRANSLATION')
    topology: IntProperty(default=0)
    faces: CollectionProperty(type=DKE_Face)


class DKE_Result(PropertyGroup):
    object: PointerProperty(type=Object)


class DKE_Layer(PropertyGroup):
    key: StringProperty()
    uid: StringProperty()
    enabled: BoolProperty(name="Include Layer", default=True)
    locked: BoolProperty(name="Lock Layer", default=False,
                         description="Protect this layer from Environment commands")
    density: FloatProperty(name="Layer Density", default=1, min=0, max=3)
    collection: PointerProperty(type=Collection)
    roots: CollectionProperty(type=DKE_Result)
    summary: StringProperty()


class DKE_Settings(PropertyGroup):
    preset: StringProperty(name="Preset", default="detailkit.environment.japanese-alley")
    zones: CollectionProperty(type=DKE_Zone)
    output: PointerProperty(type=Collection)
    zone_index: IntProperty()
    layers: CollectionProperty(type=DKE_Layer)
    layer_index: IntProperty()
    seed: IntProperty(name="Seed", default=11, min=0)
    density: FloatProperty(name="Detail Density", default=1, min=0, max=3)
    spacing: FloatProperty(name="Extra Spacing", default=.035, min=0, soft_max=.50, subtype='DISTANCE')
    cleanliness: FloatProperty(name="Cleanliness", default=.48, min=0, max=1, subtype='FACTOR')
    organization: FloatProperty(name="Organization", default=.7, min=0, max=1, subtype='FACTOR')
    clustering: FloatProperty(name="Clustering", default=.48, min=0, max=1, subtype='FACTOR')
    variation: FloatProperty(name="Asset Variation", default=.22, min=0, max=1, subtype='FACTOR')
    preview_style: EnumProperty(name="Preview Style",items=[
        ("SHAPES","Detail Shapes","Show lightweight preview meshes"),
        ("BOUNDS","Fast Bounds","Show only bounds and routes")],default="SHAPES")
    overlays: BoolProperty(name="Show Zone Overlays", default=True)
    report: StringProperty()
    warnings: StringProperty()
    draft: PointerProperty(type=Text)


def settings(scene):
    return scene.detailkit_environment


def initialize(state):
    if not state.layers:
        for key in LAYERS:
            item=state.layers.add()
            item.key, item.uid, item.name = key, uuid4().hex, LAYERS[key]
    return state


def zone(state):
    return state.zones[state.zone_index] if 0<=state.zone_index<len(state.zones) else None


def layer(state, key=None):
    if key:
        return next((item for item in state.layers if item.key==key),None)
    return state.layers[state.layer_index] if 0<=state.layer_index<len(state.layers) else None


def add_zone(state,kind,binding,name):
    item=state.zones.add()
    item.uid,item.kind,item.binding,item.name=uuid4().hex,kind,binding,name
    state.zone_index=len(state.zones)-1
    return item


CLASSES=(DKE_Face,DKE_Zone,DKE_Result,DKE_Layer,DKE_Settings)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    Scene.detailkit_environment=PointerProperty(type=DKE_Settings)


def unregister():
    del Scene.detailkit_environment
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

