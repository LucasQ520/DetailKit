# SPDX-License-Identifier: GPL-3.0-or-later
from collections import defaultdict
from math import ceil, floor, pi

from mathutils import Vector
from mathutils.geometry import interpolate_bezier

from ..geometry import EPSILON, UP, Route, distinct, frame
from .spatial import CONTACT_EPS, X, mesh_geometry


def cross(a, b, c):
    return (b - a).cross(c - a)


def hull(points):
    ordered = [Vector(co) for co in sorted({tuple(p) for p in points})]
    if len(ordered) <= 2:
        return ordered
    def half(sequence):
        result = []
        for point in sequence:
            while len(result) > 1 and cross(result[-2], result[-1], point) <= EPSILON:
                result.pop()
            result.append(point)
        return result
    return half(ordered)[:-1] + half(reversed(ordered))[:-1]


def within_convex(point, polygon, tolerance=-EPSILON):
    return all(cross(a, b, point) >= tolerance for a, b in zip(polygon, polygon[1:] + polygon[:1]))


def segment_distance(point, a, b):
    edge = b - a
    t = min(1.0, max(0.0, (point - a).dot(edge) / max(edge.length_squared, EPSILON ** 2)))
    return (point - (a + t * edge)).length


def crosses(a, b, c, d):
    ab = cross(a, b, c) * cross(a, b, d)
    cd = cross(c, d, a) * cross(c, d, b)
    return ab < -EPSILON ** 2 and cd < -EPSILON ** 2


class Patch:
    def __init__(self, vertices, triangles, normal):
        self.normal = normal
        self.u, self.v = frame(normal, X)
        self.origin = vertices[triangles[0][0]]
        points = {index: self.project(vertices[index]) for tri in triangles for index in tri}
        self.triangles = []
        directed = {}
        counts = defaultdict(int)
        for triangle in triangles:
            a, b, c = triangle
            if cross(points[a], points[b], points[c]) < 0:
                b, c = c, b
            self.triangles.append([points[a], points[b], points[c]])
            for first, second in ((a, b), (b, c), (c, a)):
                edge = tuple(sorted((first, second)))
                counts[edge] += 1
                directed[edge] = (points[first], points[second])
        self.boundary = [directed[edge] for edge, count in counts.items() if count == 1]
        self.low = Vector(tuple(min(point[i] for point in points.values()) for i in range(2)))
        self.high = Vector(tuple(max(point[i] for point in points.values()) for i in range(2)))
        self.area = sum(abs(cross(*tri)) * 0.5 for tri in self.triangles)
        self.center = (self.low + self.high) * 0.5

    def project(self, point):
        ray = point - self.origin
        return Vector((ray.dot(self.u), ray.dot(self.v)))

    def world(self, point):
        return self.origin + point.x * self.u + point.y * self.v

    def has_point(self, point):
        return any(within_convex(point, triangle) for triangle in self.triangles)

    def fits(self, placement, padding):
        footprint = hull(self.project(point) for point in placement.corners)
        if len(footprint) < 3 or not all(self.has_point(point) for point in footprint):
            return False
        edges = list(zip(footprint, footprint[1:] + footprint[:1]))
        for a, b in self.boundary:
            # Covers a hole inside the footprint as well as an edge that crosses it.
            if within_convex((a + b) * 0.5, footprint, EPSILON):
                return False
            for start, end in edges:
                if crosses(a, b, start, end):
                    return False
                if padding > EPSILON and min(
                    segment_distance(start, a, b), segment_distance(end, a, b),
                    segment_distance(a, start, end), segment_distance(b, start, end),
                ) < padding - CONTACT_EPS:
                    return False
        return True

    def candidates(self, mode, pitch, padding, rng, budget):
        size = self.high - self.low
        if mode == 'EDGE':
            # A boundary edge follows its oriented triangle with the patch on its left.
            inset = pitch * 0.51 + padding
            for a, b in self.boundary:
                edge = b - a
                if edge.length < EPSILON:
                    continue
                inward = Vector((-edge.y, edge.x)).normalized()
                count = max(1, floor(edge.length / pitch))
                for index in range(count):
                    yield a.lerp(b, (index + 0.5) / count) + inset * inward
        elif mode in {'RANDOM', 'CLUSTER'}:
            def sample():
                return self.low + Vector((rng.random() * size.x, rng.random() * size.y))
            clusters = [candidate for candidate in (sample() for _ in range(24))
                        if self.has_point(candidate)][:max(1, min(6, ceil(self.area / (pitch * pitch * 15))))]
            for _ in range(budget):
                if mode == 'RANDOM' or not clusters:
                    yield sample()
                else:
                    center = rng.choice(clusters)
                    width = max(pitch * 0.8, min(size.x, size.y) * 0.18)
                    yield center + Vector((rng.gauss(0, width), rng.gauss(0, width)))
        else:
            nx, ny = (max(1, min(200, floor(axis / pitch))) for axis in size)
            for j in range(ny):
                for i in range(nx):
                    yield self.low + Vector((size.x * (i + 0.5) / nx, size.y * (j + 0.5) / ny))


