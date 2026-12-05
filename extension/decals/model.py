# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)
from bpy.types import Image, Object, PropertyGroup, Scene, VectorFont
from mathutils import Matrix, Vector

from .. import rigs
from ..geometry import frame

TAG = "detailkit_decal_kind"
MESH_TAG = "detailkit_decal_data"
CATEGORIES = ("Posters", "Stickers", "Signs", "Graffiti", "Dirt and Stains",
              "Cracks and Damage", "Road and Floor Markings", "Footprints")


def distance(name, default, minimum=0.0, soft_max=2.0):
    return FloatProperty(name=name, default=default, min=minimum, soft_max=soft_max, subtype='DISTANCE')


class DKD_Texture(PropertyGroup):
    image: PointerProperty(name="Base Color", type=Image)
    mask: PointerProperty(name="Opacity Mask", type=Image, description="The mask's luminance multiplies image alpha")
    normal: PointerProperty(name="Normal", type=Image, description="Tangent-space OpenGL (+Y) normal map")
    roughness_map: PointerProperty(name="Roughness Map", type=Image)
    metallic_map: PointerProperty(name="Metallic Map", type=Image)
    emission_map: PointerProperty(name="Emission Map", type=Image)
    tint: FloatVectorProperty(name="Tint", default=(1, 1, 1), size=3, min=0, max=1, subtype='COLOR')
    opacity: FloatProperty(name="Opacity", default=1, min=0, max=1, subtype='FACTOR')
    roughness: FloatProperty(name="Roughness", default=.65, min=0, max=1,
                             description="Scalar roughness, or multiplier when a roughness map is supplied")
    metallic: FloatProperty(name="Metallic", default=0, min=0, max=1)
    normal_strength: FloatProperty(name="Normal Strength", default=1, min=0, max=5)
    emission: FloatProperty(name="Emission Strength", default=0, min=0, soft_max=10)


class DKD_Asset(PropertyGroup):
    library_id: StringProperty(options={'HIDDEN'})
    name: StringProperty(name="Name")
    category: StringProperty(name="Category", default="Stickers")
    tags: StringProperty(name="Tags", description="Searchable keywords or asset notes")
    credit: StringProperty(name="Credits and License")
    favorite: BoolProperty(name="Favorite")
    variation: BoolProperty(name="Use in Brush Variations", description="Include this asset in brush selection")
    texture: PointerProperty(type=DKD_Texture)


class DKD_Project(PropertyGroup):
    width: distance("Width", 1.0, .001, 8)
    height: distance("Height", .65, .001, 8)
    aspect: BoolProperty(name="Keep Image Aspect", default=True)
    angle: FloatProperty(name="Rotation", default=0, subtype='ANGLE')
    offset: distance("Surface Offset", .003, .0001, .06)
    conform: BoolProperty(name="Conform to Curvature", default=True)
    subdivisions: IntProperty(name="Subdivisions per Side", default=12, min=2, max=64)
    distance: distance("Projection Distance", .35, .002, 3)
    depth_step: distance("Layer Depth Step", .0015, .00005, .02)
    layer: IntProperty(name="Layer", default=0, min=0, max=255)


class DKD_Sign(PropertyGroup):
    text: StringProperty(name="Text", default="SERVICE", description="Enter text or use \\n for a new line")
    font: PointerProperty(name="Font", type=VectorFont)
    size: distance("Text Size", .21, .001, 2)
    color: FloatVectorProperty(name="Text Color", size=3, default=(.88,.89,.79), min=0, max=1, subtype='COLOR')
    background: FloatVectorProperty(name="Background Color", size=3, default=(.034,.091,.10),
                                    min=0, max=1, subtype='COLOR')
    transparent: BoolProperty(name="Transparent Background", default=False)
    align: EnumProperty(name="Alignment", items=[(v, v.title(), "") for v in ('LEFT','CENTER','RIGHT')],
                        default='CENTER')
    padding: distance("Padding", .074, 0, .5)
    border: BoolProperty(name="Border", default=True)
    border_width: distance("Border Width", .012, .0001, .1)


class DKD_Options(PropertyGroup):
    image: PointerProperty(name="Image Override", type=Image, description="Use a Blender image instead of the selected library asset")
    project: PointerProperty(type=DKD_Project)
    sign: PointerProperty(type=DKD_Sign)
    lock_target: PointerProperty(name="Locked Target", type=Object, poll=lambda self, obj: obj.type == 'MESH' and not obj.get(TAG))
    target: PointerProperty(type=Object)
    anchor: FloatVectorProperty(size=3, subtype='TRANSLATION')
    normal: FloatVectorProperty(size=3, default=(0,0,1))
    tangent: FloatVectorProperty(size=3, default=(1,0,0))
    texture: PointerProperty(type=DKD_Texture)
    lettering: PointerProperty(type=Object)
    radius: distance("Brush Radius", .70, .01, 10)
    density: FloatProperty(name="Density", default=.55, min=.01, max=1, subtype='FACTOR')
    spacing: distance("Minimum Spacing", .20, 0, 3)
    random_rotation: FloatProperty(name="Rotation Variation", default=3.14159265, min=0, max=6.2831853, subtype='ANGLE')
    random_scale: FloatProperty(name="Scale Variation", default=.24, min=0, max=.95, subtype='FACTOR')
    seed: IntProperty(name="Seed", default=0, min=0)
    allow_overlap: BoolProperty(name="Allow Overlap", default=False)
    continuous: BoolProperty(name="Keep Placing",description="Click multiple surfaces and press Enter to apply the batch")
    brush_mode: EnumProperty(name="Mode", items=[('PAINT','Paint',""),('ERASE','Erase',"Erase managed image decals")])
    batch_scale: FloatProperty(name="Scale Multiplier", default=1, min=.01, max=100)
    batch_opacity: FloatProperty(name="Batch Opacity", default=1, min=0, max=1, subtype='FACTOR')
    query: StringProperty(name="Search")
    category_filter: StringProperty(name="Category Filter")
    favorites: BoolProperty(name="Favorites Only")
    pack_import: BoolProperty(name="Pack on Import", default=True)


