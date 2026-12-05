# SPDX-License-Identifier: GPL-3.0-or-later
from math import pi,cos,sin

from mathutils import Vector

from ..geometry import Route, UP
from ..ports import Socket
from .mesh import CONCRETE, IRON, METAL, X, Y, Mesh, axes, circle, intervals, profile, rect, route_frames, screws
from . import vent


def grate(mesh,p,across,forward,w,l,d,gap,role=1,high=True):
    n=across.cross(forward)
    bar=min(w*.12,max(.010,d*.49))
    end=min(l*.11,bar*1.1)
    lower=p-n*(d*.5)
    for sign in (-1,1):
        mesh.box(lower+sign*across*(w-bar)*.5,(bar,l,d),role,u=across,v=forward)
        mesh.box(lower+sign*forward*(l-end)*.5,(w-2*bar,end,d),role,u=across,v=forward)
    count=min(160,max(2,round((l-2*end)/max(.009,gap))))
    pitch=(l-2*end)/count
    for i in range(count):
        run=-l*.5+end+(i+.5)*pitch
        mesh.box(lower+forward*run,(w-2*bar,pitch*(.32 if high else .40),d*.83),
                 role,u=across,v=forward)
    if high:
        mesh.box(lower-n*d*.14,(bar*.72,l-2*end,d*.31),role,u=across,v=forward)
        for side in (-1,1):
            # Cast load pads underneath the grate leave the upper channels open.
            contact=lower+side*across*(w-bar)*.42-n*d*.25
            mesh.box(contact,(bar*.72,l*.84,d*.36),role,u=across,v=forward)


def concrete_tile(mesh,p,across,forward,w,l,d,high=True):
    n=across.cross(forward)
    tile=p-n*d*.5
    mesh.box(tile,(w,l,d),0,u=across,v=forward)
    for sign in (-1,1):
        end=p+forward*(sign*l*.31)
        mesh.box(end+n*.001,(w*.35,min(.017,l*.11),.004),1,u=across,v=forward)
    if high:
        for s in (-1,1):
            ledge=p+across*(s*w*.43)-n*.002
            mesh.box(ledge,(w*.037,l*.88,.008),0,u=across,v=forward)


def trench(mesh,points,c,cutter):
    w,d=c.width,c.depth
    t=min(c.thickness,w*.21,d*.34)
    rebates=min(t*.38,d*.14)
    outline=[(-w/2,-d),(w/2,-d),(w/2,0),(w/2-t*.52,0),(w/2-t*.52,-rebates),
             (w/2-t,-rebates),(w/2-t,-d+t),(-w/2+t,-d+t),(-w/2+t,-rebates),
             (-w/2+t*.52,-rebates),(-w/2+t*.52,0),(-w/2,0)]
    sections=list(route_frames(points))
    mesh.sweep(sections,outline)
    cutter.sweep(sections,[(-w*.517,-d-.013),(w*.517,-d-.013),(w*.517,.035),(-w*.517,.035)])
    route=Route(points)
    if c.covers!='OPEN':
        count=max(1,min(250,round(route.length/c.spacing)))
        pitch=route.length/count
        for i in range(count):
            station=(i+.5)*pitch
            p,direction=route.at(station)
            left,ua=route.at(station-pitch*.40)
            right,ub=route.at(station+pitch*.40)
            if ua.dot(ub)<.965:
                continue
            across,up=axes(direction,UP)
            if c.covers=='GRATE':
                grate(mesh,p,-across,direction,w-t*1.10,pitch*.955,max(.015,rebates*1.15),
                      c.bar_spacing,high=c.detail=='HIGH')
            else:
                concrete_tile(mesh,p,-across,direction,w-t*1.1,pitch*.955,max(.023,rebates*1.35),c.detail=='HIGH')
    p,u,v=sections[0]
    q,a,b=sections[-1]
    return [Socket("IN",'DRAIN','CHANNEL',p,-u.cross(v),v,w,d),
            Socket("OUT",'DRAIN','CHANNEL',q,a.cross(b),b,w,d)]


