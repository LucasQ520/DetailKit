# SPDX-License-Identifier: GPL-3.0-or-later
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import floor
from types import SimpleNamespace

from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

from ..geometry import EPSILON, UP, frame

CONTACT_EPS = 0.00008
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
AXES = (X, Y, UP)


def bounds(vertices):
    return (
        tuple(min(v[i] for v in vertices) for i in range(3)),
        tuple(max(v[i] for v in vertices) for i in range(3)),
    )


def corners(box):
    low, high = box
    return [Vector(components) for components in product(*zip(low, high))]


def overlaps(a, b, margin=0.0):
    return all(a[0][i] + CONTACT_EPS < b[1][i] + margin
               and b[0][i] + CONTACT_EPS < a[1][i] + margin for i in range(3))


def ray_bounds(box, origin, direction, limit):
    begin, end = 0.0, limit
    for axis, speed in enumerate(direction):
        low, high = box[0][axis] - CONTACT_EPS, box[1][axis] + CONTACT_EPS
        if abs(speed) < EPSILON:
            if origin[axis] < low or origin[axis] > high:
                return False
        else:
            start, stop = sorted(((low - origin[axis]) / speed, (high - origin[axis]) / speed))
            begin, end = max(begin, start), min(end, stop)
            if begin > end:
                return False
    return True


def outward_faces(vertices,triangles):
    """Normalize consistently inward, watertight meshes in evaluated geometry only."""
    if not triangles:
        return triangles
    origin=vertices[triangles[0][0]]
    relative=[point-origin for point in vertices]
    volume=sum(relative[a].dot(relative[b].cross(relative[c])) for a,b,c in triangles)
    if volume>=-1e-10:
        return triangles
    counts=defaultdict(int)
    winding=defaultdict(int)
    for a,b,c in triangles:
        for start,end in ((a,b),(b,c),(c,a)):
            edge=(min(start,end),max(start,end))
            counts[edge]+=1
            winding[edge]+=1 if start<end else -1
    if any(count!=2 or winding[edge] for edge,count in counts.items()):
        return triangles
    return [(a,c,b) for a,b,c in triangles]


def mesh_geometry(obj, matrix=None, face_indices=None, *, orient_closed=False):
    mesh = obj.to_mesh() if face_indices is None else obj.data
    if mesh is None:
        return [], []
    try:
        mesh.calc_loop_triangles()
        vertices = [co.copy() if matrix is None else matrix @ co
                    for co in (vertex.co for vertex in mesh.vertices)]
        triangles = [tuple(tri.vertices) for tri in mesh.loop_triangles
                     if face_indices is None or tri.polygon_index in face_indices]
        if matrix is not None and matrix.to_3x3().determinant() < 0:
            triangles = [(a, c, b) for a, b, c in triangles]
        if orient_closed and face_indices is None:
            triangles=outward_faces(vertices,triangles)
        return vertices, triangles
    finally:
        if face_indices is None:
            obj.to_mesh_clear()


class Shape:
    def __init__(self, vertices, triangles):
        self.vertices = vertices
        self.triangles = triangles
        self.box = bounds(vertices)
        self.tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
        self._closed = None
        self._samples = None

    def has_volume(self):
        if self._closed is None:
            edges = defaultdict(int)
            for a, b, c in self.triangles:
                for edge in ((a, b), (b, c), (c, a)):
                    edges[tuple(sorted(edge))] += 1
            self._closed = bool(edges) and all(count == 2 for count in edges.values())
        return self._closed

    def contains(self, point):
        if not all(self.box[0][i] + CONTACT_EPS < point[i] < self.box[1][i] - CONTACT_EPS
                   for i in range(3)) or not self.has_volume():
            return False
        # An oblique ray avoids counting coplanar faces and most shared edges twice.
        direction = Vector((1.0, 0.173, 0.321)).normalized()
        origin = point
        hits = 0
        while hits < 256:
            location, _, _, distance = self.tree.ray_cast(origin, direction)
            if location is None:
                return bool(hits % 2)
            if hits == 0 and distance < CONTACT_EPS:
                return False
            hits += 1
            origin = location + direction * CONTACT_EPS
        return False

    def containment_samples(self):
        if self._samples is None:
            root = list(range(len(self.vertices)))
            def representative(index):
                while root[index] != index:
                    root[index] = root[root[index]]
                    index = root[index]
                return index
            connected = set()
            for a, b, c in self.triangles:
                connected.update((a, b, c))
                first = representative(a)
                for index in (b, c):
                    root[representative(index)] = first
            representatives = sorted({representative(i) for i in connected})
            self._samples = [self.vertices[index] for index in representatives]
        return self._samples

    def intersects(self, other):
        if not overlaps(self.box, other.box):
            return False
        if self.tree.overlap(other.tree):
            return True
        # Triangle intersection misses closed meshes contained wholly in another one.
        return (any(self.contains(point) for point in other.containment_samples())
                or any(other.contains(point) for point in self.containment_samples()))


