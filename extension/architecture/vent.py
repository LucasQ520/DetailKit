# SPDX-License-Identifier: GPL-3.0-or-later
from math import cos, pi, sin

from mathutils import Vector

from ..geometry import Route, UP
from ..ports import Socket
from .mesh import METAL, IRON, RUBBER, X, Y, Mesh, axes, circle, fan, intervals, opening, palette, profile, route_frames, screws


def socket(key,p,n,w,h,kind,up=UP):
    return Socket(key,'DUCT',kind,p,n,up,w,h)


def sides(settings):
    return 24 if settings.detail=='HIGH' else 12


def flange(mesh,p,tangent,up,w,h,t,kind,s,bolts=True):
    border=max(t*1.9,min(w,h)*.075)
    thick=max(.003,t*.68)
    u,v=axes(tangent,up)
    outer=profile(w+2*border,h+2*border,kind,s)
    inside=profile(w-1.4*t,h-1.4*t,kind,s)
    mesh.sweep(((p-tangent*thick*.5,u,v),(p+tangent*thick*.5,u,v)),outer,inside,1,smooth=kind=='ROUND')
    if bolts:
        if kind=='ROUND':
            anchors=[(.5*(w+border)*cos(i*pi/4),.5*(h+border)*sin(i*pi/4)) for i in range(8)]
        else:
            anchors=[(a*(w+border)*.5,b*(h+border)*.5) for a,b in
                     ((-1,-1),(-1,1),(1,-1),(1,1),(0,-1),(0,1))]
        for x,y in anchors:
            origin=p+u*x+v*y-tangent*thick*.82
            mesh.extrude(origin,tangent,circle(border*.48,sides=6),thick*1.7,0)


def support(mesh,p,axis,up,w,h,reach,thick,ceiling):
    u,v=axes(axis,up)
    width=w+2*thick
    bar=max(thick,.014)
    base=p-v*(h/2+bar*.7)
    mesh.box(base,(width+bar*2,bar,bar),1,u=u,v=axis)
    if ceiling:
        rod=max(.008,bar*.51)
        cap=p+v*(h/2+reach)
        for s in (-1,1):
            a=u*(s*(w/2+bar))
            mesh.bar(base+a,cap+a,rod,0,8)
            mesh.box(cap+a,(bar*3.6,bar*2.65,bar*.77),1,u=u,v=axis)
            mesh.extrude(cap+a-v*bar*.93,v,circle(rod*1.7,sides=6),bar*.34,0)
    else:
        far=base-u*(width/2+reach)
        mesh.box(far,(bar*.75,bar*2.8,bar*5.6),1,u=u,v=axis)
        mesh.bar(far-v*bar*2,base+u*(width*.23),bar*.65,1,8)
        mesh.box((far+base)*.5,((far-base).length,bar,bar),1,u=u,v=axis)
        for z in (-1.85,1.85):
            mesh.extrude(far+v*(z*bar),u,circle(bar*.55,sides=6),bar*.7,0)


def duct(mesh,points,settings,kind,*,suffix=""):
    w=settings.width
    h=w if kind=='ROUND' else settings.height
    t=min(settings.thickness,min(w,h)*.235)
    s=sides(settings)
    sections=list(route_frames(points))
    mesh.sweep(sections,profile(w,h,kind,s),profile(w-2*t,h-2*t,kind,s),smooth=kind=='ROUND',inside=1)
    for idx in (0,-1):
        p,u,v=sections[idx]
        if settings.flanges:
            flange(mesh,p,u.cross(v),v,w,h,t,kind,s,settings.detail=='HIGH')
    route=Route(points)
    if settings.detail=='HIGH' and route.length>1.2:
        for p,axis in intervals(points,1.85,include_ends=False,limit=64):
            flange(mesh,p,axis,UP,w,h,t*.68,kind,s,False)
    if settings.supports:
        for p,axis in intervals(points,settings.spacing,include_ends=False,limit=160):
            if abs(axis.dot(UP))<.5:
                support(mesh,p,axis,UP,w,h,settings.depth,t,settings.ceiling)
    p,u,v=sections[0]
    q,a,b=sections[-1]
    return [socket("IN"+suffix,p,-u.cross(v),w,h,kind,v),
            socket("OUT"+suffix,q,a.cross(b),w,h,kind,b)]


def reshape(mesh,settings,start_kind,end_kind,ratio):
    w,h=settings.width,settings.height
    if start_kind=='ROUND':
        h=w
    end_w=w*ratio
    end_h=end_w if end_kind=='ROUND' else h*ratio
    t=min(settings.thickness,min(w,h,end_w,end_h)*.20)
    l=settings.length
    s=sides(settings)
    direction=UP
    u,v=X,Y
    bands=[(0,w,h,start_kind),(.13*l,w,h,start_kind),(.87*l,end_w,end_h,end_kind),(l,end_w,end_h,end_kind)]
    outside=[profile(x,y,k,s,matched=True) for _,x,y,k in bands]
    inside=[profile(x-2*t,y-2*t,k,s,matched=True) for _,x,y,k in bands]
    sections=[(Vector((0,0,z)),u,v) for z,_,_,_ in bands]
    mesh.sweep(sections,outside,inside,section_profiles=True,inside=1,smooth=False)
    if settings.flanges:
        flange(mesh,Vector((0,0,0)),direction,Y,w,h,t,start_kind,s)
        flange(mesh,Vector((0,0,l)),direction,Y,end_w,end_h,t,end_kind,s)
    return [socket("IN",(0,0,0),-UP,w,h,start_kind,Y),
            socket("OUT",(0,0,l),UP,end_w,end_h,end_kind,Y)]


