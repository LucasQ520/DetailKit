# SPDX-License-Identifier: GPL-3.0-or-later
from mathutils import Vector

from ..geometry import UP
from ..ports import Socket
from .mesh import COAT, IRON, METAL, RUBBER, X, Y, Mesh, circle, fan, opening, profile, ring_on_face, screws

LENS=("Opal light diffuser",(.83,.86,.75),.0,.34)
AC_PAINT=("Outdoor appliance enamel",(.63,.638,.55),.19,.48)
PLASTIC=("Warm off-white faceplate",(.77,.73,.62),.0,.41)
GREEN=("Service panel enamel",(.145,.275,.242),.31,.43)
ENTRY_PORTS=(("RETURN",-.06987,.041*1.28,"PIPE"),
             ("LIQUID",-.13515,.041,"PIPE"),
             ("POWER",.05202,.041*.82,"CABLE"),
             ("DRAIN",-.216,.024,"PIPE"))


def rounded_block(mesh,p,w,h,depth,role=0,radius=.015):
    mesh.extrude(p,UP,profile(w,h,'RECT',rounded=radius),depth,role,up=Y)


def casing(mesh,w,h,d,t,heavy=False):
    lip=max(t,.022*min(w,h))
    grow=1.06 if heavy else 1.025
    rounded_block(mesh,(0,0,0),w*grow,h*grow,max(t,d*.083),1,lip)
    rounded_block(mesh,(0,0,d*.06),w*.986,h*.986,d*.77,0,lip)
    mesh.face_frame((0,0,d*.79),w,h,max(t,d*.095),lip*1.13,1,rounded=lip)
    rounded_block(mesh,(0,0,d*.84),w*.965,h*.964,d*.145,0,lip*.88)
    return lip


def socket(mesh,key,p,normal,diam,depth,family='PIPE'):
    p=Vector(p)
    normal=Vector(normal)
    outer=diam*1.36
    mesh.extrude(p,normal,circle(outer,sides=12),depth*.46,1,circle(diam*.78,sides=12),up=Y)
    mesh.extrude(p+normal*depth*.45,normal,circle(outer*.84,sides=12),depth*.56,0,
                 circle(diam*.74,sides=12),up=Y,smooth=True)
    return Socket(key,family,'ROUND' if family=='PIPE' else 'CABLE',p+normal*depth,normal,
                  Y if abs(normal.dot(UP))>.8 else UP,diam,diam)


def hinges(mesh,x,h,d,diam):
    for y in (-h*.31,h*.31):
        span=h*.12
        for i in (-1,0,1):
            zz=d+(diam*.09 if i else 0)
            lo=y+(i-.46)*span
            hi=y+(i+.46)*span
            mesh.bar((x,lo,zz),(x,hi,zz),diam,1,14)
        mesh.box((x+diam*.28,y,d),(diam*1.08,span*2.72,diam*.27),1)


