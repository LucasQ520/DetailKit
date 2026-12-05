# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable fixtures built from native components and resolved port pairs."""
from mathutils import Vector

from .adapters import Job,arch_geometry,part,route_job,stamp_box
from .. import ports
from ..pipe import DIRECTIONS
from ..decals.projection import Site,Spec
from ..architecture.mesh import axes,intervals
from ..geometry import UP,frame


def component(c,rule,zone,key,options,point,normal,horizontal,*,name=None,gap=.045):
    reserve,sockets=part(c,key,options,point,normal,horizontal,0,gap=gap)
    job=Job("PART",name or key,rule["id"],zone,
            {"generator":key,"matrix":reserve.matrix,"options":options},[reserve])
    return job,sockets


def wall_clamps(point,origin,normal,spacing=.30):
    direction=max(DIRECTIONS,key=lambda key:DIRECTIONS[key].dot(-normal))
    return {"brackets":DIRECTIONS[direction].dot(-normal)>.995,"bracket_spacing":spacing,
            "mount_distance":max(.025,(point-origin).dot(normal)),"wall_direction":direction}


def meter(c,rule,zone,point,normal,u,v,patch):
    if abs(normal.z)>.30:
        return None
    body,glands=component(c,rule,zone,"JUNCTION_BOX",{"width":.235,"height":.31,"depth":.116,"meter_face":True},
                           point,normal,u,name="Residential electric meter")
    body.payload["slot"]="meter"
    if not rule.get("services",True):
        return bundle("Meter and conduit",rule,zone,[body])
    junction,ports_right=component(c,rule,zone,"JUNCTION_BOX",{"width":.235,"height":.21,"depth":.116},
                                    point+u*.595+v*.095,normal,u,name="Meter service disconnect")
    junction.payload["slot"]="disconnect"
    a,b=glands["RIGHT"],ports_right["LEFT"]
    points=[a.point,a.point+a.normal*.096,b.point+b.normal*.096,b.point]
    if any(not patch.has_point(patch.project(a.point.lerp(b.point,index/6))) for index in range(7)):
        return None
    conduit=route_job("PIPE",rule,zone,points,
                      {"diameter":a.width,"corner_radius":.045,"elbows":False,
                       **wall_clamps(a.point,point,normal,.24)},
                      bindings=((0,"meter","RIGHT"),(3,"disconnect","LEFT")),
                      name="Connected meter conduit")
    return bundle("Meter and conduit",rule,zone,[body,junction,conduit])


def tool_wall(c,rule,zone,point,normal,u,v,patch):
    if abs(normal.z)>.30:
        return None
    board,_=component(c,rule,zone,"PERFORATED",
                      {"width":1.26,"height":.42,"depth":.018,"spacing":.046,"tool_wall":True},
                       point,normal,u,name="Workshop tool wall with slotted holders")
    return bundle("Mounted Tool Wall",rule,zone,[board])


def electrical(c,rule,zone,point,normal,u,v,patch):
    # Junction width puts both pipe ends within native port tolerance.
    if abs(normal.z)>.47:
        return None
    panel,panel_ports=component(c,rule,zone,"DISTRIBUTION_PANEL",{"width":.37,"height":.47,"depth":.128},
                               point,normal,u,name="Electrical distribution panel")
    junction,branch=component(c,rule,zone,"JUNCTION_BOX",{"width":.35,"height":.28,"depth":.136},
                              point+.73*u+.63*v,normal,u,name="Electrical junction box")
    if not rule.get("services",True):
        return bundle("Electrical Wall Assembly",rule,zone,[panel])
    a,b=panel_ports["TOP_R"],branch["LEFT"]
    if not ports.compatible(b,a.family,a.profile,a.width,a.height):
        return None
    first=a.point+a.normal*.18
    last=b.point+b.normal*.15
    junction_level=first+v*((last-first).dot(v))
    raw=[a.point,first,junction_level,last,b.point]
    mount=wall_clamps(a.point,point,normal)
    conduit=route_job("PIPE",rule,zone,raw,
                      {"diameter":a.width,"corner_radius":.087,"elbows":True,**mount},
                      bindings=((0,"panel","TOP_R"),(len(raw)-1,"junction","LEFT")),
                      name="Connected electrical conduit")
    # The label uses the panel as its own target, clear of the handle.
    plaque=Site(None,point+.086*v+normal*.133,normal,u)
    spec=Spec(.23,.052,0,.006,False,8,.025,.002,0)
    sign=Job("SIGN","Distribution warning label",rule["id"],zone,
             {"site":plaque,"spec":spec,"sign":"WARNING","text":"ISOLATE SUPPLY","size":.025,
              "target_slot":"panel"},[stamp_box(plaque,spec.width,spec.height,0,.025)])
    panel.payload["slot"],junction.payload["slot"]="panel","junction"
    return bundle("Electrical Wall Assembly",rule,zone,[panel,junction,conduit,sign])


