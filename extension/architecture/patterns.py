# SPDX-License-Identifier: GPL-3.0-or-later
from math import ceil,cos,sin

from mathutils import Matrix,Vector

from ..geometry import EPSILON, UP, Route, frame
from ..placement import surfaces
from ..placement.spatial import mesh_geometry
from .mesh import X


def pose(point,normal,forward,angle=0):
    normal=normal.normalized()
    x,y=frame(normal,forward)
    u=x*cos(angle)+y*sin(angle)
    v=normal.cross(u)
    matrix=Matrix((u,v,normal)).transposed().to_4x4()
    matrix.translation=point
    return matrix


def segment(route,step):
    count=max(1,min(1500,ceil(route.length/step)))
    return (route.at(route.length*i/count) for i in range(count+1))


def grid(c):
    for j in range(c.rows):
        for i in range(c.columns):
            yield Vector(((i-(c.columns-1)/2)*c.spacing,(j-(c.rows-1)/2)*c.spacing,0)),UP,X


def read_edges(mesh,world,selected):
    normals={}
    for p in mesh.polygons:
        normal=(world.to_3x3().inverted_safe().transposed()@p.normal).normalized()
        for edge in p.edge_keys:
            key=tuple(sorted(edge))
            normals.setdefault(key,Vector())
            normals[key]+=normal
    for e in mesh.edges:
        if e.index not in selected:
            continue
        a,b=(world@mesh.vertices[i].co for i in e.vertices)
        if (b-a).length<EPSILON:
            continue
        normal=normals.get(tuple(sorted(e.vertices)),UP).normalized()
        yield Route([a,b]), normal if normal.length>EPSILON else UP


def from_target(context,c):
    target=c.repeat_target
    mode=c.array_mode
    if not target:
        raise ValueError("Capture the mesh or curve to use for repetition.")
    if mode=='CURVE':
        if target.type!='CURVE':
            raise ValueError("Capture a Poly or Bézier curve for Along Curve.")
        for route,cyclic in surfaces.curve_routes(target,context.evaluated_depsgraph_get()):
            for point,tangent in segment(route,c.spacing):
                yield point,UP,tangent
        return
    if target.type!='MESH':
        raise ValueError("Capture a mesh for boundaries or face repeats.")
    selected={entry.index for entry in c.selection}
    if mode=='EDGES':
        if not selected:
            raise ValueError("Capture selected edges in Mesh Edit Mode.")
        for route,normal in read_edges(target.data,target.matrix_world,selected):
            for p,tangent in segment(route,c.spacing):
                yield p,normal,tangent
        return
    if mode=='FACES' and not selected:
        raise ValueError("Capture selected faces in Mesh Edit Mode.")
    vertices,triangles=mesh_geometry(target,target.matrix_world,selected or None)
    patches=surfaces.patches_from_geometry(vertices,triangles,manual=bool(selected))
    for patch in patches:
        if mode=='FACES':
            for uv in patch.candidates('GRID',c.spacing,0,None,c.maximum):
                if patch.has_point(uv):
                    yield patch.world(uv),patch.normal,patch.u
        else:
            for a,b in patch.boundary:
                if (a-b).length>EPSILON:
                    route=Route([patch.world(a),patch.world(b)])
                    for p,tangent in segment(route,c.spacing):
                        inset=p+patch.normal.cross(tangent)*c.border_inset
                        if patch.has_point(patch.project(inset)):
                            yield inset,patch.normal,tangent


def matrices(context,root,c):
    mode=c.array_mode
    inverse=root.matrix_world.inverted_safe()
    seen=set()
    entries=grid(c) if mode=='GRID' else from_target(context,c)
    for point,normal,direction in entries:
        point=point+normal*c.offset
        key=tuple(round(coord,5) for coord in point)
        if key in seen:
            continue
        seen.add(key)
        matrix=pose(point,normal,direction,c.angle)
        yield matrix if mode=='GRID' else inverse@matrix
        if len(seen)>=c.maximum:
            break