class Asset:
    def __init__(self, source, depsgraph, *, use_rules=True, weight=1):
        self.source = source
        self.library = bool(source.get("detailkit_library_id") or source.get("detailkit_library_origin"))
        self.active_rules = self.library and use_rules
        self.rules = source.detailkit_asset_rules if use_rules else SimpleNamespace(
            upright=False, axes=(True,True,True), align=True, stackable=True, weight=1.0,
            scale_min=1.0, scale_max=1.0, spacing=0.0, surface="ANY", contact_offset=0.0,
            nest=0.0,max_height=0.0,cluster=False,library_modes="",library_scale_limit=False)
        self.weight=self.rules.weight*weight
        evaluated = source.evaluated_get(depsgraph)
        self.vertices, self.triangles = mesh_geometry(evaluated)
        if not self.triangles:
            raise ValueError(f'{source.name} has no evaluated mesh faces.')
        self.local_box = bounds(self.vertices)
        self.corners = corners(self.local_box)
        self.center = (Vector(self.local_box[0]) + Vector(self.local_box[1])) * 0.5
        self.source_linear = evaluated.matrix_world.to_3x3()
        self.source_rotation = evaluated.matrix_world.to_quaternion()
        # Extent after source scaling determines the layout pitch and brush spacing.
        self.extent = bounds([self.source_linear @ co for co in self.corners])
        self.width = max(self.extent[1][i] - self.extent[0][i] for i in (0, 1))

    def fits_surface(self,normal):
        dot=normal.dot(UP)
        return {"GROUND":dot>=.53,"WALL":abs(dot)<=.48,"CEILING":dot<=-.53}.get(self.rules.surface,True)

    def matrix(self, point, normal, settings, rng, *, tangent=None, rotate=None, scale=1.0):
        alignment = settings.align and self.rules.align
        z = normal if alignment else UP
        original_x = self.source_rotation @ X
        x, y = frame(z, tangent if tangent is not None else original_x)
        original = self.source_rotation.to_matrix()
        if alignment or self.rules.upright or tangent is not None:
            orientation = Matrix((x, y, z)).transposed()
        else:
            orientation = original
        rotation = rotate or (0.0, 0.0, 0.0)
        angles = []
        for axis in range(3):
            allow = self.rules.axes[axis] and (axis == 2 or not self.rules.upright)
            jitter = rng.uniform(-settings.rotation, settings.rotation) if allow else 0.0
            angles.append(settings.orientation[axis] + rotation[axis] + jitter if allow else 0.0)
        low, high = sorted((self.rules.scale_min, self.rules.scale_max))
        variation=rng.uniform(low, high) * (1.0 + rng.uniform(-settings.scale_variation, settings.scale_variation))
        if self.active_rules and self.rules.library_scale_limit:
            variation=max(low,min(high,variation))
        scale *= variation
        linear = (orientation @ Euler(angles, 'XYZ').to_matrix()
                  @ original.transposed() @ self.source_linear) * scale
        # Center in the tangent plane and use actual evaluated vertices for the contact depth.
        center = linear @ self.center
        axial = linear.transposed() @ normal
        low_projection = min(vertex.dot(axial) for vertex in self.vertices)
        translation = point - (center - normal * center.dot(normal)) + normal * (settings.offset + self.rules.contact_offset - low_projection)
        result = linear.to_4x4()
        result.translation = translation
        return result


@dataclass
class Placement:
    asset: Asset
    matrix: Matrix
    anchor: Vector
    gap: float

    def __post_init__(self):
        self._shape = None
        self.update_bounds()

    def update_bounds(self):
        self.corners = [self.matrix @ co for co in self.asset.corners]
        self.box = bounds(self.corners)
        linear = self.matrix.to_3x3()
        self.edges = [linear @ axis for axis in AXES]

    def shape(self):
        if self._shape is None:
            self._shape = Shape([self.matrix @ vert for vert in self.asset.vertices], self.asset.triangles)
        return self._shape

    def lift(self, height):
        self.matrix.translation += UP * height
        self.anchor += UP * height
        self._shape = None
        self.update_bounds()


class SceneMesh:
    gap = 0.0

    def __init__(self, obj, matrix, depsgraph):
        self.original = obj.original
        self.depsgraph = depsgraph
        self.matrix = matrix.copy()
        self.box = bounds([self.matrix @ Vector(co) for co in obj.bound_box])
        self._shape = None

    def shape(self):
        if self._shape is None:
            evaluated = self.original.evaluated_get(self.depsgraph)
            vertices, triangles = mesh_geometry(evaluated, self.matrix, orient_closed=True)
            if triangles:
                self._shape = Shape(vertices, triangles)
        return self._shape


