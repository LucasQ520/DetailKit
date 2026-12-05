# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture and resolve zones on live Blender geometry."""
from dataclasses import dataclass

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from . import model
from ..geometry import EPSILON, UP, frame
from ..placement import surfaces
from ..placement.spatial import bounds, corners, mesh_geometry

IDENTITY=Matrix.Identity(4)
HORIZONTAL={"GROUND","TABLE","SHELF"}


@dataclass
class Zone:
    row: object
    target: object = None
    patches: tuple = ()
    routes: tuple = ()
    volume: object = None
    anchor: object = None
    guide: object = None


@dataclass
class Volume:
    center: Vector
    extents: Vector
    axes: tuple
    corners: list
    edges: tuple
    box: tuple

    @classmethod
    def make(cls, matrix, size):
        extents=Vector(size)*.5
        center=matrix.translation.copy()
        edges=tuple(matrix.to_3x3() @ Vector(axis) for axis in ((1,0,0),(0,1,0),(0,0,1)))
        points=[matrix @ point for point in corners((-extents,extents))]
        return cls(center,extents,tuple(axis.normalized() for axis in edges),points,edges,bounds(points))

    def contains(self, point, pad=.002):
        # Full affine inverse also handles transformed and nonuniformly scaled targets.
        inverse=Matrix(self.edges).transposed().inverted_safe()
        delta=inverse @ (point-self.center)
        return all(abs(delta[i]) <= self.extents[i]+pad for i in range(3))


def signature(face):
    return ",".join(str(index) for index in sorted(face.vertices))


def facing(context,target):
    matrix=target.matrix_world
    region=getattr(context.space_data,"region_3d",None)
    if region:
        world=region.view_rotation @ Vector((0,0,1))
    else:
        world=context.scene.cursor.location-matrix.translation
    if world.length<EPSILON:
        world=Vector((0,-1,0))
    return (matrix.to_3x3().transposed() @ world.normalized()).normalized()


def capture(context,kind,method,*,name="",size=(2,1,1),attach=False,suggest=False,tag="",target=None):
    state=model.initialize(model.settings(context.scene))
    obj=target or context.object
    label=model.ZONE_TYPES[kind]
    if method=="FACES":
        if not obj or context.mode!="EDIT_MESH":
            raise ValueError("Select faces on the active mesh in Edit Mode.")
        edit=bmesh.from_edit_mesh(obj.data)
        edit.verts.index_update()
        edit.faces.index_update()
        selected=[(face.index,",".join(str(v.index) for v in sorted(face.verts,key=lambda item:item.index))) for face in edit.faces if face.select]
        if not selected:
            raise ValueError("Select at least one face first.")
        item=model.add_zone(state,kind,method,name or f"{obj.name} · {label}")
        item.target=obj
        item.topology=len(edit.verts)
        item.size=size
        for index, vertices in selected:
            face=item.faces.add()
            face.index,face.vertices=index,vertices
    elif method in {"OBJECT","CURVE"}:
        expected="CURVE" if method=="CURVE" else "MESH"
        if not obj or obj.type!=expected or not obj.select_get():
            raise ValueError("Select an editable curve." if expected=="CURVE" else "Select a mesh as the zone target.")
        if kind=="EXCLUDE" and method=="CURVE":
            raise ValueError("Use bounding regions or a mesh object for an exclusion.")
        item=model.add_zone(state,kind,method,name or f"{obj.name} · {label}")
        item.target=obj
        if expected=="MESH":
            item.facing=facing(context,obj)
            if kind=="CORNER":
                item.center=obj.matrix_world.inverted_safe() @ context.scene.cursor.location
        elif kind in {"EDGE","CORNER","UTILITY","GROUND"}:
            # A route is sufficient for route generators. An active supporting mesh can be assigned afterward.
            item.expected_support=False
    else:
        item=model.add_zone(state,kind,method,name or f"{label} · {len(state.zones)+1}")
        item.size=size
        cursor=context.scene.cursor.matrix.copy()
        if method=="MARKER":
            marker=bpy.data.objects.new(item.name,None)
            context.scene.collection.objects.link(marker)
            marker.empty_display_type='SPHERE'
            marker.empty_display_size=.11
            marker.show_in_front=True
            marker.hide_render=True
            marker.matrix_world=cursor
            item.marker=marker
            if attach and obj:
                marker.parent=obj
                marker.matrix_world=cursor
        else:
            item.target=obj if attach else None
            item.relative=bool(item.target)
            origin=item.target.matrix_world.inverted_safe() @ cursor if item.relative else cursor
            item.center,item.rotation=origin.translation,origin.to_euler()
        if obj and obj.type=="MESH" and kind!="EXCLUDE":
            item.support=obj
            item.expected_support=True
            item.facing=facing(context,obj)
    item.tag, item.suggested, item.enabled=tag,suggest,not suggest
    return item