def downspout(mesh,c,routes):
    n=vent.sides(c)
    w=c.width
    h=w if c.profile=='ROUND' else c.height
    t=min(c.thickness,.19*min(w,h))
    out=[]
    for i,points in enumerate(routes):
        sf=list(route_frames(points,Y))
        mesh.sweep(sf,profile(w,h,c.profile,n),profile(w-2*t,h-2*t,c.profile,n),inside=1,smooth=c.profile=='ROUND')
        for p,axis in intervals(points,c.spacing,include_ends=False):
            u,v=axes(axis,Y)
            outside=profile(w*1.16,h*1.16,c.profile,n)
            inside=profile(w*.98,h*.98,c.profile,n)
            mesh.sweep(((p-axis*t*2.4,u,v),(p+axis*t*2.4,u,v)),outside,inside,1)
            if c.supports:
                a=p+v*(h*.53)
                b=p+v*max(h*.65,c.depth)
                mesh.bar(a,b,max(.009,t*3),1,8)
                mesh.box(b,(w*1.16,t*3.4,h*.51),1,u=u,v=v)
                for x in (-.36,.36):
                    mesh.extrude(b+u*(w*x)-v*t*.6,v,circle(max(.004,t*.8),sides=8),t*.55,0,up=axis)
        for j,end in enumerate((sf[0],sf[-1])):
            p,u,v=end
            normal=u.cross(v)*(1 if j else -1)
            suffix="" if i==0 else "_"+str(i+1)
            out.append(Socket(("OUT" if j else "IN")+suffix,'DRAIN',c.profile,p,normal,v,w,h))
    return out


def lids(mesh,c,key,cutter):
    w,h,d=c.width,c.height,c.depth
    floor=key=='FLOOR_DRAIN'
    circle_mode=key in {'MANHOLE','FLOOR_DRAIN'}
    if circle_mode:
        h=w
    kind='ROUND' if circle_mode else 'RECT'
    n=36 if c.detail=='HIGH' else 16
    outline=profile(w,h,kind,n)
    inner=profile(w*.83,h*.83,kind,n)
    mesh.extrude((0,0,-d*.44),UP,outline,d*.44,1,inner,smooth=circle_mode,up=Y)
    mesh.extrude((0,0,-d*.73),UP,profile(.92*w,.92*h,kind,n),d*.28,0,profile(w*.77,h*.77,kind,n),up=Y)
    if floor:
        rad=w*.402
        bar=max(.006,min(c.thickness*.55,w*.091))
        count=max(3,min(13,round(w/c.spacing)))
        for i in range(count):
            y=(i-(count-1)/2)*rad*1.71/count
            width=2*max(.001,rad**2-y*y)**.5
            mesh.box((0,y,-d*.13),(width,bar,d*.29),1)
        mesh.box((0,0,-d*.40),(bar,w*.78,d*.24),1)
    else:
        mesh.extrude((0,0,-d*.31),UP,profile(w*.81,h*.81,kind,n),d*.29,0,smooth=circle_mode,up=Y)
        grid=9 if c.detail=='HIGH' else 5
        for row in range(-grid,grid+1,2):
            y=row*h/(grid*2.75)
            for col in range(-grid,grid+1,2):
                x=col*w/(grid*2.75)
                if circle_mode and (x/(w*.36))**2+(y/(h*.36))**2>1:
                    continue
                mesh.box((x,y,d*.004),(w/grid*.55,h/grid*.27,d*.045),1,
                         u=Vector((.707,.707,0)),v=Vector((-.707,.707,0)))
        for x in (-w*.22,w*.22):
            mesh.box((x,0,d*.015),(w*.088,h*.043,d*.055),2)
        if circle_mode:
            mesh.extrude((0,0,-d*.034),UP,circle(w*.805,sides=n),d*.046,1,
                         circle(w*.771,sides=n),up=Y)
            for side in (-1,1):
                mesh.box((0,side*h*.333,d*.014),(w*.12,h*.030,d*.025),1)
    cutter.extrude((0,0,-d-.035),UP,profile(w*1.018,h*1.018,kind,n),d+.073,up=Y)


def build(c,key,routes=()):
    mesh,cutter=Mesh(),Mesh()
    out=[]
    palette=(CONCRETE,IRON,METAL)
    if key=='DRAIN_CHANNEL':
        for i,points in enumerate(routes):
            entries=trench(mesh,points,c,cutter)
            if i:
                entries=[Socket(item.key+"_"+str(i+1),item.family,item.profile,item.point,
                                item.normal,item.up,item.width,item.height) for item in entries]
            out.extend(entries)
    elif key=='DRAIN_GRATE':
        grate(mesh,Vector((0,0,c.depth)),X,Y,c.width,c.height,c.depth,c.spacing)
    elif key=='DRAIN_COVER':
        concrete_tile(mesh,Vector((0,0,c.depth)),X,Y,c.width,c.height,c.depth,c.detail=='HIGH')
    elif key=='DOWNSPOUT':
        out=downspout(mesh,c,routes)
        palette=(METAL,IRON,CONCRETE)
    else:
        lids(mesh,c,key,cutter)
        palette=(IRON,METAL,CONCRETE)
        if key=='FLOOR_DRAIN':
            out.append(Socket("OUT",'DRAIN','ROUND',(0,0,-c.depth),-UP,Y,c.width*.46,c.width*.46))
    return mesh,out,palette,min(c.thickness*.10,.003),cutter if cutter.faces else None
