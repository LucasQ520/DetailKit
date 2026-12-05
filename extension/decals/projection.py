# SPDX-License-Identifier: GPL-3.0-or-later
from collections import deque
from dataclasses import dataclass, replace
from math import cos, sin

import bpy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

from ..geometry import EPSILON, frame
from ..placement.spatial import mesh_geometry
from . import materials, model


@dataclass
class Spec:
    width: float
    height: float
    angle: float
    offset: float
    conform: bool
    subdivisions: int
    distance: float
    depth_step: float
    layer: int

    @classmethod
    def read(cls, project, image=None):
        width, height = project.width, project.height
        if project.aspect and image and image.size[0]:
            height = max(.001, width * image.size[1] / image.size[0])
        return cls(width, height, project.angle, project.offset, project.conform, project.subdivisions,
                   project.distance, project.depth_step, project.layer)

    def fit(self, image=None, *, factor=1, angle=None):
        height = self.height
        if image and image.size[0]:
            height = self.width * image.size[1] / image.size[0]
        return replace(self, width=self.width*factor, height=max(.001,height*factor),
                       angle=self.angle if angle is None else angle)

    @property
    def lift(self):
        return self.offset + self.depth_step * self.layer


@dataclass
class Site:
    target: object
    point: object
    normal: object
    horizontal: object


@dataclass
class Patch:
    vertices: list
    uv: list
    faces: list
    coverage: float

    def triangles(self):
        return [tri for a,b,c,d in self.faces for tri in ((a,b,c),(a,c,d))]


class Projector:
    def __init__(self, target, depsgraph):
        mesh = target.evaluated_get(depsgraph)
        vertices, polygons = mesh_geometry(mesh, mesh.matrix_world, orient_closed=True)
        if not polygons:
            raise ValueError("The chosen target has no evaluated mesh faces.")
        self.bvh = BVHTree.FromPolygons(vertices, polygons, all_triangles=True)

    def cast(self, origin, direction, distance=1e6):
        point, normal, _, _ = self.bvh.ray_cast(origin, direction, distance)
        if point is None:
            return None
        return point, normal.normalized()

    def nearest(self, base, normal, distance):
        # Bound the cast to the selected object and look in both directions from the tangent plane.
        matches = []
        epsilon = min(.00002, distance * .02)
        for sign in (1, -1):
            direction = -sign * normal
            start = base + (sign*epsilon) * normal
            remaining = distance + epsilon
            # A thick target can put a back face in front of the matching side.
            for _ in range(8):
                if remaining <= 0:
                    break
                hit = self.cast(start, direction, remaining)
                if not hit:
                    break
                if hit[1].dot(normal) > .28:
                    matches.append(hit)
                    break
                remaining -= (hit[0]-start).length + epsilon
                start = hit[0] + epsilon * direction
        return min(matches, key=lambda hit: (hit[0]-base).length_squared) if matches else None


def basis(site, angle):
    base, across = frame(site.normal, site.horizontal)
    u = cos(angle)*base + sin(angle)*across
    return u, site.normal.cross(u)


def project(site, spec, projector):
    u, v = basis(site, spec.angle)
    steps = spec.subdivisions if spec.conform else min(8, spec.subdivisions)
    columns = steps+1
    target_verts = {}
    uv = {}
    tolerance = max(.0015, spec.offset * .55)
    for j in range(columns):
        for i in range(columns):
            s,t = i/steps,j/steps
            base = site.point + (s-.5)*spec.width*u + (t-.5)*spec.height*v
            hit = projector.nearest(base,site.normal,spec.distance)
            if not hit:
                continue
            point, normal = hit
            if not spec.conform:
                if abs((point-base).dot(site.normal)) > tolerance:
                    continue
                point, normal = base, site.normal
            idx = j*columns+i
            target_verts[idx] = (point+normal*spec.lift, normal)
            uv[idx] = (s,t)
    faces = {}
    for j in range(steps):
        for i in range(steps):
            a=j*columns+i
            face=(a,a+1,a+1+columns,a+columns)
            if not all(k in target_verts for k in face):
                continue
            corners = [target_verts[k] for k in face]
            if any((b[0]-a[0]).length > 2.15 * length or a[1].dot(b[1]) < .48
                   for (a,b),length in zip(zip(corners,corners[1:]+corners[:1]),
                                                 (spec.width/steps,spec.height/steps)*2)):
                continue
            faces[i,j]=face
    if not faces:
        raise ValueError("Projection missed the surface. Reduce size or use Conform and check Projection Distance.")
    mid = (steps-1)*.5
    first = min(faces, key=lambda cell:(cell[0]-mid)**2+(cell[1]-mid)**2)
    if max(abs(component-mid) for component in first) > 1.55:
        raise ValueError("Projection lost contact at the center. Move the cursor or change the projection settings.")
    queue = deque([first])
    kept = {first}
    while queue:
        i,j = queue.popleft()
        for neighbor in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
            if neighbor in faces and neighbor not in kept:
                kept.add(neighbor)
                queue.append(neighbor)
    coverage = len(kept)/(steps*steps)
    if coverage < .18:
        raise ValueError("Too little of the decal fits the target. Reduce its size or move farther from the edge.")
    quads = [faces[key] for key in sorted(kept)]
    used = sorted({index for face in quads for index in face})
    remap = {idx:i for i,idx in enumerate(used)}
    return Patch([target_verts[idx][0] for idx in used], [uv[idx] for idx in used],
                 [tuple(remap[idx] for idx in face) for face in quads], coverage)


def apply(obj, site, spec, patch, material):
    mesh = bpy.data.meshes.new(obj.name + " · Projected Mesh")
    mesh[model.MESH_TAG] = True
    target = site.target
    inverse = target.matrix_world.inverted_safe()
    origin = inverse @ site.point
    mesh.from_pydata([inverse @ vertex-origin for vertex in patch.vertices], [], patch.faces)
    uv_layer = mesh.uv_layers.new(name="Decal UV")
    uv_layer.uv.foreach_set("vector", [coord for loop in mesh.loops for coord in patch.uv[loop.vertex_index]])
    if spec.conform:
        for face in mesh.polygons:
            face.use_smooth = True
    mesh.materials.append(material)
    mesh.update()
    obj.parent = target
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_basis = Matrix.Translation(origin)
    model.own_mesh(obj, mesh)
    settings = obj.detailkit_decal
    model.attach(settings, target, site.point, site.normal, site.horizontal)
    for key in ("width","height","angle","offset","conform","subdivisions","distance","depth_step","layer"):
        setattr(settings.project,key,getattr(spec,key))


def create(context, site, spec, patch, texture, *, aspect=True):
    material = materials.build(texture)
    obj = model.prepare_object(context,site.target,'IMAGE',"Decal · "+texture.image.name)
    try:
        settings = obj.detailkit_decal
        settings.project.aspect = aspect
        materials_copy(texture, settings.texture)
        apply(obj,site,spec,patch,material)
        model.register_object(context.scene,obj)
    except Exception:
        model._remove(obj)
        raise
    return obj


def materials_copy(texture, dest):
    model.clone(texture,dest)
    for name, space in materials.MAPS:
        image = getattr(dest,name)
        if image:
            setattr(dest,name,materials.role_image(image,space))


def resolve(obj, depsgraph):
    settings = obj.detailkit_decal
    target = settings.target
    matrix = target.evaluated_get(depsgraph).matrix_world if target else None
    point, normal, horizontal = model.world_frame(settings,matrix)
    return Site(target,point,normal,horizontal)