def compatible(kind,normal):
    z=normal.z
    if kind in HORIZONTAL:
        return z>.60
    if kind=="CEILING":
        return z<-.60
    if kind=="WALL":
        return abs(z)<.45
    return True


def target_patches(obj,depsgraph,kind,face_ids=None,facing_axis=None):
    evaluated=obj.evaluated_get(depsgraph)
    matrix=evaluated.matrix_world
    verts,tris=mesh_geometry(obj if face_ids is not None else evaluated,matrix,face_ids,orient_closed=True)
    patches=[p for p in surfaces.patches_from_geometry(verts,tris,manual=True)
             if face_ids is not None or compatible(kind,p.normal)]
    if face_ids is None and patches and kind in {"WALL","UTILITY","EDGE","CORNER"} and facing_axis is not None:
        normal=(matrix.to_3x3().inverted_safe().transposed() @ Vector(facing_axis)).normalized()
        cutoff=max(p.normal.dot(normal) for p in patches)-.16
        patches=[p for p in patches if p.normal.dot(normal)>=cutoff]
    return tuple(sorted(patches,key=lambda p:(-p.area,tuple(p.origin))))


def volume_matrix(zone,depsgraph):
    if zone.binding=="MARKER":
        if not zone.marker:
            raise ValueError("Zone marker was deleted.")
        return zone.marker.evaluated_get(depsgraph).matrix_world.copy()
    transform=Euler(zone.rotation).to_matrix().to_4x4()
    transform.translation=zone.center
    if zone.relative:
        if not zone.target:
            raise ValueError("The zone’s anchor object was deleted.")
        return zone.target.evaluated_get(depsgraph).matrix_world @ transform
    return transform


def object_volume(obj,depsgraph):
    evaluated=obj.evaluated_get(depsgraph)
    low,high=bounds(evaluated.bound_box)
    size=Vector(high)-Vector(low)
    matrix=evaluated.matrix_world @ Matrix.Translation((Vector(low)+Vector(high))*.5)
    return Volume.make(matrix,[max(.006,axis) for axis in size])