class DKD_Ref(PropertyGroup):
    object: PointerProperty(type=Object)


CLASSES = (DKD_Texture, DKD_Asset, DKD_Project, DKD_Sign, DKD_Options, DKD_Ref)


def clone(src, dst):
    for prop in src.bl_rna.properties:
        if not prop.is_readonly and prop.type != 'COLLECTION':
            setattr(dst, prop.identifier, getattr(src, prop.identifier))


def active_asset(scene):
    idx = scene.detailkit_decal_active
    return scene.detailkit_decal_assets[idx] if 0 <= idx < len(scene.detailkit_decal_assets) else None


def managed(scene):
    return [entry.object for entry in scene.detailkit_decal_objects
            if entry.object and entry.object.name in scene.objects and entry.object.get(TAG)]


def selected(context):
    selected_set = set(context.selected_objects)
    return [obj for obj in managed(context.scene)
            if obj in selected_set or obj.detailkit_decal.lettering in selected_set]


def active(context):
    obj = context.active_object
    if not obj:
        return None
    for decal in managed(context.scene):
        if decal == obj or decal.detailkit_decal.lettering == obj:
            return decal
    return None


def attach(settings, target, point, normal, horizontal):
    checked = target.matrix_world
    linear = checked.to_3x3()
    settings.target = target
    settings.anchor = checked.inverted_safe() @ point
    settings.normal = (linear.transposed() @ normal).normalized()
    settings.tangent = (linear.inverted_safe() @ horizontal).normalized()


def world_frame(settings, matrix=None):
    target = settings.target
    if not target or target.type != 'MESH':
        raise ValueError("The decal has no mesh target. Choose Reposition to attach it again.")
    matrix = matrix if matrix is not None else target.matrix_world
    linear = matrix.to_3x3()
    normal = (linear.inverted_safe().transposed() @ Vector(settings.normal)).normalized()
    tangent, _ = frame(normal, linear @ Vector(settings.tangent))
    return matrix @ Vector(settings.anchor), normal, tangent


def prepare_object(context, target, kind, name):
    mesh = bpy.data.meshes.new(name)
    mesh[MESH_TAG] = True
    obj = bpy.data.objects.new(name, mesh)
    collection = rigs.collection_for(context.scene)
    collection.objects.link(obj)
    obj[TAG] = kind
    obj.parent = target
    return obj


def register_object(scene, obj):
    existing = scene.detailkit_decal_objects
    for i in range(len(existing) - 1, -1, -1):
        if not existing[i].object:
            existing.remove(i)
    existing.add().object = obj


def own_mesh(obj, mesh=None):
    previous = obj.data
    if mesh:
        obj.data = mesh
    if previous != obj.data and previous.users == 0 and previous.get(MESH_TAG):
        bpy.data.meshes.remove(previous)


def set_plane(obj, target, world_matrix):
    obj.parent = target
    obj.matrix_parent_inverse = target.matrix_world.inverted_safe() @ world_matrix
    obj.matrix_basis = Matrix.Identity(4)


def _remove(obj):
    for child in list(obj.children):
        position = child.matrix_world.copy()
        child.parent = None
        child.matrix_world = position
    data = obj.data
    obj_type = obj.type
    bpy.data.objects.remove(obj, do_unlink=True)
    if data and data.users == 0 and data.get(MESH_TAG):
        (bpy.data.meshes if obj_type == 'MESH' else bpy.data.curves).remove(data)


def discard(scene, objects):
    owned = set(objects)
    refs = scene.detailkit_decal_objects
    victims = [entry.object for entry in refs if entry.object in owned]
    for i in range(len(refs) - 1, -1, -1):
        if refs[i].object in owned:
            refs.remove(i)
    for obj in victims:
        text = obj.detailkit_decal.lettering
        if text and text.parent == obj and text.data.get(MESH_TAG):
            obj.detailkit_decal.lettering = None
            _remove(text)
        _remove(obj)


def overlaps(scene, target, point, normal, radius, *, exclude=()):
    excluded = set(exclude)
    for obj in managed(scene):
        settings = obj.detailkit_decal
        if obj in excluded or settings.target != target:
            continue
        origin, existing_normal, _ = world_frame(settings)
        size = max(settings.project.width, settings.project.height) * .60 if obj[TAG] == 'IMAGE' else settings.sign.size * 2
        if existing_normal.dot(normal) > .45 and (origin-point).length < size+radius:
            yield obj


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    Scene.detailkit_decal = PointerProperty(type=DKD_Options)
    Scene.detailkit_decal_assets = CollectionProperty(type=DKD_Asset)
    Scene.detailkit_decal_active = IntProperty(default=0, min=0)
    Scene.detailkit_decal_objects = CollectionProperty(type=DKD_Ref)
    Object.detailkit_decal = PointerProperty(type=DKD_Options)


def unregister():
    del Object.detailkit_decal
    del Scene.detailkit_decal_objects
    del Scene.detailkit_decal_active
    del Scene.detailkit_decal_assets
    del Scene.detailkit_decal
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
