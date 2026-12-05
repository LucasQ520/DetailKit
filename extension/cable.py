# SPDX-License-Identifier: GPL-3.0-or-later
from math import cosh, sqrt
from random import Random

from mathutils import Vector

from .geometry import EPSILON, UP, Hardware, Route, curve_data
from .rigs import material


def anchor_points(path):
    if len(path.splines) != 1:
        raise ValueError("A cable path needs one open spline with two anchors.")
    spline = path.splines[0]
    if spline.type != 'POLY' or spline.use_cyclic_u or len(spline.points) != 2:
        raise ValueError("Keep exactly two Poly control points on the cable path.")
    a, b = (point.co.xyz for point in spline.points)
    if (b - a).length <= EPSILON:
        raise ValueError("Move the cable anchors apart.")
    return a, b


def bundle_offsets(count):
    # Sort a hexagonal lattice from the center and center the resulting group.
    steps = range(-4, 5)
    lattice = [(q + r / 2, r * sqrt(3) / 2) for q in steps for r in steps]
    lattice.sort(key=lambda pair: (round(pair[0] ** 2 + pair[1] ** 2, 8), pair[1], pair[0]))
    chosen = lattice[:count]
    mean_x = sum(x for x, _ in chosen) / count
    mean_y = sum(y for _, y in chosen) / count
    return [(x - mean_x, y - mean_y) for x, y in chosen]


def strand_routes(a, b, settings):
    axis = (b - a).normalized()
    across = UP.cross(axis)
    if across.length < EPSILON:
        across = Vector((1, 0, 0))
    else:
        across.normalize()
    across_up = axis.cross(across).normalized()
    spacing = max(settings.diameter * 1.03, settings.spacing)
    if settings.layout == 'BUNDLE':
        offsets = bundle_offsets(settings.count)
    else:
        offsets = [(0, index - (settings.count - 1) / 2) for index in range(settings.count)]
    rng = Random(settings.seed)
    tension = min(4.0, max(0.15, 5 * settings.sag / (b - a).length))
    denominator = cosh(tension / 2) - 1.0
    # Approximate sag along local gravity. Nearly vertical spans taper to a straight run.
    gravity_factor = min(1.0, 4.0 * UP.cross(axis).length)
    strands = []
    for x, y in offsets:
        offset = spacing * (across * x + across_up * y)
        strength = settings.variation * (0.25 if settings.layout == 'BUNDLE' else 1.0)
        sag_limit = spacing * 0.14 if settings.layout == 'BUNDLE' else settings.sag * 0.24
        sag = max(0.0, settings.sag + rng.uniform(-1, 1) * min(sag_limit, settings.sag) * strength)
        sag *= gravity_factor
        drift = rng.uniform(-0.15, 0.15) * spacing * strength
        points = []
        for index in range(49):
            t = index / 48
            droop = (cosh(tension / 2) - cosh(tension * (t - 0.5))) / denominator
            points.append(a.lerp(b, t) + offset + droop * (across * drift - UP * sag))
        strands.append((points, offset))
    return strands


def add_attachment(mesh, point, inward, radius, spacing):
    # Scale hardware to fit closely spaced strands.
    shoulder = min(radius * 1.64, spacing * 0.48)
    u = radius * 0.55
    mount_radius = max(radius * 0.76, shoulder)
    mesh.cylinder(point - inward * u, inward, u * 1.3, mount_radius, 12)
    mesh.collar(point + inward * u * 0.6, inward, u * 1.8, mount_radius, radius * 0.72)
    mesh.collar(point + inward * u * 2.2, inward, u * 1.4, max(radius * 0.88, shoulder * 0.93), radius * 0.76)


def build(path, settings):
    a, b = anchor_points(path)
    strands = strand_routes(a, b, settings)
    radius = settings.diameter / 2
    hardware = Hardware()
    bands = Hardware()
    if settings.hardware:
        spacing = max(settings.diameter * 1.03, settings.spacing)
        for points, _ in strands:
            add_attachment(hardware, points[0], (points[1] - points[0]).normalized(), radius, spacing)
            add_attachment(hardware, points[-1], (points[-2] - points[-1]).normalized(), radius, spacing)
        if settings.count > 1 and settings.layout == 'BUNDLE':
            center = Route([sum((points[i] for points, _ in strands), Vector()) / len(strands)
                            for i in range(len(strands[0][0]))])
            outer = max(offset.length for _, offset in strands) + radius
            count = min(20, max(0, int(center.length / max(0.7, outer * 7))))
            for index in range(count):
                point, tangent = center.at(center.length * (index + 1) / (count + 1))
                bands.collar(point, tangent, radius * 0.85, outer + radius * 0.25, outer - radius * 0.12)
    jacket = settings.material or material("Cable jacket", (0.036, 0.047, 0.057), 0.0, 0.44)
    output = [("Cables", curve_data("DetailKit Cables", [points for points, _ in strands], radius, jacket))]
    if hardware.faces:
        metal = settings.hardware_material or material("Galvanized steel", (0.30, 0.33, 0.35), 0.78, 0.31)
        output.append(("Attachments", hardware.data("DetailKit Cable Attachments", metal)))
    if bands.faces:
        band_mat = material("Cable band", (0.22, 0.26, 0.30), 0.32, 0.39)
        output.append(("Bands", bands.data("DetailKit Cable Bands", band_mat)))
    return output
