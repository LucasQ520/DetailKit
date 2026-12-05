# SPDX-License-Identifier: GPL-3.0-or-later
from math import ceil, cos, pi, sin

import bpy
from mathutils import Vector

from .. import rigs
from ..geometry import EPSILON, UP, Route, frame

X=Vector((1,0,0))
Y=Vector((0,1,0))
ORIGIN=Vector((0,0,0))
BOX_FACES=((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
BOX_POINTS=((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
            (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1))
METAL=("Galvanized duct steel",(.33,.38,.39),.76,.39)
IRON=("Dark cast hardware",(.075,.100,.106),.70,.47)
COAT=("Painted equipment",(.49,.54,.51),.26,.45)
CONCRETE=("Channel concrete",(.35,.32,.265),.0,.73)
RAIL=("Safety enamel",(.62,.285,.035),.31,.44)
RUBBER=("Recess and gasket",(.029,.035,.036),.0,.76)


def palette(settings,primary=METAL,secondary=IRON,accent=RUBBER):
    return [override or rigs.material(*default,finish=True)
            for override,default in zip((settings.primary,settings.secondary,settings.accent),
                                        (primary,secondary,accent))]


def rect(w,h):
    return [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]


def circle(w,h=None,sides=24,phase=0):
    h=w if h is None else h
    return [(w*.5*cos(phase+2*pi*i/sides),h*.5*sin(phase+2*pi*i/sides)) for i in range(sides)]


def profile(w,h,kind,sides=24,rounded=.015,matched=False):
    if kind=='ROUND':
        return circle(w,h,sides,pi/4 if matched else 0)
    if matched:
        points=[]
        a,b=w/2,h/2
        for i in range(sides):
            angle=pi/4+2*pi*i/sides
            c,s=cos(angle),sin(angle)
            scale=1/max(abs(c),abs(s))
            points.append((a*c*scale,b*s*scale))
        return points
    r=min(w*.12,h*.12,max(0,rounded))
    if r<.00000001:
        return rect(w,h)
    result=[]
    for bx,by,start in ((w/2-r,h/2-r,0),(-w/2+r,h/2-r,pi/2),
                        (-w/2+r,-h/2+r,pi),(w/2-r,-h/2+r,3*pi/2)):
        for k in range(3):
            theta=start+k*pi/4
            result.append((bx+r*cos(theta),by+r*sin(theta)))
    return result


def axes(axis,up=UP):
    reference=Y if abs(axis.dot(up))>.998 else up
    v,_=frame(axis,reference)
    return v.cross(axis).normalized(),v


def route_frames(points, up=UP):
    before=None
    for i,p in enumerate(points):
        first=(p-points[i-1]).normalized() if i else None
        last=(points[i+1]-p).normalized() if i+1<len(points) else None
        d=(first+last).normalized() if first is not None and last is not None else first if first is not None else last
        if d.length<EPSILON:
            d=last
        u,v=axes(d,before if before is not None else up)
        before=v
        yield p,u,v


def intervals(points,spacing,*,include_ends=True,limit=300):
    route=Route(points)
    count=min(limit,max(1,ceil(route.length/max(.0003,spacing))))
    i=range(count+1) if include_ends else range(count)
    offset=0 if include_ends else .5
    return [route.at(route.length*(index+offset)/count) for index in i]


class Mesh:
    def __init__(self):
        self.vertices=[]
        self.faces=[]
        self.roles=[]
        self.smooth=[]
        self.welded={}

    def loop(self, points, weld=False):
        ids=[]
        for p in points:
            if weld:
                key=tuple(round(x,7) for x in p)
                if key in self.welded:
                    ids.append(self.welded[key])
                    continue
                self.welded[key]=len(self.vertices)
            ids.append(len(self.vertices))
            self.vertices.append(tuple(p))
        return ids

    def face(self, indices, role=0,smooth=False):
        self.faces.append(tuple(indices))
        self.roles.append(role)
        self.smooth.append(smooth)

    def bridge(self,a,b,role=0,smooth=False):
        for i,x in enumerate(a):
            j=(i+1)%len(a)
            self.face((x,a[j],b[j],b[i]),role,smooth)

    def ring(self,p,u,v,outline,weld=False):
        return self.loop((p+u*x+v*y for x,y in outline),weld)

    def box(self,p,size,role=0,u=X,v=Y):
        p=Vector(p)
        z=u.cross(v)
        u,v,z=u.normalized(),v.normalized(),z.normalized()
        a,b,c=(d/2 for d in size)
        indices=self.loop(p+u*(x*a)+v*(y*b)+z*(zz*c) for x,y,zz in BOX_POINTS)
        for face in BOX_FACES:
            self.face([indices[i] for i in face],role)

    def sweep(self,sections,outer,inner=None,role=0,inside=None,smooth=False,section_profiles=False):
        sections=list(sections)
        outside=[self.ring(p,u,v,outer[i] if section_profiles else outer)
                 for i,(p,u,v) in enumerate(sections)]
        for a,b in zip(outside,outside[1:]):
            self.bridge(a,b,role,smooth)
        if inner is None:
            self.face(reversed(outside[0]),role)
            self.face(outside[-1],role)
        else:
            inside=role if inside is None else inside
            interior=[self.ring(p,u,v,inner[i] if section_profiles else inner)
                      for i,(p,u,v) in enumerate(sections)]
            for a,b in zip(interior,interior[1:]):
                self.bridge(b,a,inside,smooth)
            self.bridge(interior[0],outside[0],role)
            self.bridge(outside[-1],interior[-1],role)

    def extrude(self,p,axis,outline,depth,role=0,inner=None,smooth=False,up=UP):
        p=Vector(p)
        axis=Vector(axis).normalized()
        u,v=axes(axis,up)
        self.sweep(((p,u,v),(p+axis*depth,u,v)),outline,inner,role,smooth=smooth)

    def bar(self,a,b,diameter,role=0,sides=14):
        a,b=Vector(a),Vector(b)
        delta=b-a
        if delta.length>EPSILON:
            self.extrude(a,delta,circle(diameter,sides=sides),delta.length,role,smooth=sides>8)

    def plate(self,p,w,h,z=.02,role=0):
        self.extrude(p,UP,rect(w,h),z,role)

    def face_frame(self,p,w,h,depth,border,role=0,rounded=.012):
        p=Vector(p)
        b=min(border,.22*min(w,h))
        outer=profile(w,h,'RECT',rounded=rounded)
        inner=profile(w-2*b,h-2*b,'RECT',rounded=rounded*.72)
        self.extrude(p,UP,outer,depth,role,inner)

    def mesh(self,name,mats):
        result=bpy.data.meshes.new(name)
        result.from_pydata(self.vertices,[],self.faces)
        for material in mats:
            result.materials.append(material)
        result.polygons.foreach_set("material_index",self.roles)
        result.polygons.foreach_set("use_smooth",self.smooth)
        result.update()
        return result

    def triangles(self):
        return [(f[0],f[i],f[i+1]) for f in self.faces for i in range(1,len(f)-1)]


def trim_modifier(obj,width,high=True):
    name="DetailKit · Edge finish"
    bevel=obj.modifiers.get(name)
    if not high or width<=.0001:
        if bevel:
            obj.modifiers.remove(bevel)
        return
    bevel=bevel or obj.modifiers.new(name,'BEVEL')
    bevel.width=width
    bevel.segments=2
    bevel.limit_method='ANGLE'
    bevel.angle_limit=.53
    bevel.harden_normals=True


def ring_on_face(mesh,p,w,inner,depth,role=1,sides=28):
    mesh.extrude(p,UP,circle(w,sides=sides),depth,role,circle(inner,sides=sides),smooth=True)


def screws(mesh,w,h,z,diameter,role=1,inset=None):
    pad=inset if inset is not None else diameter*1.65
    for x in (-w/2+pad,w/2-pad):
        for y in (-h/2+pad,h/2-pad):
            mesh.extrude((x,y,z),UP,circle(diameter,sides=8),diameter*.16,role)
            mesh.box((x,y,z+diameter*.16), (diameter*.53,diameter*.11,diameter*.018),2)


def opening(mesh,center,w,h,depth,role=1,count=7,angle=.42):
    x,y,z=center
    if count<1:
        return
    cell=h/count
    tilt=Vector((0,cos(angle),sin(angle)))
    for row in range(count):
        yy=y-h/2+(row+.5)*cell
        mesh.box((x,yy,z),(w,cell*.84,depth),role,v=tilt)


def fan(mesh,center,radius,depth,count=7,sides=24):
    x,y,z=center
    for i in range(count):
        theta=2*pi*i/count
        blade=[(.18,-.09),(.60,-.16),(.90,-.05),(.96,.115),(.64,.22),(.22,.13)]
        r=Vector((cos(theta),sin(theta),0))
        t=UP.cross(r)
        mesh.sweep(((Vector((x,y,z)),r,t),(Vector((x,y,z+depth*.42)),r,t)),
                   [(p*radius,q*radius) for p,q in blade],role=1)
    mesh.extrude((x,y,z),UP,circle(radius*.43,sides=sides),depth*.79,1,smooth=True)
    ring_on_face(mesh,(x,y,z+depth),radius*2,radius*1.85,depth*.22,0,sides)
    for scale in (.33,.58,.82):
        ring_on_face(mesh,(x,y,z+depth*.94),radius*2*scale,radius*2*scale-depth*.25,depth*.16,0,sides)
    for axis in (X,Y):
        p=Vector((x,y,z+depth*1.04))
        mesh.bar(p-axis*radius*.93,p+axis*radius*.93,max(.001,depth*.14),0,sides=8)
