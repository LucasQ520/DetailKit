# SPDX-License-Identifier: GPL-3.0-or-later
from collections import deque
from dataclasses import dataclass
from itertools import chain
from math import ceil, cos, floor, pi, sin, sqrt
from random import Random

from mathutils import Vector

from ..geometry import EPSILON, UP, frame
from . import model, surfaces
from .spatial import Asset, CONTACT_EPS, Placement, PlacementIndex, World

ZERO = (0.0, 0.0, 0.0)


@dataclass
class Stamp:
    point: Vector
    normal: Vector
    rotate: tuple = ZERO
    scale: float = 1.0
    erase: bool = False
    radius: float = 0.0
    seed: int = 0
    source: object = None
    target: object = None

    @classmethod
    def stored(cls, entry, depsgraph=None):
        point, normal = Vector(entry.point), Vector(entry.normal)
        if entry.target and depsgraph is not None:
            matrix = entry.target.evaluated_get(depsgraph).matrix_world
            point = matrix @ Vector(entry.local_point)
            normal = (matrix.to_3x3().inverted_safe().transposed() @ Vector(entry.local_normal)).normalized()
        return cls(point, normal, tuple(entry.rotate), entry.scale,
                   entry.erase, entry.radius, entry.seed, entry.source, entry.target)

    def save(self, entry):
        entry.point, entry.normal = self.point, self.normal
        entry.rotate, entry.scale = self.rotate, self.scale
        entry.erase, entry.radius, entry.seed = self.erase, self.radius, self.seed
        entry.source = self.source
        if self.target:
            matrix = self.target.matrix_world
            entry.target = self.target
            entry.local_point = matrix.inverted_safe() @ self.point
            entry.local_normal = (matrix.to_3x3().transposed() @ self.normal).normalized()