def air_conditioning(c,rule,zone,point,normal,u,v,patch):
    if abs(normal.z)>.30:
        return None
    unit,connections=component(c,rule,zone,"AC_UNIT",{"width":.72,"height":.51,"depth":.26},
                              point,normal,u,name="Outdoor AC unit")
    unit.payload["slot"]="unit"
    children=[unit]
    for index,side in enumerate((-.25,.25),1):
        bracket,_=component(c,rule,zone,"RAIL_BRACKET",{"width":.064,"height":.19,"depth":.245},
                            point+side*u-.34*v,normal,u,name=f"AC mounting bracket {index}")
        # Seat the top of the horizontal leg to the underside of the cabinet feet.
        a=min((co-point).dot(v) for co in unit.occupied[0].corners)
        b=max((co-point).dot(v) for co in bracket.occupied[0].corners)
        matrix=bracket.payload["matrix"]
        matrix.translation+=v*(a-b+.001)
        bracket.occupied[0].update_bounds()
        children.append(bracket)
    if not rule.get("services",True):
        return bundle("AC Utility Assembly",rule,zone,children)
    height=.36
    entry,terminals=component(c,rule,zone,"JUNCTION_BOX",
                              {"width":.23,"height":height,"depth":.26*.27/.38,"service_entry":True},
                              point+.62*u-height*.165*v,normal,u,name="AC wall service entry")
    entry.payload["slot"]="entry"
    children.append(entry)
    finishes=(
        ("LIQUID","Refrigerant liquid line",("Refrigeration copper",(.46,.213,.105),.76,.45)),
        ("RETURN","Insulated refrigerant return",("Refrigeration insulation",(.036,.040,.038),.0,.74)),
        ("POWER","Condenser power feed",("Outdoor electrical jacket",(.067,.073,.074),.0,.59)),
        ("DRAIN","Sloped condensate outlet",("Condensate pipe polymer",(.64,.65,.57),.0,.43)),
    )
    for key,label,finish in finishes:
        a,b=connections[key],terminals[key]
        direction=b.point-a.point
        if not ports.compatible(b,a.family,a.profile,a.width,a.height) or direction.normalized().dot(a.normal)<.80:
            return None
        if key=="DRAIN" and direction.dot(v)>=-.008:
            return None
        points=[a.point,b.point]
        if any(not patch.has_point(patch.project(a.point.lerp(b.point,i/8))) for i in range(9)):
            return None
        options={"diameter":a.width}
        if a.family=="CABLE":
            options.update(sag=.002,hardware=True)
        service=route_job(a.family,rule,zone,points,options,
                          bindings=((0,"unit",key),(1,"entry",key)),name=label)
        service.payload["finish"]=finish
        children.append(service)
    return bundle("AC Utility Assembly",rule,zone,children)


