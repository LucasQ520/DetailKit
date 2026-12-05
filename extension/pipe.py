# SPDX-License-Identifier: GPL-3.0-or-later
from math import ceil, cos, pi, sin, tan

from mathutils import Vector
from mathutils.geometry import interpolate_bezier

from .geometry import EPSILON, Hardware, Route, curve_data, distinct, frame
from .rigs import material

DIRECTIONS = {
    'PX': Vector((1, 0, 0)), 'NX': Vector((-1, 0, 0)),
    'PY': Vector((0, 1, 0)), 'NY': Vector((0, -1, 0)),
    'PZ': Vector((0, 0, 1)), 'NZ': Vector((0, 0, -1)),
}


def round_corners(points, radius):
    centerline = [points[0]]
    elbows = []
    for previous, corner, following in zip(points, points[1:], points[2:]):
        incoming = corner - previous
        outgoing = following - corner
        u, v = incoming.normalized(), outgoing.normalized()
        angle = u.angle(v)
        if angle > pi - 0.02:
            raise ValueError("A pipe path cannot reverse at a point. Add two bends to make a U-turn.")
        if radius <= EPSILON or angle < 0.02:
            centerline.append(corner)
            continue
        # Leave room for two neighboring bends on the same short segment.
        trim = min(radius * tan(angle / 2), 0.46 * min(incoming.length, outgoing.length))
        effective_radius = trim / tan(angle / 2)
        normal = u.cross(v).normalized()
        inward = normal.cross(u)
        start = corner - u * trim
        steps = max(5, ceil(angle / (pi / 36)))
        sections = []
        for step in range(steps + 1):
            theta = angle * step / steps
            point = start + effective_radius * (sin(theta) * u + (1 - cos(theta)) * inward)
            tangent = cos(theta) * u + sin(theta) * inward
            sections.append((point, tangent, normal))
            centerline.append(point)
        elbows.append(sections)
    centerline.append(points[-1])
    return distinct(centerline), elbows


def read_spline(spline, radius):
    if spline.use_cyclic_u:
        raise ValueError("Open the pipe path before regenerating.")
    if spline.type == 'POLY':
        points = distinct(point.co.xyz for point in spline.points)
        if len(points) < 2:
            raise ValueError("Each pipe path needs at least two different points.")
        return round_corners(points, radius)
    if spline.type != 'BEZIER':
        raise ValueError("Pipe paths support open Poly and Bézier splines.")
    controls = spline.bezier_points
    points = []
    for a, b in zip(controls, controls[1:]):
        points.extend(interpolate_bezier(
            a.co, a.handle_right, b.handle_left, b.co, min(64, max(12, spline.resolution_u)),
        ))
    points = distinct(points)
    if len(points) < 2:
        raise ValueError("Each pipe path needs at least two different points.")
    return points, []


def add_elbows(mesh, elbows, radius):
    for sections in elbows:
        mesh.sleeve(sections, radius * 1.095, radius * 0.97)
        for point, tangent, _ in (sections[0], sections[-1]):
            mesh.collar(point, tangent, radius * 0.46, radius * 1.23, radius * 0.97)


def add_flange(mesh, end, outward, radius):
    mesh.collar(end - outward * radius * 0.30, outward, radius * 0.95, radius * 1.25, radius * 0.92)
    center = end + outward * radius * 0.16
    mesh.collar(center+outward*radius*.20,outward,radius*.12,radius*1.52,radius*.94)
    mesh.collar(center, outward, radius * 0.44, radius * 1.77, radius * 0.82)
    u, v = frame(outward)
    for index in range(6):
        theta = index * pi / 3
        radial = u * cos(theta) + v * sin(theta)
        bolt = center + radial * radius * 1.49
        mesh.cylinder(bolt + outward * radius * 0.27, outward, radius * 0.15, radius * 0.14, 6)


def mount_on_straight(route, midpoint, interval, radius, wall):
    for fraction in (0, -0.1, 0.1, -0.2, 0.2, -0.3, 0.3, -0.4, 0.4):
        distance = midpoint + fraction * interval
        point, axis = route.at(distance)
        _, before = route.at(distance - radius * 1.25)
        _, after = route.at(distance + radius * 1.25)
        if before.dot(after) >= 0.985 and abs(axis.dot(wall)) <= 0.15:
            return point, axis
    return None


def add_brackets(mesh, route, settings, radius):
    wall = DIRECTIONS[settings.wall_direction]
    # Leave room for fittings. Shift a proposed bracket within its interval if it lands on a bend.
    margin = radius * 3.5
    usable = route.length - 2 * margin
    if usable <= EPSILON:
        return
    count = min(256, max(1, ceil(usable / settings.bracket_spacing)))
    interval = usable / count
    for index in range(count):
        distance = margin + interval * (index + 0.5)
        mount = mount_on_straight(route, distance, interval, radius, wall)
        if mount is None:
            continue
        point, axis = mount
        toward_wall = (wall - axis * wall.dot(axis)).normalized()
        across = toward_wall.cross(axis).normalized()
        reach = max(radius * 1.32, settings.mount_distance)
        plate = point + toward_wall * (reach - radius * 0.14)
        mesh.box(plate, axis, across, radius * 0.91, radius * 1.55, radius * 0.14)
        stem_start = radius * 0.94
        stem_end = reach - radius * 0.18
        if stem_end > stem_start:
            middle = point + toward_wall * ((stem_start + stem_end) / 2)
            mesh.box(middle, axis, across, radius * 0.32, radius * 0.47, (stem_end - stem_start) / 2)
        mesh.collar(point, axis, radius * 0.63, radius * 1.16, radius * 0.97)
        for side in (-1, 1):
            bolt = plate + across * (side * radius * 1.17) - toward_wall * radius * 0.17
            mesh.cylinder(bolt, toward_wall, radius*.25, radius*.055, 10)
            mesh.cylinder(bolt-toward_wall*radius*.055,toward_wall,radius*.16,radius*.10,6)


def build(path, settings):
    routes = [read_spline(spline, settings.corner_radius) for spline in path.splines]
    if not routes:
        raise ValueError("Add at least one open pipe path.")
    radius = settings.diameter / 2
    fittings = Hardware()
    mounts = Hardware()
    for points, elbows in routes:
        route = Route(points)
        if settings.elbows:
            add_elbows(fittings, elbows, radius)
        if settings.connectors:
            add_flange(fittings, points[0], -route.at(0.0)[1], radius)
            add_flange(fittings, points[-1], route.at(route.length)[1], radius)
        if settings.brackets:
            add_brackets(mounts, route, settings, radius)
    pipe_mat = settings.material or material("Painted pipe", (0.19, 0.32, 0.36), 0.35, 0.37)
    output = [("Pipe", curve_data("DetailKit Pipe", [points for points, _ in routes], radius, pipe_mat))]
    if fittings.faces or mounts.faces:
        metal = settings.hardware_material or material("Galvanized steel", (0.30, 0.33, 0.35), 0.78, 0.31)
        if fittings.faces:
            output.append(("Fittings", fittings.data("DetailKit Pipe Fittings", metal)))
        if mounts.faces:
            output.append(("Brackets", mounts.data("DetailKit Brackets", metal)))
    return output