class Planner:
    def __init__(self, context, kind, settings, group=None):
        self.kind = kind
        self.settings = settings
        self.site_layouts = group is None or group.get("detailkit_placement_layout_version",1)>=2
        self.rng = Random(settings.seed)
        self.cursor = context.scene.cursor.location.copy()
        outputs = model.registered_outputs(group) if group else ()
        self.world = World(context, outputs, ignore_decals=True)
        objects = model.sources(settings)
        if not objects:
            raise ValueError("Choose one or more source meshes, or choose an asset collection.")
        self.assets = []
        self.skipped = []
        library=settings.source_mode=='LIBRARY'
        weights={ref.object:ref.weight for ref in settings.sources} if library else {}
        for obj in objects:
            try:
                asset=Asset(obj, self.world.depsgraph, use_rules=not library or settings.use_library_rules,
                            weight=weights.get(obj,1.0))
                modes=asset.rules.library_modes.split(",") if asset.rules.library_modes else ()
                if asset.weight>0 and (not modes or kind in modes):
                    self.assets.append(asset)
            except ValueError:
                self.skipped.append(obj.name)
        if not self.assets:
            raise ValueError("Choose assets with mesh faces and a placement weight above zero.")
        self.ordered = sorted(self.assets, key=lambda asset: asset.source.name_full)
        self.width = sorted(asset.width for asset in self.assets)[len(self.assets) // 2]
        self.index = PlacementIndex(max(0.15, self.width, settings.spacing))
        self.by_source = {asset.source: asset for asset in self.assets}

    @property
    def result(self):
        return list(self.index.items.values())

    def pick(self, rng, *, stack=False, alternate=None, normal=None, center=False):
        assets = self.assets if stack else self.ordered
        assets = [asset for asset in assets if (not stack or asset.rules.stackable)
                  and (normal is None or asset.fits_surface(normal))]
        if not assets:
            return None
        if alternate is not None:
            return assets[alternate % len(assets)]
        return rng.choices(assets, weights=[asset.weight*(2.0 if center and asset.rules.cluster else 1.0) for asset in assets], k=1)[0]

    def candidate(self, asset, point, normal, rng, **orientation):
        matrix = asset.matrix(point, normal, self.settings, rng, **orientation)
        return Placement(asset, matrix, point.copy(), max(asset.rules.spacing, self.settings.spacing))

    def valid(self, placement, *, stack=False):
        if self.settings.collision and self.world.collides(placement):
            return False
        # Minimum spacing is respected across a layout even with scene collision disabled.
        return not self.index.conflicts(placement, stack=stack)

    def surface(self, stamp, *, commit=True):
        rng = Random((self.settings.seed << 16) ^ stamp.seed)
        asset = self.by_source.get(stamp.source) if stamp.source else self.pick(rng,normal=stamp.normal)
        if not asset or not asset.fits_surface(stamp.normal):
            return None, False
        placement = self.candidate(asset, stamp.point, stamp.normal, rng,
                                   rotate=stamp.rotate, scale=stamp.scale)
        allowed = len(self.index.items) < self.settings.count and self.valid(placement)
        if allowed and commit:
            self.index.add(placement)
        return placement, allowed

    def brush_dab(self, stamp):
        if stamp.erase:
            extent = Vector((stamp.radius,) * 3)
            for key in self.index.nearby((stamp.point - extent, stamp.point + extent)):
                if (self.index.items[key].anchor - stamp.point).length <= stamp.radius:
                    self.index.remove(key)
            return
        rng = Random((self.settings.seed << 16) ^ stamp.seed)
        radius = stamp.radius or self.settings.radius
        u, v = frame(stamp.normal)
        pitch = max(0.03, self.settings.spacing + self.width)
        trials = max(2, min(40, int(8 * self.settings.density * (radius / pitch) ** 2)))
        for index in range(trials):
            if len(self.index.items) >= self.settings.count:
                break
            r, angle = (radius * sqrt(rng.random()), rng.uniform(0.0, 2 * pi)) if index else (0.0, 0.0)
            origin = stamp.point + r * (u * cos(angle) + v * sin(angle))
            reach = max(radius * 0.6, 0.03)
            hit = self.world.ray(origin + stamp.normal * reach, -stamp.normal, reach * 2)
            if hit is None or hit[1].dot(stamp.normal) < 0.62 or (stamp.target and hit[2] != stamp.target):
                continue
            asset = self.pick(rng,normal=hit[1],center=r<=radius*.53)
            if asset is None:
                continue
            candidate = self.candidate(asset, hit[0], hit[1], rng)
            if self.valid(candidate) and (not self.site_layouts or self.brush_support(candidate,hit[1],hit[2])):
                self.index.add(candidate)

    def brush_support(self,placement,normal,target):
        # Probe the actual low contacts, including feet and legs. A hit at the stamp
        # center alone does not put a wide prop on the supporting surface.
        u,v=frame(normal)
        vertices=[placement.matrix @ vertex for vertex in placement.asset.vertices]
        level=min(vertex.dot(normal) for vertex in vertices)
        low=[vertex for vertex in vertices if vertex.dot(normal)<level+.006]
        checks=[selector(low,key=lambda vertex:vertex.dot(axis))
                for axis in (u,v) for selector in (min,max)]
        for point in checks:
            offset=self.settings.offset+placement.asset.rules.contact_offset
            hit=self.world.ray(point+normal*(.014-offset),-normal,.040)
            if not hit or hit[2]!=target or hit[1].dot(normal)<.56:
                return False
        return True

    def replay(self, stamps):
        for entry in stamps:
            stamp = entry if isinstance(entry, Stamp) else Stamp.stored(entry, self.world.depsgraph)
            if self.kind == 'BRUSH':
                self.brush_dab(stamp)
            else:
                self.surface(stamp)

    def fill(self):
        settings = self.settings
        patches = surfaces.target_patches(settings, self.world.depsgraph)
        candidate_sets = deque()
        pitch = max(self.width + settings.spacing, 0.02)
        if settings.layout=='CLUSTER' and self.site_layouts:
            return self.cluster_fill(patches,pitch)
        for patch in patches:
            budget = min(6000, max(40, settings.count * 24))
            points = patch.candidates(settings.layout, pitch, settings.padding, self.rng, budget)
            expected = min(settings.count, max(1, round(patch.area / pitch ** 2 * settings.density)))
            candidate_sets.append((patch, iter(points), expected, 0))
        accepted = 0
        alt_index = 0
        while candidate_sets and len(self.index.items) < settings.count:
            patch, points, expected, placed = candidate_sets.popleft()
            if placed >= expected:
                continue
            point = next(points, None)
            if point is None:
                continue
            success = False
            if patch.has_point(point):
                asset = self.pick(self.rng, stack=settings.layout == 'STACK',
                                  normal=patch.normal,alternate=alt_index if settings.layout == 'ALTERNATE' else None)
                base = self.candidate(asset, patch.world(point), patch.normal, self.rng) if asset else None
                if base and patch.fits(base, settings.padding) and self.valid(base):
                    self.index.add(base)
                    if settings.layout == 'STACK':
                        self.extend_stack(base, settings.layers, settings.max_height)
                    success = True
                    accepted += 1
                    alt_index += 1
            candidate_sets.append((patch, points, expected, placed + int(success)))
        if not accepted:
            raise ValueError("No asset fits those surfaces. Try smaller assets, less padding, or other faces.")

    def cluster_fill(self,patches,pitch):
        settings=self.settings
        for patch in sorted(patches,key=lambda surface:surface.area,reverse=True):
            room=settings.count-len(self.index.items)
            if room<1:
                break
            goal=min(room,max(1,round(patch.area/pitch**2*settings.density)))
            compatible=[asset for asset in self.ordered if asset.fits_surface(patch.normal)]
            if not compatible:
                continue
            large=sorted(compatible,key=lambda asset:(asset.rules.cluster,asset.width),reverse=True)
            small=sorted(compatible,key=lambda asset:asset.width)
            span=patch.high-patch.low
            step=max(pitch*.72, .07)
            nx,ny=(max(1,min(48,ceil(axis/step))) for axis in span)
            grid=[patch.low+Vector((span.x*(i+.5)/nx,span.y*(j+.5)/ny))
                  for j in range(ny) for i in range(nx)]
            grid.sort(key=lambda xy:(xy-patch.center).length_squared)
            ambient=patch.candidates('RANDOM',pitch,settings.padding,self.rng,max(32,goal*16))
            focal_count=min(6,max(1,(goal+4)//5))
            focus=[]
            placed=0
            for xy in chain((patch.center,),grid[:240]):
                if placed>=min(goal,focal_count):
                    break
                if not patch.has_point(xy) or any((xy-center).length<max(pitch*2,width*1.25)
                                                 for center,width in focus):
                    continue
                for asset in large[:3]:
                    candidate=self.candidate(asset,patch.world(xy),patch.normal,self.rng)
                    if patch.fits(candidate,settings.padding) and self.valid(candidate):
                        self.index.add(candidate)
                        focus.append((xy,asset.width))
                        placed+=1
                        break
            satellites=[]
            phase=self.rng.uniform(0,2*pi)
            for steps in (1.0,1.40,1.87,2.36):
                for center,width in focus:
                    distance=max(pitch*.61,width*.51+small[0].width*.51+settings.spacing)*steps
                    for index in range(10):
                        turn=phase+index*2*pi/10+self.rng.uniform(-.11,.11)
                        satellites.append(center+Vector((distance*cos(turn),distance*sin(turn))))
            for xy in chain(satellites,ambient):
                if placed>=goal:
                    break
                if not patch.has_point(xy):
                    continue
                eligible=small[:max(1,(len(small)*2+2)//3)] if satellites else small
                first=self.rng.choices(eligible,weights=[asset.weight for asset in eligible])[0]
                for asset in dict.fromkeys((first,small[0])):
                    candidate=self.candidate(asset,patch.world(xy),patch.normal,self.rng)
                    if patch.fits(candidate,settings.padding) and self.valid(candidate):
                        self.index.add(candidate)
                        placed+=1
                        break
        if not self.result:
            raise ValueError("No asset fits those surfaces. Try smaller assets, less padding, or other faces.")

    def stack(self):
        settings = self.settings
        if not any(asset.rules.stackable for asset in self.assets):
            raise ValueError("Enable Stackable on at least one source asset.")
        if settings.target:
            patches = surfaces.target_patches(settings, self.world.depsgraph)
            cursor = self.cursor
            patches.sort(key=lambda patch: ((patch.world(patch.center) - cursor).length, -patch.area))
            centers = ((patch.world(point), patch) for patch in patches
                       for point in patch.candidates('GRID', self.width + settings.spacing, 0.0, self.rng, 1))
        else:
            # A saved cursor stamp makes cursor-based groups independent of later cursor movement.
            origin = Vector(settings.stamps[0].point) if settings.stamps else self.cursor
            centers = iter(((origin, None),))
        for point, patch in centers:
            for _ in range(8):
                normal=patch.normal if patch else UP
                asset = self.pick(self.rng, stack=True,normal=normal)
                if asset is None:
                    break
                candidate = self.candidate(asset, point, normal, self.rng)
                if candidate.box[1][2] - candidate.box[0][2] > min(settings.max_height,asset.rules.max_height or settings.max_height):
                    continue
                if (not patch or patch.fits(candidate, settings.padding)) and self.valid(candidate):
                    self.index.add(candidate)
                    self.extend_stack(candidate, settings.stack_count, settings.max_height)
                    return
        raise ValueError("Could not seat a stack. Check the base, height, and available space.")

    def extend_stack(self, first, layers, height):
        support = first
        height=min(height,first.asset.rules.max_height or height)
        base_height = first.shape().box[0][2]
        for _ in range(layers - 1):
            limit = self.settings.stack_count if self.kind == 'STACK' else self.settings.count
            if len(self.index.items) >= limit:
                break
            for attempt in range(16):
                asset = self.pick(self.rng, stack=True)
                width = self.settings.stagger * (0.0 if attempt == 15 else 1.0)
                point = support.anchor + Vector((self.rng.uniform(-width, width), self.rng.uniform(-width, width), 0))
                point.z = support.shape().box[1][2]
                candidate = self.candidate(asset, point, UP, self.rng)
                if not seat(candidate, support, self.settings.offset):
                    continue
                nest=asset.rules.nest if asset.source==support.asset.source else 0
                if nest:
                    travel=candidate.box[0][2]-support.box[0][2]
                    desired=nest*candidate.matrix.to_scale().z
                    if desired>travel:
                        candidate.lift(desired-travel)
                cap=min(height,asset.rules.max_height or height)
                if candidate.shape().box[1][2] > base_height + cap + CONTACT_EPS:
                    continue
                if self.valid(candidate, stack=True):
                    self.index.add(candidate)
                    support = candidate
                    height=cap
                    break
            else:
                break

    def path(self):
        settings = self.settings
        paths = [item.object for item in settings.paths if item.object and item.object.type == 'CURVE']
        if not paths:
            raise ValueError("Select one or more Poly or Bézier curve objects and capture them.")
        routes = [(route, cyclic, route.length - settings.start - settings.end)
                  for obj in paths for route, cyclic in surfaces.curve_routes(obj, self.world.depsgraph)
                  if route.length >= settings.start + settings.end]
        quotas = path_quotas([usable for _, _, usable in routes], settings.count)
        for (route, cyclic, usable), count in zip(routes, quotas):
            wrap = cyclic and settings.start + settings.end < EPSILON
            if settings.path_mode == 'COUNT':
                if count == 0:
                    continue
                if count == 1:
                    distances = (settings.start + usable * 0.5,)
                else:
                    step = usable / (count if wrap else count - 1)
                    distances = (settings.start + index * step for index in range(count))
            else:
                steps = min(8000, floor(usable / settings.path_spacing))
                distances = (settings.start + index * settings.path_spacing for index in range(steps + 1))
            for distance in distances:
                if wrap and distance >= route.length - EPSILON:
                    break
                if len(self.index.items) >= settings.count:
                    return
                point, tangent = route.at(distance)
                normal = UP
                if settings.projection:
                    origin = point + UP * CONTACT_EPS
                    hit = self.world.ray(origin, -UP, settings.projection_range)
                    if hit is None or hit[1].dot(UP) < 0.05:
                        continue
                    point, normal, _ = hit
                asset = self.pick(self.rng,normal=normal)
                if asset is None:
                    continue
                candidate = self.candidate(asset, point, normal, self.rng,
                                           tangent=tangent if settings.tangent else None)
                if self.valid(candidate):
                    self.index.add(candidate)
        if not self.index.items:
            raise ValueError("No placements fit the captured paths. Check step distance, offsets and clearance.")

    def auto(self):
        if self.kind == 'FILL':
            self.fill()
        elif self.kind == 'STACK':
            self.stack()
        elif self.kind == 'PATH':
            self.path()
        else:
            self.replay(self.settings.stamps)
        return self.result


def path_quotas(lengths, count):
    if not lengths:
        return []
    if count <= len(lengths):
        longest = sorted(range(len(lengths)), key=lengths.__getitem__, reverse=True)[:count]
        return [int(index in longest) for index in range(len(lengths))]
    remaining = count - len(lengths)
    total = sum(lengths)
    shares = [remaining * length / total if total > EPSILON else remaining / len(lengths)
              for length in lengths]
    quotas = [1 + floor(share) for share in shares]
    extras = sorted(range(len(lengths)), key=lambda index: shares[index] % 1, reverse=True)
    for index in extras[:count - sum(quotas)]:
        quotas[index] += 1
    return quotas


def sample_vertices(shape):
    vertices = shape.vertices
    stride = max(1, len(vertices) // 420)
    return vertices[::stride]


def seat(candidate, support, offset):
    """Find the highest paired surface contact under a vertical drop."""
    moving = candidate.shape()
    base = support.shape()
    center = candidate.matrix @ candidate.asset.center
    if not all(base.box[0][axis] + CONTACT_EPS < center[axis] < base.box[1][axis] - CONTACT_EPS
               for axis in (0, 1)):
        return False
    jumps = []
    above = base.box[1][2] + CONTACT_EPS * 4
    below = moving.box[0][2] - CONTACT_EPS * 4
    for vertex in sample_vertices(moving):
        point, _, _, _ = base.tree.ray_cast(Vector((vertex.x, vertex.y, above)), -UP)
        if point is not None:
            jumps.append(point.z - vertex.z)
    for vertex in sample_vertices(base):
        point, _, _, _ = moving.tree.ray_cast(Vector((vertex.x, vertex.y, below)), UP)
        if point is not None:
            jumps.append(vertex.z - point.z)
    if not jumps:
        return False
    candidate.lift(max(jumps) + max(offset, 0.0) + CONTACT_EPS * 2)
    return True
