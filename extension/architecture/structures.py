# SPDX-License-Identifier: GPL-3.0-or-later
from math import ceil

from mathutils import Vector

from ..geometry import Route, UP
from .mesh import IRON, METAL, RAIL, X, Y, Mesh, circle, intervals, rect, route_frames, screws


def plate(mesh,p,w,t,sides=6):
    p=Vector(p)
    mesh.plate(p,w,w,max(.006,t*.22),1)
    for x in (-w*.34,w*.34):
        for y in (-w*.34,w*.34):
            mesh.extrude(p+Vector((x,y,t*.18)),UP,circle(t*.32,sides=sides),t*.14,0)


def stations(route,spacing,end_posts):
    hard=[0.0]
    for i in range(1,len(route.points)-1):
        a,b,c=route.points[i-1:i+2]
        old=(b-a).normalized()
        new=(c-b).normalized()
        if old.dot(new)<.965 and route.distances[i]-hard[-1]>=spacing*.42:
            hard.append(route.distances[i])
    hard.append(route.length)
    result=[0.0] if end_posts else []
    for a,b in zip(hard,hard[1:]):
        count=max(1,min(250,ceil((b-a)/max(spacing,.02))))
        result.extend(a+(b-a)*j/count for j in range(1,count))
        if b<route.length or end_posts:
            result.append(b)
    if not result:
        result.append(route.length*.5)
    return result


def rails(mesh,c,key,routes):
    t=min(c.thickness,c.height*.16,c.spacing*.25)
    n=20 if c.detail=='HIGH' else 10
    for points in routes:
        route=Route(points)
        rounded=key!='FENCE'
        post_times=stations(route,c.spacing,c.end_posts)
        contacts=[]
        for s in post_times:
            p,direction=route.at(s)
            if any((p.xy-q.xy).length<t*.65 for q in contacts):
                continue
            contacts.append(p)
            mesh.bar(p,p+UP*(c.height-t*.16),t,0,n)
            if c.detail=="HIGH" and key!="FENCE":
                mesh.extrude(p+UP*(t*.12),UP,circle(t*1.18,sides=n),t*.22,1,
                             circle(t*.93,sides=n),up=Y)
            if c.plates:
                plate(mesh,p,max(c.width,t*1.85),t)
        for i in range(c.rail_count):
            height=c.height*(1-i*.78/c.rail_count)
            top=[p+UP*height for p in points]
            outline=circle(t*(.94 if i==0 else .71),sides=n) if rounded else rect(t,t*.78)
            mesh.sweep(route_frames(top),outline,role=0,smooth=rounded)
        if key=='FENCE':
            distance=max(c.bar_spacing,t*1.58)
            for i in range(1,min(600,int(route.length/distance)+1)):
                s=i*distance
                if s>=route.length-t:
                    break
                p,_=route.at(s)
                if any((p.xy-q.xy).length<t*.83 for q in contacts):
                    continue
                mesh.bar(p+UP*(c.height*.13),p+UP*(c.height*.983),t*.48,1,8)


def wall_bracket(mesh,center,w,h,d,t):
    x,y,z=center
    width=max(w,t*2)
    mesh.box((x,y,z+t*.22),(width,h,t*.44),1)
    for sy in (-1,1):
        mesh.extrude((x,y+sy*h*.32,z+t*.45),UP,circle(t*.85,sides=6),t*.31,0)
    mesh.box((x,y+h*.25,z+d*.49),(t*.74,t*.86,d),0)
    mesh.bar((x,y-h*.36,z+t*.43),(x,y+h*.20,z+d*.90),t*.55,1,8)
    mesh.box((x,y+h*.25,z+d*.95),(width*.72,t*1.7,t*.58),0)
    for side in (-1,1):
        mesh.box((x+side*t*.24,y+h*.22,z+d*.36),(t*.21,t*.88,d*.48),1)


def ladder(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,min(c.thickness,c.width*.17)
    n=16 if c.detail=='HIGH' else 10
    for x in (-w/2,w/2):
        mesh.bar((x,-h/2,d),(x,h/2,d),t,0,n)
        if c.supports:
            for y in (-h*.43,0,h*.43):
                wall_bracket(mesh,(x,y,0),t*2.15,t*3.2,d,t*.62)
    length=h*.88
    steps=max(2,min(120,round(length/max(c.spacing,t*1.8))))
    for i in range(steps+1):
        y=-length*.5+i*length/steps
        mesh.bar((-w/2,y,d),(w/2,y,d),t*.71,1,n)
        if c.detail=='HIGH':
            for x in (-w*.27,w*.27):
                mesh.box((x,y,d+t*.31),(t*2.0,t*.18,t*.11),1)


def security(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,min(c.thickness,c.width*.16,c.height*.16)
    mesh.face_frame((0,0,d),w,h,t*1.13,t*1.07,0,rounded=t*.46)
    for x in (-w*.42,w*.42):
        for y in (-h*.417,h*.417):
            if c.plates:
                mesh.plate((x,y,0),t*3.1,t*3.1,t*.27,1)
                mesh.extrude((x,y,0),UP,circle(t*.93,sides=8),d,1)
    count=max(1,min(100,round((w-2*t)/max(c.bar_spacing,t*2))))
    for j in range(count):
        x=(j-(count-1)/2)*(w-2*t)/count
        mesh.bar((x,-h/2+t*.7,d+t*.64),(x,h/2-t*.7,d+t*.64),t*.75,0,10)
    for i in range(c.rail_count-1):
        y=-h*.32+(i+1)*h*.64/c.rail_count
        mesh.box((0,y,d+t*.64),(w-2*t,t*.79,t*.76),1)


def build(c,key,routes=()):
    mesh=Mesh()
    palette=(METAL,IRON,RAIL)
    if key in {'HANDRAIL','SAFETY_RAIL','FENCE'}:
        rails(mesh,c,key,routes)
        if key=='SAFETY_RAIL':
            palette=(RAIL,IRON,METAL)
    elif key=='WALL_LADDER':
        ladder(mesh,c)
    elif key=='WINDOW_BARS':
        security(mesh,c)
        palette=(IRON,METAL,RAIL)
    else:
        wall_bracket(mesh,(0,0,0),c.width,c.height,c.depth,c.thickness)
    return mesh,[],palette,min(.003,c.thickness*.105)