def fitted_ventilation(c,rule,zone,points,world):
    """Seat an inlet collar and wall sleeve on approved geometry."""
    if len(points)<3:
        return None
    width,height=.42,.29
    children=[]
    bindings=[]
    fitted=[point.copy() for point in points]
    for index,neighbor,slot,label in ((0,1,"hood","Hood takeoff collar"),
                                     (len(points)-1,len(points)-2,"outlet","Exterior wall sleeve")):
        point=points[index]
        leg=points[neighbor]-point
        if leg.length<.19:
            return None
        outward=leg.normalized()
        if (index==0 and outward.z<.93) or (index and abs(outward.z)>.14):
            return None
        hit=world.ray(point+outward*.115,-outward,.175)
        if not hit or hit[1].dot(outward)<.96 or (hit[0]-point).length>.045:
            return None
        x,y=frame(outward,Vector((1,0,0)))
        for a,b in ((-.5,-.5),(-.5,.5),(.5,-.5),(.5,.5)):
            probe=hit[0]+x*(width+.045)*a+y*(height+.045)*b
            contact=world.ray(probe+outward*.045,-outward,.085)
            if not contact or contact[2]!=hit[2] or contact[1].dot(outward)<.96 or (contact[0]-probe).length>.012:
                return None
        flange,sockets=component(c,rule,zone,"DUCT_FLANGE",
                                  {"width":width,"height":height,"length":.075},
                                  hit[0],outward,x,name=label)
        flange.payload["slot"]=slot
        children.append(flange)
        fitted[index]=sockets["OUT"].point
        bindings.append((index,slot,"OUT"))
    # Try standard pitches so the last hanger can land before a short outlet elbow.
    support=None
    for spacing in (.71,.85,.99,1.12):
        depths=[]
        probes=[(p,d) for p,d in intervals(fitted,spacing,include_ends=False,limit=160)
                if abs(d.dot(UP))<.5]
        for point,axis in probes:
            across,up=axes(axis,UP)
            for side in (-1,1):
                origin=point+up*height*.5+across*(side*(width*.5+.014))
                hit=world.ray(origin,up,.64)
                if hit and hit[1].dot(-up)>.90:
                    depths.append((hit[0]-origin).dot(up))
        if probes and len(depths)==len(probes)*2 and max(depths)-min(depths)<=.018:
            support=(spacing,max(.014,min(depths)-.005))
            break
    short=sum((b-a).length for a,b in zip(fitted,fitted[1:]))<=.71
    if support is None and not short:
        return None
    spacing,depth=support or (.71,.18)
    duct=route_job("RECT_DUCT",rule,zone,fitted,
                   {"width":width,"height":height,"spacing":spacing,"depth":depth,
                    "supports":support is not None,"ceiling":True,"flanges":True},
                   bindings=bindings,name="Hood-to-wall extraction duct")
    return bundle("Connected Kitchen Extraction",rule,zone,[*children,duct])


def ventilation(c,rule,zone,points,*,wall=False,world=None):
    if rule.get("connect"):
        return fitted_ventilation(c,rule,zone,points,world)
    if len(points)<2 or (points[-1]-points[-2]).length<.10:
        return None
    options={"width":.50,"height":.32,"spacing":.95,"depth":.081 if wall else .16,
             "supports":True,"ceiling":not wall,"flanges":True}
    duct=route_job("RECT_DUCT",rule,zone,points,options,name="Supported rectangular duct")
    if wall:
        duct.payload["open_end"]="Connect the inlet to an extractor or adjust the editable duct path."
    duct.payload["slot"]="duct"
    normal=(points[-1]-points[-2]).normalized()
    if abs(normal.z)>.93:
        return None
    target=ports.Socket("OUT","DUCT","RECT",points[-1],normal,UP,.50,.32)
    # Use the actual grille inlet rather than treating its outer width as its port size.
    grille_opts={"width":.547,"height":.367,"depth":.055}
    mesh,sockets=arch_geometry(c,"VENT_GRILLE",grille_opts)
    inlet=sockets[0]
    if not ports.compatible(target,inlet.family,inlet.profile,inlet.width,inlet.height):
        return None
    transform=ports.fit_matrix(inlet,target)
    from ..placement.spatial import Placement
    reserve=Placement(mesh,transform,transform.translation,.045)
    grille=Job("PART","Terminal grille",rule["id"],zone,
               {"generator":"VENT_GRILLE","matrix":transform,"options":grille_opts,
                "match":("duct","OUT")},[reserve])
    return bundle("Ventilation Assembly",rule,zone,[duct,grille])


def bundle(name,rule,zone,children):
    return Job("ASSEMBLY",name,rule["id"],zone,{},[shape for job in children for shape in job.occupied],children)


SURFACE={"AC":air_conditioning,"ELECTRICAL":electrical,"METER":meter,"TOOL_WALL":tool_wall}

