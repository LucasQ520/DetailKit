# SPDX-License-Identifier: GPL-3.0-or-later
from bisect import bisect_right
from math import cos, pi, sin

import bpy
from mathutils import Vector

EPSILON = 1e-6
UP = Vector((0, 0, 1))


def distinct(points):
    result = []
    for point in points:
        if not result or (point - result[-1]).length > EPSILON:
            result.append(point)
    return result


def frame(axis, reference=UP):
    axis = axis.normalized()
    radial = reference - axis * axis.dot(reference)
    if radial.length < EPSILON:
        fallback = Vector((1, 0, 0)) if abs(axis.x) < 0.9 else Vector((0, 1, 0))
        radial = fallback - axis * axis.dot(fallback)
    radial.normalize()
    return radial, axis.cross(radial)


class Route:
    def __init__(self, points):
        self.points = points
        self.distances = [0.0]
        for start, end in zip(points, points[1:]):
            self.distances.append(self.distances[-1] + (end - start).length)
        self.length = self.distances[-1]

    def at(self, distance):
        distance = min(self.length, max(0.0, distance))
        index = min(len(self.points) - 2, bisect_right(self.distances, distance) - 1)
        start, end = self.points[index:index + 2]
        segment = self.distances[index + 1] - self.distances[index]
        return start.lerp(end, (distance - self.distances[index]) / segment), (end - start).normalized()


class Hardware:
    """Build disconnected fittings in one mesh with consistent winding and smooth curved sides."""

    def __init__(self):
        self.vertices = []
        self.faces = []
        self.smooth = []

    def loop(self, points):
        first = len(self.vertices)
        self.vertices.extend(points)
        return list(range(first, len(self.vertices)))

    def face(self, indices, smooth=False):
        self.faces.append(indices)
        self.smooth.append(smooth)

    def bridge(self, first, second, smooth=False):
        for index, start in enumerate(first):
            following = (index + 1) % len(first)
            self.face((start, first[following], second[following], second[index]), smooth)

    def ring(self, center, u, v, radius, sides):
        return self.loop([
            center + radius * (u * cos(2 * pi * i / sides) + v * sin(2 * pi * i / sides))
            for i in range(sides)
        ])

    def sleeve(self, sections, outside, inside, sides=24):
        outer = []
        inner = []
        for center, axis, reference in sections:
            u, v = frame(axis, reference)
            outer.append(self.ring(center, u, v, outside, sides))
            inner.append(self.ring(center, u, v, inside, sides))
        for first, second in zip(outer, outer[1:]):
            self.bridge(first, second, True)
        for first, second in zip(inner, inner[1:]):
            self.bridge(second, first, True)
        self.bridge(inner[0], outer[0])
        self.bridge(outer[-1], inner[-1])

    def collar(self, center, axis, length, outside, inside):
        offset = axis * (length / 2)
        self.sleeve(((center - offset, axis, UP), (center + offset, axis, UP)), outside, inside)

    def cylinder(self, center, axis, depth, radius, sides=12):
        u, v = frame(axis)
        offset = axis * (depth / 2)
        first = self.ring(center - offset, u, v, radius, sides)
        second = self.ring(center + offset, u, v, radius, sides)
        self.face(tuple(reversed(first)))
        self.face(second)
        self.bridge(first, second, sides > 8)

    def box(self, center, u, v, half_u, half_v, half_depth):
        offset = u.cross(v) * half_depth
        corners = [center + u * x * half_u + v * y * half_v for x, y in
                   [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
        first = self.loop([corner - offset for corner in corners])
        second = self.loop([corner + offset for corner in corners])
        self.face(tuple(reversed(first)))
        self.face(second)
        self.bridge(first, second)

    def data(self, name, material):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.update()
        mesh.materials.append(material)
        return mesh


def curve_data(name, splines, radius=0.0, material=None):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 4
    curve.use_fill_caps = bool(radius)
    for points in splines:
        spline = curve.splines.new('POLY')
        spline.points.add(len(points) - 1)
        for control, point in zip(spline.points, points):
            control.co = (*point, 1.0)
    if material:
        curve.materials.append(material)
    return curve