def patches_from_geometry(vertices, triangles, *, manual=False):
    normals = {}
    edge_uses = defaultdict(list)
    for index, tri in enumerate(triangles):
        a, b, c = (vertices[i] for i in tri)
        normal = (b - a).cross(c - a)
        if normal.length <= EPSILON:
            continue
        normal.normalize()
        if not manual and normal.z < 0.60:
            continue
        normals[index] = normal
        for i, j in zip(tri, tri[1:] + tri[:1]):
            edge_uses[tuple(sorted((i, j)))].append(index)
    adjacent = defaultdict(set)
    for uses in edge_uses.values():
        for i in uses:
            for j in uses:
                if i != j and normals[i].dot(normals[j]) > 0.9995:
                    adjacent[i].add(j)
    pending = set(normals)
    patches = []
    while pending:
        first = min(pending)
        pending.remove(first)
        queue = [first]
        indices = [first]
        normal = normals[first]
        origin = vertices[triangles[first][0]]
        while queue:
            for other in sorted(adjacent[queue.pop()]):
                if other in pending and all(
                    abs(normal.dot(vertices[index] - origin)) < 0.001 for index in triangles[other]
                ):
                    pending.remove(other)
                    queue.append(other)
                    indices.append(other)
        patch = Patch(vertices, [triangles[i] for i in indices], normal)
        if patch.area > EPSILON:
            patches.append(patch)
    return patches


def target_patches(settings, depsgraph):
    target = settings.target
    if not target or target.type != 'MESH':
        raise ValueError("Choose a target mesh or capture selected faces in Mesh Edit Mode.")
    evaluated = target.evaluated_get(depsgraph)
    selected = {item.index for item in settings.faces}
    obj = target if selected else evaluated
    vertices, triangles = mesh_geometry(obj, evaluated.matrix_world, selected or None, orient_closed=True)
    patches = patches_from_geometry(vertices, triangles, manual=bool(selected))
    if not patches:
        raise ValueError("No usable surface found. Select faces in Mesh Edit Mode and capture them.")
    return sorted(patches, key=lambda patch: (patch.origin.z, -patch.area))


def curve_routes(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    matrix = evaluated.matrix_world
    for spline in evaluated.data.splines:
        if spline.type == 'POLY':
            points = [matrix @ point.co.xyz for point in spline.points]
        elif spline.type == 'BEZIER':
            controls = list(spline.bezier_points)
            if spline.use_cyclic_u and controls:
                controls.append(controls[0])
            points = []
            for a, b in zip(controls, controls[1:]):
                controls_world = [matrix @ point for point in (a.co, a.handle_right, b.handle_left, b.co)]
                points.extend(interpolate_bezier(*controls_world, max(12, min(96, spline.resolution_u))))
        else:
            continue
        if points and spline.use_cyclic_u:
            points.append(points[0])
        points = distinct(points)
        if len(points) > 1:
            yield Route(points), spline.use_cyclic_u