def junction(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,c.thickness
    lip=casing(mesh,w,h,d,t,c.style=='HEAVY')
    if c.detail=='HIGH':
        screws(mesh,w,h,d*.99,min(.013,w*.054),inset=lip*1.17)
        for x in (-w*.42,w*.42):
            mesh.box((x,-h*.393,d*.992),(w*.077,h*.066,t*.65),1)
            mesh.extrude((x,-h*.393,d+t*.6),UP,circle(min(.008,w*.027),sides=8),t*.32,2)
    if c.meter_face:
        dial=min(w*.68,h*.53)
        face=h*.13
        mesh.extrude((0,face,d*.96),UP,circle(dial*1.15,sides=32),.021,1,
                     circle(dial*.91,sides=32),up=Y,smooth=True)
        mesh.extrude((0,face,d+.015),UP,circle(dial*.92,sides=32),.003,2,up=Y)
        mesh.box((0,face+.013,d+.020),(dial*.64,dial*.26,.003),0)
        for index in range(5):
            x=dial*(index-2)*.105
            mesh.box((x,face+.013,d+.022),(dial*.054,dial*.11,.002),1)
        mesh.box((0,-h*.30,d+t*.45),(w*.61,h*.12,t),2)
        for x in (-w*.22,w*.22):
            mesh.extrude((x,-h*.30,d+t),UP,circle(.009,sides=8),.002,1,up=Y)
    else:
        mesh.box((0,h*.081,d),(w*.28,h*.11,t*.34),1)
    if c.service_entry:
        return [socket(mesh,key,(-w*.497,y+h*.165,d*.38),-X,diameter,diameter*.63,family)
                for key,y,diameter,family in ENTRY_PORTS]
    diameter=min(.037,w*.135,h*.17)
    return [socket(mesh,"LEFT",(-w*.497,0,d*.38),-X,diameter,diameter*.60),
            socket(mesh,"RIGHT",(w*.497,0,d*.38),X,diameter,diameter*.60),
            socket(mesh,"LOWER",(0,-h*.493,d*.38),-Y,diameter,diameter*.56,'CABLE')]


def distribution(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,c.thickness
    lip=casing(mesh,w,h,d,t,c.style=='HEAVY')
    hinges(mesh,-w*.474,h,d*.97,min(.021,w*.055))
    mesh.face_frame((0,h*.105,d*.981),w*.80,h*.58,t*.76,max(lip,w*.043),1)
    rounded_block(mesh,(0,h*.105,d*.989),w*.68,h*.49,t*.71,0,lip*.82)
    x=w*.281
    mesh.box((x,-h*.17,d+t*.62),(w*.108,h*.17,t*1.24),1)
    for y in (-h*.21,-h*.13):
        mesh.box((x,y,d+t*1.50),(w*.075,t*1.5,t*1.65),1)
    mesh.box((x,-h*.17,d+t*2.32),(w*.078,h*.092,t*1.4),0)
    opening(mesh,(0,-h*.324,d*.997),w*.55,h*.101,max(.001,t*.78),1,4,.18)
    if c.detail=='HIGH':
        screws(mesh,w*.965,h*.971,d*.995,min(.016,w*.038),inset=lip*1.17)
        for k in range(3):
            p=(-w*.22+k*w*.148,h*.228,d+t*.75)
            mesh.extrude(p,UP,circle(w*.043,sides=12),t*.46,1)
            mesh.extrude((p[0],p[1],p[2]+t*.46),UP,circle(w*.025,sides=12),t*.26,2)
    if c.detail=='HIGH':
        for i in range(4):
            mesh.box((-w*.18+i*w*.091,h*.17,d+t*.85),(w*.052,h*.071,t*.38),1)
        mesh.box((-w*.135,-h*.168,d+t*.59),(w*.22,h*.064,t*.31),1)
        for y in (-h*.16,-h*.18):
            mesh.box((-w*.135,y,d+t*.80),(w*.16,t*.58,t*.08),2)
    q=min(.048,w*.103)
    return [socket(mesh,"TOP_L",(-w*.23,h*.495,d*.39),Y,q,q*.56),
            socket(mesh,"TOP_R",(w*.23,h*.495,d*.39),Y,q,q*.56),
            socket(mesh,"BOTTOM",(w*.21,-h*.498,d*.36),-Y,q,q*.58,'CABLE')]


def ac(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,c.thickness
    lip=casing(mesh,w,h,d,t,c.style=='HEAVY')
    front=d
    radius=min(w*.283,h*.426)
    x=-w*.133
    mesh.extrude((x,0,front+t*.22),UP,circle(radius*2.09,sides=36),t*.76,1,
                 circle(radius*1.92,sides=36),up=Y,smooth=True)
    mesh.extrude((x,0,front+t*.21),UP,circle(radius*1.89,sides=32),t*.12,2,up=Y,smooth=True)
    fan(mesh,(x,0,front+t*.44),radius,t*2.35,5,28)
    x=w*.323
    mesh.face_frame((x,0,front+t*.04),w*.214,h*.73,t*.54,lip*.42,1)
    opening(mesh,(x,0,front+t*.48),w*.172,h*.657,t*.34,1,12,.39)
    for sy in (-1,1):
        mesh.box((0,sy*h*.447,d*.067),(w*.82,h*.081,d*.133),1)
        mesh.box((w*.36,sy*h*.443,d*.084),(w*.13,h*.048,d*.169),1)
    if c.detail=='HIGH':
        screws(mesh,w,h,front+t*.1,min(.019,w*.042),inset=lip*1.12)
        for y in range(-6,7):
            mesh.box((w*.492,y*h*.048,d*.48),(t*.22,t*.35,d*.56),1)
        for x in (-w*.34,w*.34):
            mesh.box((x,-h*.475,d*.47),(w*.111,t*.92,d*.78),1)
            mesh.box((x,-h*.49,d*.55),(w*.085,t*.58,d*.38),2)
        # Folded casing joints and separate badge plates.
        mesh.box((0,h*.455,front+t*.08),(w*.855,t*.21,t*.21),1)
        mesh.box((w*.33,-h*.405,front+t*.44),(w*.167,h*.065,t*.30),1)
        mesh.box((w*.322,-h*.405,front+t*.63),(w*.114,h*.017,t*.085),0)
        # Recessed sheet-metal access plate and fasteners around the valve bank.
        mesh.box((w*.495,-h*.194,d*.32),(t*.29,h*.34,d*.53),1)
        for y in (-h*.36,-h*.03):
            mesh.extrude((w*.497,y,d*.34),X,circle(t*.48,sides=8),t*.28,2,up=Y)
    z=d*.27
    w1=min(.041,w*.068)
    return [socket(mesh,"LIQUID",(w*.49,-h*.265,z),X,w1,w1*.82),
            socket(mesh,"RETURN",(w*.49,-h*.137,z),X,w1*1.28,w1*.94),
            socket(mesh,"POWER",(w*.49,h*.102,z),X,w1*.82,w1*.64,'CABLE'),
            socket(mesh,"DRAIN",(w*.49,-h*.395,z),X,min(.024,w*.041),.015)]


def switchgear(mesh,c,key):
    w,h,d=c.width,c.height,c.depth
    thick=min(c.thickness,min(w,h)*.086)
    d*=.60 if c.style=='FLUSH' else 1
    rounded_block(mesh,(0,0,0),w,h,d*.32,0,w*.11)
    mesh.face_frame((0,0,d*.30),w*.985,h*.985,d*.27,w*.095,0,rounded=w*.10)
    if key=='OUTLET':
        for sy in (-1,1):
            y=sy*h*.221
            k=min(w*.72,h*.40)
            ring_on_face(mesh,(0,y,d*.53),k,k*.83,d*.18,0,24)
            mesh.extrude((0,y,d*.46),UP,circle(k*.81,sides=24),d*.05,1)
            for sx in (-1,1):
                x=sx*k*.188
                rounded_block(mesh,(x,y+k*.068,d*.509),k*.105,k*.30,d*.043,2)
            mesh.extrude((0,y-k*.20,d*.515),UP,circle(k*.13,sides=10),d*.036,2)
    else:
        mesh.face_frame((0,0,d*.47),w*.71,h*.73,d*.27,w*.06,1,rounded=w*.05)
        tilt=c.blade_angle*.28
        if c.style=='HEAVY':
            tilt=-tilt
        from math import cos,sin
        mesh.box((0,0,d*.66),(w*.51,h*.59,d*.19),0,v=Vector((0,cos(tilt),sin(tilt))))
        mesh.box((0,h*.159,d*.79),(w*.139,h*.033,d*.042),2)
    for y in (-h*.408,h*.408):
        mesh.extrude((0,y,d*.676),UP,circle(w*.087,sides=8),thick*.32,1)
        mesh.box((0,y,d*.68+thick*.34),(w*.048,w*.012,.0004),2)
    return []


def fixture(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,c.thickness
    rounded_block(mesh,(0,0,0),w*1.05,h*1.13,d*.23,1,h*.094)
    rounded_block(mesh,(0,0,d*.187),w,h,d*.47,0,h*.075)
    mesh.face_frame((0,0,d*.623),w*.98,h*.98,d*.26,h*.105)
    rounded_block(mesh,(0,0,d*.852),w*.86,h*.72,d*.16,2,h*.13)
    for s in (-1,1):
        mesh.box((s*w*.44,0,d*.706),(w*.078,h*.90,d*.27),1)
        if c.detail=='HIGH':
            for y in (-h*.27,h*.27):
                mesh.extrude((s*w*.454,y,d*.844),UP,circle(h*.102,sides=8),t*.55,0)
    if c.style=='HEAVY':
        for i in range(1,10):
            mesh.box(((i-5)*w*.079,0,d*1.02),(w*.012,h*.76,h*.055),1)
    q=min(.029,h*.19)
    return [socket(mesh,"POWER",(-w*.517,0,d*.157),-X,q,q*.65,'CABLE')]


def access(mesh,c):
    w,h,d,t=c.width,c.height,c.depth,c.thickness
    mesh.face_frame((0,0,0),w*1.07,h*1.07,d*.47,w*.067,1)
    rounded_block(mesh,(0,0,d*.135),w*.972,h*.968,d*.604,0,w*.058)
    mesh.face_frame((0,0,d*.711),w*.921,h*.914,d*.24,w*.056,0,rounded=w*.04)
    rounded_block(mesh,(0,0,d*.761),w*.811,h*.801,d*.151,0,w*.031)
    hinges(mesh,-w*.413,h,d*.92,min(.017,w*.055))
    for y in (-h*.27,h*.27):
        mesh.extrude((w*.34,y,d*.895),UP,circle(w*.063,sides=14),d*.13,1)
        mesh.box((w*.34,y,d*1.025),(w*.030,w*.009,d*.025),2)
    if c.style=='HEAVY':
        opening(mesh,(w*.024,-h*.22,d*.96),w*.46,h*.176,t*.72,1,4,.32)
    if c.detail=='HIGH':
        screws(mesh,w*1.06,h*1.06,d*.45,min(.009,w*.031),inset=w*.025)
    return []


BUILD={'JUNCTION_BOX':junction,'DISTRIBUTION_PANEL':distribution,'AC_UNIT':ac,
       'LIGHT_FIXTURE':fixture,'ACCESS_PANEL':access}


def build(c,key,routes=()):
    mesh=Mesh()
    if key in {'OUTLET','WALL_SWITCH'}:
        out=switchgear(mesh,c,key)
    else:
        out=BUILD[key](mesh,c)
    primary={'AC_UNIT':AC_PAINT,'OUTLET':PLASTIC,'WALL_SWITCH':PLASTIC,'DISTRIBUTION_PANEL':GREEN}.get(key,COAT)
    colors=(primary,IRON,LENS if key=='LIGHT_FIXTURE' else RUBBER)
    return mesh,out,colors,min(.0035,c.thickness*.32,c.depth*.029)