def resolve(row,depsgraph):
    method,kind=row.binding,row.kind
    if method in {"BOUNDS","MARKER"}:
        matrix=volume_matrix(row,depsgraph)
        volume=Volume.make(matrix,row.size)
        if kind=="EXCLUDE":
            return Zone(row,volume=volume)
        target=row.support
        if not target or target.type!="MESH":
            if row.expected_support:
                raise ValueError("The supporting mesh was deleted.")
            raise ValueError("Assign a supporting mesh to this zone.")
        patches=target_patches(target,depsgraph,kind,facing_axis=row.facing)
        return Zone(row,target,patches,volume=volume,anchor=matrix.translation.copy())
    if not row.target:
        raise ValueError("The referenced object was deleted.")
    target=row.target
    if method=="CURVE":
        routes=tuple(route for route,cyclic in surfaces.curve_routes(target,depsgraph) if not cyclic)
        if not routes:
            raise ValueError("The zone needs an open Bézier or Poly curve.")
        support=row.support if row.support and row.support.type=="MESH" else None
        if row.expected_support and not support:
            raise ValueError("The supporting mesh was deleted.")
        patches=target_patches(support,depsgraph,kind) if support else ()
        return Zone(row,support,patches,routes)
    if target.type!="MESH":
        raise ValueError("The zone needs a mesh target.")
    if kind=="EXCLUDE" and method!="FACES":
        return Zone(row,volume=object_volume(target,depsgraph))
    indices=None
    if method=="FACES":
        mesh=target.data
        if len(mesh.vertices)!=row.topology:
            raise ValueError("Mesh topology changed. Capture the faces again.")
        indices=set()
        for face in row.faces:
            if face.index>=len(mesh.polygons) or signature(mesh.polygons[face.index])!=face.vertices:
                raise ValueError("A saved face changed. Capture the faces again.")
            indices.add(face.index)
        if kind=="EXCLUDE":
            matrix=target.evaluated_get(depsgraph).matrix_world
            points=[matrix @ mesh.vertices[i].co for face in indices for i in mesh.polygons[face].vertices]
            if not points:
                raise ValueError("This exclusion has no saved faces.")
            low,high=map(Vector,bounds(points))
            return Zone(row,volume=Volume.make(Matrix.Translation((low+high)*.5),
                                              [max(.28,value) for value in high-low]))
    patches=target_patches(target,depsgraph,kind,indices,row.facing)
    matrix=target.evaluated_get(depsgraph).matrix_world
    if method in {"EDGE","CORNER"}:
        if len(target.data.vertices)!=row.topology:
            raise ValueError("Mesh topology changed. Suggest or capture this zone again.")
        a,b=matrix @ Vector(row.first),matrix @ Vector(row.second)
        return Zone(row,target,patches,routes=(surfaces.Route([a,b]),) if (b-a).length>EPSILON else (),
                    anchor=a if method=="CORNER" else None,guide=(a,b))
    if not patches:
        raise ValueError("The zone has no planar support faces of the chosen orientation.")
    if kind=="CORNER" and method=="OBJECT":
        edges=[p.world(point) for p in patches[:3] for edge in p.boundary for point in edge]
        anchor=min(edges,key=lambda point:(point-matrix @ Vector(row.center)).length_squared) if edges else None
        return Zone(row,target,patches,anchor=anchor)
    return Zone(row,target,patches)