def collision_geometry(obj, include_curves=False):
    if obj.type=='MESH':
        return True
    return include_curves and obj.type=='CURVE' and bool(obj.data.bevel_depth or obj.data.bevel_object or obj.data.extrude)


class World:
    def __init__(self, context, exclude=(), *, ignore_decals=False, include_curves=False):
        self.depsgraph = context.evaluated_depsgraph_get()
        excluded = set(exclude)
        self.meshes = []
        self._index = None
        for instance in self.depsgraph.object_instances:
            obj = instance.object
            if (not collision_geometry(obj,include_curves) or obj.original in excluded
                    or (ignore_decals and obj.original.get("detailkit_decal_kind"))):
                continue
            if instance.is_instance:
                if instance.parent and instance.parent.original in excluded:
                    continue
            elif not obj.original.visible_get(view_layer=context.view_layer):
                continue
            self.meshes.append(SceneMesh(obj, instance.matrix_world, self.depsgraph))

    def within(self, box):
        if self._index is None or len(self._index.items) != len(self.meshes):
            self._index = PlacementIndex(.8)
            for mesh in self.meshes:
                self._index.add(mesh)
        return (self._index.items[key] for key in sorted(self._index.nearby(box)))

    def ray(self, origin, direction, limit=100000.0):
        closest = None
        segment = self.meshes if limit > 12 else self.within(bounds((origin, origin+direction*limit)))
        for mesh in segment:
            if not ray_bounds(mesh.box, origin, direction, limit):
                continue
            shape = mesh.shape()
            if shape:
                point, normal, _, distance = shape.tree.ray_cast(origin, direction, limit)
                if point is not None:
                    closest = (point, normal.normalized(), mesh.original)
                    limit = distance
        return closest

    def collides(self, placement):
        # Contact at a shared face is allowed. Inset the candidate by a small world-space amount.
        proxy = None
        for mesh in self.within(placement.box):
            if not overlaps(placement.box, mesh.box):
                continue
            obstacle = mesh.shape()
            if obstacle is None:
                continue
            if proxy is None:
                center = placement.matrix @ placement.asset.center
                shrunk = []
                for vertex in placement.asset.vertices:
                    world = placement.matrix @ vertex
                    outward = world - center
                    shrink = min(0.002, CONTACT_EPS / max(outward.length, EPSILON))
                    shrunk.append(world - outward * shrink)
                proxy = Shape(shrunk, placement.asset.triangles)
            if proxy.intersects(obstacle):
                return True
        return False


def too_close(a, b, gap):
    if not overlaps(a.box, b.box, gap):
        return False
    ae, be = a.edges, b.edges
    axes = [edges[i].cross(edges[(i + 1) % 3]) for edges in (ae, be) for i in range(3)]
    axes.extend(u.cross(v) for u in ae for v in be)
    for axis in axes:
        if axis.length_squared < EPSILON ** 2:
            continue
        axis.normalize()
        x = [vertex.dot(axis) for vertex in a.corners]
        y = [vertex.dot(axis) for vertex in b.corners]
        if max(x) + gap <= min(y) + CONTACT_EPS or max(y) + gap <= min(x) + CONTACT_EPS:
            return False
    return True


class PlacementIndex:
    """Spatial index for accepted placements, including brush lookups and local erasing."""

    def __init__(self, cell_size):
        self.size = max(0.05, cell_size)
        self.items = {}
        self.cells = defaultdict(set)
        self.large = set()
        self.next_id = 0
        self.max_gap = 0.0

    def range(self, box, padding=0.0):
        low, high = box
        ranges = [range(floor((a - padding) / self.size), floor((b + padding) / self.size) + 1)
                  for a, b in zip(low, high)]
        if len(ranges[0]) * len(ranges[1]) * len(ranges[2]) > 2048:
            return None
        return product(*ranges)

    def nearby(self, box, padding=0.0):
        cells = self.range(box, padding)
        if cells is None:
            return set(self.items)
        ids = set(self.large)
        for cell in cells:
            ids.update(self.cells.get(cell, ()))
        return ids

    def add(self, placement):
        key = self.next_id
        self.next_id += 1
        self.items[key] = placement
        self.max_gap = max(self.max_gap, placement.gap)
        cells = self.range(placement.box)
        if cells is None:
            self.large.add(key)
        else:
            for cell in cells:
                self.cells[cell].add(key)

    def remove(self, key):
        item = self.items.pop(key)
        cells = self.range(item.box)
        if cells is None:
            self.large.discard(key)
        else:
            for cell in cells:
                self.cells[cell].discard(key)

    def conflicts(self, placement, *, stack=False):
        keys = self.nearby(placement.box, 0.0 if stack else max(placement.gap, self.max_gap))
        for key in keys:
            other = self.items[key]
            gap = 0.0 if stack else max(placement.gap, other.gap)
            if too_close(placement, other, gap):
                if not stack or placement.shape().intersects(other.shape()):
                    return True
        return False