def vent_face(mesh,settings,key):
    w,h,d=settings.width,settings.height,settings.depth
    t=min(settings.thickness,min(w,h)*.17)
    F=settings.detail=='HIGH'
    b=max(t, min(w,h)*.073)
    mesh.face_frame((0,0,0),w*1.025,h*1.025,max(.003,d*.12),b,1)
    mesh.face_frame((0,0,d*.09),w,h,d*.80,b*.81,0)
    mesh.face_frame((0,0,d*.85),w*1.035,h*1.035,d*.16,b*.94,0)
    if key in {'VENT_GRILLE','VENT_LOUVER'}:
        louver=key=='VENT_LOUVER'
        angle=settings.blade_angle if louver else .31
        open_w,open_h=w-2.1*b,h-2.2*b
        opening(mesh,(0,0,d*.78),open_w,open_h,max(.0019,d*.065),1,settings.blade_count,angle)
        mesh.face_frame((0,0,d*.22),w-2*b,h-2*b,d*.16,b*.38,2)
        if F:
            for x in (-w*.28,w*.28):
                mesh.box((x,0,d*.59),(b*.24,h-2.3*b,d*.16),1)
            for y in (-open_h*.36,open_h*.36):
                mesh.box((0,y,d*.43),(open_w,b*.21,d*.10),1)
            # Inset insect screen and rolled turn-back on each louver.
            fine=max(.0006,min(.0017,t*.10))
            for i in range(1,19):
                xx=open_w*(i/19-.5)
                mesh.bar((xx,-open_h*.5,d*.30),(xx,open_h*.5,d*.30),fine,2,6)
            for i in range(1,11):
                yy=open_h*(i/11-.5)
                mesh.bar((-open_w*.5,yy,d*.30),(open_w*.5,yy,d*.30),fine,2,6)
            if louver:
                for i in range(settings.blade_count):
                    yy=open_h*((i+.5)/settings.blade_count-.5)
                    mesh.box((0,yy,d*.90),(open_w,t*.13,t*.21),1)
        shape='RECT'
    else:
        radius=min(w,h)*.41
        ring=radius*2
        mesh.extrude((0,0,d*.76),UP,circle(ring*1.10,sides=32),d*.10,1,circle(ring*.99,sides=32))
        fan(mesh,(0,0,d*.80),radius,d*.20,settings.blade_count,sides(settings))
        if F:
            for x in (-1,1):
                for y in (-1,1):
                    mesh.box((x*w*.355,y*h*.353,d*.56),(b,b,d*.25),1)
        shape='ROUND'
    if F:
        screws(mesh,w,h,d*1.015,min(.014,b*.54),inset=b*.58)
    metric=(min(w,h)*.80,)*2 if shape=='ROUND' else (w-2*b,h-2*b)
    return [socket("IN",(0,0,0),-UP,*metric,shape,Y)]


def build(c,key,routes=()):
    mesh=Mesh()
    out=[]
    if key in {'RECT_DUCT','ROUND_DUCT'}:
        kind='ROUND' if key=='ROUND_DUCT' else 'RECT'
        for i,points in enumerate(routes):
            out.extend(duct(mesh,points,c,kind,suffix="" if i==0 else "_"+str(i+1)))
    elif key=='DUCT_ELBOW':
        w,h=c.width,c.height
        if c.profile=='ROUND':
            h=w
        r=max(c.radius,max(w,h)*.65)
        lead=max(w*.28,c.length*.15)
        points=[Vector((0,0,0)),Vector((0,0,lead))]
        points.extend(Vector((r-r*cos(theta),0,lead+r*sin(theta)))
                      for theta in (i*pi/2/14 for i in range(1,15)))
        points.append(Vector((r+lead,0,lead+r)))
        out=duct(mesh,points,c,c.profile)
    elif key in {'DUCT_REDUCER','DUCT_TRANSITION'}:
        out=reshape(mesh,c,c.profile if key=='DUCT_REDUCER' else 'RECT',
                    c.profile if key=='DUCT_REDUCER' else 'ROUND',c.reduction)
    elif key=='DUCT_FLANGE':
        w,h=c.width,c.width if c.profile=='ROUND' else c.height
        axis=UP
        t=min(c.thickness,min(w,h)*.19)
        depth=max(t*3,c.length)
        mesh.extrude((0,0,0),axis,profile(w,h,c.profile,sides(c)),depth,0,
                     profile(w-2*t,h-2*t,c.profile,sides(c)),up=Y)
        flange(mesh,Vector((0,0,depth*.50)),axis,Y,w,h,t,c.profile,sides(c))
        out=[socket("IN",(0,0,0),-UP,w,h,c.profile,Y),
             socket("OUT",(0,0,depth),UP,w,h,c.profile,Y)]
    elif key=='DUCT_SUPPORT':
        support(mesh,Vector((0,0,c.height*.5+c.thickness)),X,UP,c.width,c.height,c.depth,c.thickness,c.ceiling)
    else:
        out=vent_face(mesh,c,key)
    return mesh,out,(METAL,IRON,RUBBER),min(c.thickness*.16,.004)