def selected_surfaces(context):
    """Capture approved surface roles from explicitly selected geometry."""
    state=model.initialize(model.settings(context.scene))
    dg=context.evaluated_depsgraph_get()
    obj=context.active_object
    if context.mode=="EDIT_MESH" and obj:
        bm=bmesh.from_edit_mesh(obj.data)
        faces=[polygon for polygon in bm.faces if polygon.select and not polygon.hide]
        if not faces:
            raise ValueError("Select one or more faces first.")
        inverse=obj.matrix_world.to_3x3().inverted_safe().transposed()
        normal=(inverse@max(faces,key=lambda polygon:polygon.calc_area()).normal).normalized()
        kind="GROUND" if normal.z>.60 else "CEILING" if normal.z<-.60 else "WALL"
        capture(context,kind,"FACES")
        return 1

    selected=[part for part in context.selected_objects if part.type=="MESH"]
    if not selected:
        raise ValueError("Select a floor, wall, or work surface first.")
    if len(selected)>40:
        raise ValueError("Select up to 40 surfaces at a time.")
    prepared=[]
    bottom=min((item.matrix_world @ Vector(corner)).z for item in selected for corner in item.bound_box)
    for item in selected:
        patches=target_patches(item,dg,"UTILITY")
        horizontal=max((p for p in patches if p.normal.z>.65),key=lambda p:p.area,default=None)
        side=max((p for p in patches if abs(p.normal.z)<.30),key=lambda p:p.area,default=None)
        title=item.name.casefold()
        if horizontal and (not side or horizontal.area>=side.area*.62):
            kind="SHELF" if "shelf" in title or "shelving" in title else (
                "TABLE" if any(word in title for word in ("bench","counter","table","desk"))
                or horizontal.origin.z-bottom>.48 else "GROUND")
            patch=horizontal
        elif side:
            kind,patch="WALL",side
            direction=facing(context,item)
            normal=item.matrix_world.to_3x3().inverted_safe().transposed() @ direction
            opposite=[p for p in patches if abs(p.normal.z)<.30 and p.normal.dot(normal)>.25]
            if opposite:
                patch=max(opposite,key=lambda p:p.area)
        else:
            continue
        prepared.append((item,kind,patch))
    if not prepared:
        raise ValueError("Select a mesh with a usable top or wall face.")
    for item,kind,patch in prepared:
        row=next((entry for entry in state.zones if entry.target==item and entry.kind==kind and
                  entry.binding=="OBJECT"),None)
        if row is None:
            row=model.add_zone(state,kind,"OBJECT",item.name+" · "+model.ZONE_TYPES[kind])
        row.target,row.enabled,row.suggested=item,True,False
        matrix=item.evaluated_get(dg).matrix_world
        row.facing=(matrix.to_3x3().transposed() @ patch.normal).normalized()
    return len(prepared)


def suggestions(context,*,include_edges=True):
    state=model.initialize(model.settings(context.scene))
    dg=context.evaluated_depsgraph_get()
    selected=[obj for obj in context.selected_objects if obj.type=="MESH"]
    if not selected:
        raise ValueError("Select the base meshes to inspect first.")
    output=[]
    for obj in sorted(selected,key=lambda item:item.name_full)[:40]:
        patches=target_patches(obj,dg,"UTILITY")
        up=[p for p in patches if p.normal.z>.65]
        walls=[p for p in patches if abs(p.normal.z)<.30 and p.area>.45]
        direct=facing(context,obj)
        matrix=obj.evaluated_get(dg).matrix_world
        world_direction=(matrix.to_3x3().inverted_safe().transposed() @ direct).normalized()
        wall=max(walls,key=lambda p:p.area*(.50+max(0,p.normal.dot(world_direction))),default=None)
        for kind, patch in (("GROUND",max(up,key=lambda p:p.area,default=None)),("WALL",wall)):
            if not patch or patch.area<.18:
                continue
            if any(row.target==obj and row.binding=="OBJECT" and row.kind==kind and (row.enabled or row.suggested) for row in state.zones):
                continue
            entry=model.add_zone(state,kind,"OBJECT",f"Review · {obj.name} {model.ZONE_TYPES[kind].lower()}")
            entry.target,entry.suggested,entry.enabled=obj,True,False
            entry.facing=(matrix.to_3x3().transposed() @ patch.normal).normalized()
            output.append(entry.uid)
        top=max(up,key=lambda p:p.area,default=None)
        if include_edges and top and top.area>=.3 and top.boundary:
            a,b=max(top.boundary,key=lambda segment:(segment[1]-segment[0]).length)
            inverse=matrix.inverted_safe()
            for kind, second in (("EDGE",b),("CORNER",a)):
                if any(row.target==obj and row.kind==kind and (row.enabled or row.suggested) for row in state.zones):
                    continue
                entry=model.add_zone(state,kind,kind,f"Review · {obj.name} {kind.lower()}")
                entry.target,entry.suggested,entry.enabled=obj,True,False
                entry.topology=len(obj.data.vertices)
                entry.first,entry.second=inverse@top.world(a),inverse@top.world(second)
                entry.facing=(matrix.to_3x3().transposed() @ top.normal).normalized()
                output.append(entry.uid)
    return output

