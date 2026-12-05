# SPDX-License-Identifier: GPL-3.0-or-later
"""Small geometry adapters used by Environment previews and collision checks."""
from dataclasses import dataclass,field
from hashlib import blake2b
from math import ceil
from random import Random
from types import SimpleNamespace

from mathutils import Matrix, Vector

from .. import ports
from ..architecture import lifecycle, patterns, schema
from ..geometry import UP, frame
from ..placement.spatial import Placement,bounds,corners


X=Vector((1,0,0))
TRIS=((0,1,3),(0,3,2),(4,6,7),(4,7,5),(0,4,5),(0,5,1),
      (2,3,7),(2,7,6),(0,2,6),(0,6,4),(1,5,7),(1,7,3))


@dataclass
class Job:
    kind: str
    name: str
    rule: str
    zone: object
    payload: dict
    occupied: list
    children: list = field(default_factory=list)

    def draw_points(self):
        if "points" in self.payload:
            return self.payload["points"]
        return ()


def random_for(seed,*components):
    token="\x1f".join(str(token) for token in (seed,*components)).encode("utf-8")
    return Random(blake2b(token,digest_size=8).digest())


class Proxy:
    def __init__(self,vertices,triangles=TRIS):
        self.vertices=vertices
        self.triangles=triangles
        self.local_box=bounds(vertices)
        self.corners=corners(self.local_box)
        self.center=(Vector(self.local_box[0])+Vector(self.local_box[1]))*.5


def box(low, high, matrix=None, *, gap=0):
    matrix=matrix if matrix is not None else Matrix.Identity(4)
    source=Proxy(corners((low,high)))
    return Placement(source,matrix,matrix @ source.center,gap)


def config(settings,key,overrides):
    # Reset operator defaults between rules, including settings left by a different component.
    for prop in settings.bl_rna.properties:
        if not prop.is_readonly and settings.is_property_set(prop.identifier):
            settings.property_unset(prop.identifier)
    schema.configure(settings,key)
    for field,value in overrides.items():
        setattr(settings,field,value)
    return settings


def arch_geometry(settings,key,overrides):
    props=config(settings,key,overrides)
    spec=lifecycle.plan(props)
    vertices=[Vector(x) for x in spec.geometry.vertices]
    return Proxy(vertices,spec.geometry.triangles()),spec.sockets


def part(settings,key,options,position,normal,horizontal,angle,*,seated=True,gap=.04):
    mesh,sockets=arch_geometry(settings,key,options)
    transform=patterns.pose(position,normal,horizontal,angle)
    if seated:
        min_vertex=min(vertex.z for vertex in mesh.vertices)
        transform.translation+=normal*(-min_vertex+.0015)
    occupied=Placement(mesh,transform,position,gap)
    return occupied,{socket.key:transform_socket(socket,transform) for socket in sockets}


def transform_socket(socket,matrix):
    return ports.Socket(socket.key,socket.family,socket.profile,matrix @ Vector(socket.point),
                        (matrix.to_3x3() @ Vector(socket.normal)).normalized(),
                        (matrix.to_3x3() @ Vector(socket.up)).normalized(),socket.width,socket.height)


def route_boxes(points,radius,gap=.04,sag=0):
    segments=[]
    lengths=[(b-a).length for a,b in zip(points,points[1:])]
    total=sum(lengths)
    traversed=0
    previous=Vector(points[0])
    for (a,b),length in zip(zip(points,points[1:]),lengths):
        if length<.0005:
            continue
        steps=max(1,min(12,ceil(length/.48))) if sag else 1
        for index in range(1,steps+1):
            fraction=index/steps
            point=a.lerp(b,fraction)
            x=(traversed+length*fraction)/max(total,.001)
            point.z-=sag*4*x*(1-x)
            tangent=(point-previous).normalized()
            u,v=frame(tangent,UP)
            matrix=Matrix((u,v,tangent)).transposed().to_4x4()
            matrix.translation=(point+previous)*.5
            depth=(point-previous).length*.5
            segments.append(box((-radius,-radius,-depth),(radius,radius,depth),matrix,gap=gap))
            previous=point
        traversed+=length
    return segments


def rule_options(key, options):
    if key=="PIPE":
        return {"diameter":.065,"corner_radius":.12,"brackets":False,"connectors":False,"elbows":True,
                "bracket_spacing":.80,"mount_distance":.10,"wall_direction":"PY",**options}
    if key=="CABLE":
        return {"diameter":.024,"sag":.14,"count":1,"spacing":.05,"hardware":True,"layout":"PARALLEL",
                "variation":0,**options}
    return options.copy()


def route_job(key,rule,zone,points,options=None,bindings=(),corner_check=None,name=None):
    settings=rule_options(key,options if options is not None else rule.get("options",{}))
    sag=0
    if key=="PIPE":
        radius=settings["diameter"]*(.84 if settings["connectors"] else .63)
    elif key=="CABLE":
        radius=settings["diameter"]*.60+(settings["count"]-1)*settings["spacing"]*.50
        sag=settings["sag"]*(1+settings["variation"])
    else:
        spec=schema.COMPONENTS[key]
        if key in {"SAFETY_RAIL","HANDRAIL","FENCE"}:
            height=settings.get("height",spec.height)
            radius=max(.045,settings.get("width",spec.width)*.49)
            points=[Vector(p) for p in points]
            # Seat rails on the specified line and reserve the full upright volume.
            upright=[p+UP*(height*.49) for p in points]
            segments=route_boxes(upright,radius,rule.get("spacing",.06))
            for segment in segments:
                # Route-box first axis follows vertical for a horizontal path.
                segment.matrix=segment.matrix @ Matrix.Diagonal((height*.50/radius,1,1,1))
                segment.update_bounds()
            return Job("ROUTE",name or spec.name,rule["id"],zone,
                       {"generator":key,"points":points,"options":settings,"bindings":tuple(bindings)},segments)
        if key=="DRAIN_CHANNEL":
            radius=max(.025,settings.get("width",spec.width)*.53)
            # A shallow surface-seated channel has a rectangular reservation with the full visible width.
            height=settings.get("depth",spec.depth)
            segments=route_boxes([p+UP*.006 for p in points],radius,rule.get("spacing",.06))
            for segment in segments:
                segment.matrix=segment.matrix @ Matrix.Diagonal((max(.025,height*.39)/radius,1,1,1))
                segment.update_bounds()
            return Job("ROUTE",name or spec.name,rule["id"],zone,
                       {"generator":key,"points":points,"options":settings,"bindings":tuple(bindings)},segments)
        width=settings.get("width",spec.width)
        height=settings.get("height",spec.height)
        radius=max(width,height)*.64
    checked=corner_check if corner_check is not None else points
    segments=route_boxes(checked,radius,rule.get("spacing",.06),sag)
    return Job("ROUTE",name or (schema.COMPONENTS[key].name if key in schema.COMPONENTS else
                              {"PIPE":"Service pipe","CABLE":"Utility cables"}[key]),rule["id"],zone,
               {"generator":key,"points":points,"options":settings,"bindings":tuple(bindings)},segments)


def stamp_box(site,width,height,angle,gap):
    from ..decals.projection import basis
    u,v=basis(site,angle)
    matrix=Matrix((u,v,site.normal)).transposed().to_4x4()
    matrix.translation=site.point+site.normal*.005
    return box((-width*.5,-height*.5,-.002),(width*.5,height*.5,.006),matrix,gap=gap)


def prop_settings(state,rule):
    return SimpleNamespace(align=True,offset=rule.get("offset",.00025),rotation=0,
                           orientation=(0,0,0),scale_variation=0)

