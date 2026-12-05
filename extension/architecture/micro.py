# SPDX-License-Identifier: GPL-3.0-or-later
from math import cos, floor, pi, sin

from mathutils import Quaternion,Vector

from ..geometry import Route, UP, frame
from .mesh import IRON, METAL, RUBBER, X, Y, Mesh, circle, profile, rect, route_frames


def bolt(mesh,c,key):
    w,d=c.width,c.depth
    n=16 if c.detail=='HIGH' else 10
    if key=='HEX_BOLT':
        across=w*.98
        shank=w*.54
        mesh.extrude((0,0,0),UP,circle(shank,sides=n),d*.74,1,smooth=True)
        levels=((d*.69,across*.92),(d*.76,across),(d*.945,across),(d,across*.85))
        sections=[(Vector((0,0,z)),X,Y) for z,_ in levels]
        mesh.sweep(sections,[circle(dia,sides=6) for _,dia in levels],section_profiles=True)
        if c.detail=='HIGH':
            steps=48
            root=d*.16
            points=[Vector((shank*.498*cos(i*pi/8),shank*.498*sin(i*pi/8),root+i*d*.51/steps))
                    for i in range(steps+1)]
            mesh.sweep(route_frames(points),circle(min(w*.021,d*.037),sides=6),role=1)
    elif key in {'NUT','WASHER'}:
        count=24 if c.detail=='HIGH' else 12
        hexagonal=key=='NUT'
        bore=min(w*.71,max(w*.42,w-c.thickness*(2.1 if hexagonal else 1.8)))
        if hexagonal:
            # Resample each hex edge, using the same index count on the circular bore.
            corners=circle(w,sides=6)
            outer=[tuple(a[k]+(b[k]-a[k])*j/4 for k in range(2))
                   for a,b in zip(corners,corners[1:]+corners[:1]) for j in range(4)]
            count=24
        else:
            outer=circle(w,sides=count)
        inner=circle(bore,sides=count)
        mesh.extrude((0,0,0),UP,outer,d,0,inner,smooth=not hexagonal,up=Y)
    elif key=='SCREW':
        mesh.extrude((0,0,0),UP,circle(w*.57,sides=n),d*.72,1,smooth=True)
        mesh.extrude((0,0,d*.61),UP,circle(w*.91,sides=n),d*.20,0,smooth=True)
        # Two cap sectors leave a physical screwdriver slot.
        radius=w*.5
        angle=pi*.095
        arcs=[[(radius*cos(angle+(pi-2*angle)*i/10),radius*sin(angle+(pi-2*angle)*i/10))
               for i in range(11)]]
        arcs.append([(-x,-y) for x,y in arcs[0]])
        for sector in arcs:
            mesh.extrude((0,0,d*.80),UP,sector,d*.197,0,up=Y)
    else:
        mesh.extrude((0,0,0),UP,circle(w*.55,sides=n),d*.64,1,smooth=True)
        z_levels=((d*.54,w*.91),(d*.67,w),(d*.86,w*.81),(d,w*.33))
        mesh.sweep(((Vector((0,0,z)),X,Y) for z,_ in z_levels),
                   [circle(dia,sides=n) for _,dia in z_levels],role=0,section_profiles=True,smooth=True)


def hinge(mesh,c):
    w,h,d=c.width,c.height,c.depth
    t=min(c.thickness,d*.56)
    for s in (-1,1):
        mesh.box((s*w*.265,0,t*.45),(w*.42,h*.93,t*.9),0)
        for y in (-h*.257,h*.257):
            x=s*w*.322
            mesh.extrude((x,y,t*.9),UP,circle(w*.083,sides=8),t*.38,1)
            mesh.box((x,y,t*1.29),(w*.045,w*.011,t*.05),2)
    for i in range(5):
        a=-h*.46+i*h*.185
        mesh.bar((0,a,d*.62),(0,a+h*.172,d*.62),d,1 if i%2 else 0,16)
    mesh.bar((0,-h*.489,d*.62),(0,h*.49,d*.62),d*.37,1,12)


def weld(mesh,c,routes):
    bead=max(.0008,c.width)
    interval=max(bead*.45,c.spacing*.54)
    for points in routes:
        route=Route(points)
        count=min(500,max(2,int(route.length/interval)))
        step=route.length/count
        for i in range(count):
            point,axis=route.at((i+.5)*step)
            n,_=frame(axis,UP)
            n=Quaternion(axis,c.angle) @ n
            across=n.cross(axis)
            wave=(i%5-2)*.035
            sides=10 if c.detail=='HIGH' else 7
            outer=circle(bead*(.83+wave),bead*.70,sides=sides)
            rise=c.depth*(.84 if c.detail=='HIGH' else .70)
            peak=[(x*.68,y*.61) for x,y in outer]
            mesh.sweep(((point,axis,across),(point+n*rise*.55,axis,across),
                        (point+n*rise-axis*step*.08,axis,across)),
                       [outer,outer,peak],role=i%2,section_profiles=True,smooth=True)


