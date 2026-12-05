# SPDX-License-Identifier: GPL-3.0-or-later
"""Stable named connection points and explicit, target-relative attachment updates."""
from contextlib import contextmanager
from dataclasses import dataclass

import bpy
import gpu
from bpy.props import (BoolProperty, CollectionProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy.types import Object, PropertyGroup, Scene
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

from .geometry import frame

TINT=(.29,.92,.77,1)
HOVER=(1,.78,.23,1)
UP=Vector((0,0,1))


@dataclass(frozen=True)
class Socket:
    key: str
    family: str
    profile: str
    point: object
    normal: object
    up: object
    width: float
    height: float


@dataclass(frozen=True)
class Match:
    owner: object
    socket: Socket


class DKP_Port(PropertyGroup):
    key: StringProperty()
    family: StringProperty()
    profile: StringProperty()
    point: FloatVectorProperty(size=3,subtype='TRANSLATION')
    normal: FloatVectorProperty(size=3,default=(0,0,1))
    up: FloatVectorProperty(size=3,default=(0,1,0))
    width: FloatProperty(min=0)
    height: FloatProperty(min=0)


class DKP_Binding(PropertyGroup):
    owner: PointerProperty(type=Object)
    owner_name: StringProperty()
    key: StringProperty()
    own_key: StringProperty()
    index: IntProperty(default=-1,min=-1)


def socket(row):
    return Socket(row.key,row.family,row.profile,Vector(row.point),Vector(row.normal),
                  Vector(row.up),row.width,row.height)


def update(owner,points):
    refs=owner.detailkit_ports
    refs.clear()
    for info in points:
        item=refs.add()
        for name in ("key","family","profile","point","normal","up","width","height"):
            setattr(item,name,getattr(info,name))


def get(owner,key):
    if owner is None:
        return None
    item=next((p for p in owner.detailkit_ports if p.key==key),None)
    return socket(item) if item else None


def world(match):
    owner,s=match.owner,match.socket
    transform=owner.matrix_world
    linear=transform.to_3x3()
    normal=(linear.inverted_safe().transposed()@Vector(s.normal)).normalized()
    raw_up=linear@Vector(s.up)
    up,_=frame(normal,raw_up)
    local_up,local_across=frame(Vector(s.normal),Vector(s.up))
    return Socket(s.key,s.family,s.profile,transform@Vector(s.point),normal,up,
                  s.width*(linear@local_across).length,s.height*(linear@local_up).length)


def compatible(socket,family,profile,width=0,height=0):
    if socket.family!=family or socket.profile!=profile:
        return False
    return all(not nominal or not actual or abs(nominal-actual)<=max(.0015,.13*max(nominal,actual))
               for nominal,actual in ((width,socket.width),(height,socket.height)))


def candidates(context,family,profile,width=0,height=0,exclude=None):
    matches=[]
    for owner in context.scene.objects:
        if owner==exclude or not owner.detailkit_ports or not owner.visible_get(view_layer=context.view_layer):
            continue
        for p in owner.detailkit_ports:
            match=Match(owner,socket(p))
            if compatible(world(match),family,profile,width,height):
                matches.append(match)
    return matches


def nearest(matches,region,rv,mouse):
    found=None
    maximum=20.0
    for match in matches:
        point=location_3d_to_region_2d(region,rv,world(match).point)
        if point is not None:
            pixels=(point-Vector(mouse)).length
            if pixels<maximum:
                found,maximum=match,pixels
    return found


def draw(matches,hover=None):
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.bind()
    lines=[]
    points=[]
    for match in matches:
        s=world(match)
        points.append(s.point)
        lines.extend((s.point,s.point+s.normal*max(.04,min(.19,s.width*.42))))
    if not points:
        return
    shader.uniform_float("color",TINT)
    batch_for_shader(shader,'LINES',{"pos":lines}).draw(shader)
    gpu.state.point_size_set(9)
    try:
        batch_for_shader(shader,'POINTS',{"pos":points}).draw(shader)
        if hover:
            shader.uniform_float("color",HOVER)
            gpu.state.point_size_set(15)
            batch_for_shader(shader,'POINTS',{"pos":[world(hover).point]}).draw(shader)
    finally:
        gpu.state.point_size_set(1)


def bind(obj,index,match,own_key=""):
    if match is None:
        return
    bindings=obj.detailkit_port_bindings
    for i in range(len(bindings)-1,-1,-1):
        if bindings[i].index==index:
            bindings.remove(i)
    row=bindings.add()
    row.index,row.owner,row.owner_name,row.key,row.own_key=index,match.owner,match.owner.name,match.socket.key,own_key


def resolve(row,config):
    target=get(row.owner,row.key)
    if target is None:
        return None
    result=world(Match(row.owner,target))
    return result if compatible(result,*config) else None


def translate_control(point,wanted):
    if len(point.co)==4:
        point.co=(*wanted,point.co.w)
    else:
        delta=wanted-point.co
        point.co=wanted
        if point.handle_left_type in {'FREE','ALIGNED'}:
            point.handle_left+=delta
        if point.handle_right_type in {'FREE','ALIGNED'}:
            point.handle_right+=delta


@contextmanager
def rebase(obj,config):
    """Refresh only the selected path and restore its previous controls if the build fails."""
    changes=[]
    issues=[]
    curve=obj.data
    if curve.splines:
        spline=curve.splines[0]
        controls=spline.bezier_points if spline.type=='BEZIER' else spline.points
        inverse=obj.matrix_world.inverted_safe()
        for row in obj.detailkit_port_bindings:
            if row.index<0:
                continue
            target=resolve(row,config)
            if target is None or row.index>=len(controls):
                issues.append(row.owner_name+" / "+row.key)
                continue
            point=controls[row.index]
            changes.append((point,point.co.xyz.copy()))
            translate_control(point,inverse@target.point)
    try:
        yield issues
    except Exception:
        for point,old in changes:
            translate_control(point,old)
        raise


def guide(obj,index,config):
    for row in obj.detailkit_port_bindings:
        if row.index==index:
            joined=resolve(row,config)
            if joined:
                return (obj.matrix_world.inverted_safe().to_3x3()@joined.normal).normalized()
    return None


def frame_matrix(normal,up):
    v,_=frame(normal,up)
    u=v.cross(normal).normalized()
    return Matrix((u,v,normal)).transposed().to_4x4()


def fit_matrix(source,target,scale=None):
    native=frame_matrix(Vector(source.normal),Vector(source.up))
    desired=frame_matrix(-Vector(target.normal),Vector(target.up))
    scaling=Matrix.Diagonal((*scale,1)) if scale is not None else Matrix.Identity(4)
    return (Matrix.Translation(Vector(target.point))@desired@native.inverted()@scaling
            @Matrix.Translation(-Vector(source.point)))


def publish_legacy(obj,kind,diameter):
    points=[]
    profile='ROUND' if kind=='PIPE' else 'CABLE'
    for i,spline in enumerate(obj.data.splines):
        if spline.use_cyclic_u:
            continue
        controls=spline.bezier_points if spline.type=='BEZIER' else spline.points
        if len(controls)<2:
            continue
        a,b=controls[0].co.xyz,controls[-1].co.xyz
        da=(a-controls[1].co.xyz).normalized()
        db=(b-controls[-2].co.xyz).normalized()
        suffix="" if i==0 else "_"+str(i+1)
        if da.length>0 and db.length>0:
            points.extend((Socket("IN"+suffix,kind,profile,a,da,UP,diameter,diameter),
                           Socket("OUT"+suffix,kind,profile,b,db,UP,diameter,diameter)))
    update(obj,points)


def register():
    bpy.utils.register_class(DKP_Port)
    bpy.utils.register_class(DKP_Binding)
    Object.detailkit_ports=CollectionProperty(type=DKP_Port)
    Object.detailkit_port_bindings=CollectionProperty(type=DKP_Binding)
    Scene.detailkit_snap_ports=BoolProperty(name="Snap to Compatible Ports",default=False,
                                           description="Show and snap to compatible visible connection points")


def unregister():
    del Scene.detailkit_snap_ports
    del Object.detailkit_port_bindings
    del Object.detailkit_ports
    bpy.utils.unregister_class(DKP_Binding)
    bpy.utils.unregister_class(DKP_Port)