def perforate(mesh,c):
    w,h,d=c.width,c.height,c.depth
    pitch=max(.004,c.spacing,(w*h/1536)**.5)
    nx=max(1,min(75,round(w/pitch)))
    ny=max(1,min(75,round(h/pitch)))
    dx,dy=w/nx,h/ny
    n=12 if c.detail=='HIGH' else 8
    outer=profile(dx,dy,'RECT',n,matched=True)
    hole=circle(min(dx,dy)*.59,sides=n,phase=pi/4)
    boundary={}
    for j in range(ny):
        for i in range(nx):
            p=Vector((-w*.5+(i+.5)*dx,-h*.5+(j+.5)*dy,0))
            outside=mesh.ring(p,X,Y,outer,weld=True)
            inside=mesh.ring(p,X,Y,hole)
            outer_top=mesh.ring(p+UP*d,X,Y,outer,weld=True)
            inner_top=mesh.ring(p+UP*d,X,Y,hole)
            mesh.bridge(inside,outside,1 if c.tool_wall else 0)
            mesh.bridge(outer_top,inner_top,1 if c.tool_wall else 0)
            mesh.bridge(inner_top,inside,1,smooth=True)
            for index in range(n):
                jx=(index+1)%n
                a,b=outside[index],outside[jx]
                key=tuple(sorted((a,b)))
                if key in boundary:
                    del boundary[key]
                else:
                    boundary[key]=(a,b,outer_top[jx],outer_top[index])
    for face in boundary.values():
        mesh.face(face,0)


def hang_tools(mesh,c):
    width,height,depth=c.width,c.height,c.depth
    for y in (-height*.46,height*.46):
        mesh.box((0,y,depth*.65),(width,.035,depth*1.30),1)
        for x in (-width*.44,width*.44):
            mesh.extrude((x,y,depth*1.30),UP,circle(.011,sides=10),.005,0,up=Y)
    for index,(size,turn) in enumerate(((.205,-.12),(.167,.03),(.142,.12),(.186,-.05))):
        x=width*(-.32+index*.151)
        y=height*(.19 if index<3 else .15)
        peg=.012
        face=depth+.029
        mesh.bar((x,y,depth),(x,y,face+.015),peg,0,10)
        mesh.bar((x,y,face+.015),(x,y+.025,face+.015),peg,0,10)
        handle=Vector((sin(turn),-cos(turn),0))
        across=Vector((-handle.y,handle.x,0))
        pivot=Vector((x,y-.004,face))
        ring=size*.128
        thick=.008
        mesh.extrude(pivot,UP,circle(ring*2,sides=24),thick,0,
                     circle(ring*1.24,sides=24,phase=pi/4),up=Y)
        mesh.box(pivot+handle*(size*.50)+UP*(thick*.48),(size*.12,size*.78,thick*.9),0,u=across,v=-handle)
        tip=pivot+handle*size
        jaw=[(-.14,.04),(-.17,.13),(-.12,.23),(-.062,.24),(-.06,.13),
             (.06,.13),(.062,.24),(.12,.23),(.17,.13),(.14,.04),(.075,-.06),(-.075,-.06)]
        profile_points=[(a*size,b*size) for a,b in jaw]
        mesh.sweep(((tip,across,handle),(tip+UP*thick,across,handle)),profile_points)
    for sign in (-1,1):
        x=width*(.29+sign*.088)
        y=-height*.03
        z=depth+.047
        mesh.bar((x,y,depth),(x,y,z),.012,0,10)
        mesh.box((x,y-height*.16,z),(.046,height*.31,.035),2)
        mesh.bar((x,y-height*.35,z),(x,y-height*.47,z),.010,0,12)
    y=height*.31
    mesh.box((width*.28,y,depth+.009),(width*.27,.036,.016),0)
    for index in range(5):
        mesh.box((width*(.18+index*.045),y,depth+.019),(.025,.012,.002),1)


def tread(mesh,c):
    w,h,d=c.width,c.height,c.depth
    mesh.plate((0,0,0),w,h,d,0)
    pitch=max(.009,c.spacing,min(w,h)/51,(w*h/1400)**.5)
    for j in range(-floor(h/pitch/2),floor(h/pitch/2)+1):
        for i in range(-floor(w/pitch/2),floor(w/pitch/2)+1):
            x,y=i*pitch,j*pitch
            if abs(x)+pitch*.32>w/2 or abs(y)+pitch*.32>h/2:
                continue
            direction=(1 if (i+j)%2 else -1)
            u=Vector((.707,.707*direction,0))
            v=UP.cross(u)
            p=Vector((x,y,d*.97))
            lozenge=[(-pitch*.30,0),(-pitch*.192,-pitch*.10),(pitch*.192,-pitch*.10),(pitch*.30,0),
                     (pitch*.192,pitch*.10),(-pitch*.192,pitch*.10)]
            sections=[(p,u,v),(p+UP*min(d*.32,pitch*.04),u,v)]
            mesh.sweep(sections,[lozenge,[(a*.83,b*.75) for a,b in lozenge]],section_profiles=True,role=1)


def build(c,key,routes=()):
    mesh=Mesh()
    if key=='HINGE':
        hinge(mesh,c)
    elif key=='WELD':
        weld(mesh,c,routes)
    elif key=='PERFORATED':
        perforate(mesh,c)
        if c.tool_wall:
            hang_tools(mesh,c)
    elif key=='TREAD':
        tread(mesh,c)
    else:
        bolt(mesh,c,key)
    trim=min(.0012,c.thickness*.065,c.depth*.085)
    board=("Workshop toolboard enamel",(.057,.115,.144),.25,.56)
    return mesh,[],(METAL,board if c.tool_wall else IRON,RUBBER),trim
