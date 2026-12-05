# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a preset into non-mutating placement jobs against the current view layer."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import chain
from math import atan2, ceil, cos, floor, pi, radians, sin, sqrt
from struct import unpack

import bpy
from mathutils import Vector

from . import adapters as shape, assemblies, model, presets, zones
from .. import ports
from ..architecture import schema
from ..assets import catalog, sources
from ..decals import model as dm, projection as dp, signs
from ..geometry import EPSILON, UP
from ..placement import surfaces
from ..placement.planners import seat
from ..placement.spatial import Asset, Placement, PlacementIndex, SceneMesh, World, collision_geometry, too_close

MAX_JOBS=400
MAX_TRIALS=4800


@dataclass
class Result:
    jobs: dict = field(default_factory=lambda:defaultdict(list))
    requested: Counter = field(default_factory=Counter)
    accepted: Counter = field(default_factory=Counter)
    screened: Counter = field(default_factory=Counter)
    sampled: int = 0
    rejected: Counter = field(default_factory=Counter)
    skipped: Counter = field(default_factory=Counter)
    notes: list = field(default_factory=list)
    trials: int = 0

    def info(self):
        accepted=sum(self.accepted.values())
        return f"{accepted} accepted · {self.requested.total()} requested · {self.trials} tested"

    def reasons(self):
        missing=max(0,self.requested.total()-self.accepted.total())
        census=[f"Requested {self.requested.total()} · accepted {self.accepted.total()} · unmet {missing}",
                f"Sampled {self.sampled} locations · screened {self.screened.total()}",
                f"Tested {self.trials} candidates · rejected {self.rejected.total()}",
                f"Rules or targets skipped: {self.skipped.total()}"]
        return census+[f"{text}: {count}" for values in (self.rejected,self.screened,self.skipped)
                       for text,count in values.most_common()]


def active_zones(state, scene, dg, result):
    active=[]
    invalid_exclusion=False
    for row in state.zones:
        if not row.enabled or row.suggested:
            continue
        try:
            if any(obj and obj.name not in scene.objects for obj in (row.target,row.marker,row.support)):
                raise ValueError("One or more zone references belong to a different scene.")
            active.append(zones.resolve(row,dg))
        except ValueError as error:
            result.notes.append(f"{row.name}: {error}")
            result.skipped["Unavailable zone"]+=1
            invalid_exclusion|=row.kind=="EXCLUDE"
    if invalid_exclusion:
        result.notes.append("Restore or disable the missing exclusion before generating.")
        return []
    return active


def wants(rule,zone):
    kind=zone.row.kind
    label=zone.row.tag.strip().casefold()
    required=rule.get("tag","").casefold()
    return (kind in rule["zones"] and label not in {tag.casefold() for tag in rule.get("avoid_tags",[])}
            and (not required or required==label or not label and not rule.get("strict"))
            and (bool(zone.routes) if rule["kind"]=="ROUTE" or rule.get("assembly")=="VENTILATION"
                 else bool(zone.patches)))


def expand(rows,asset_index,kind):
    out={}
    missing=[]
    for member in rows:
        key=member["id"]
        row=asset_index.get(key)
        if not row:
            missing.append(key)
            continue
        if kind=="DECAL":
            if row["type"]!="DECAL":
                missing.append(row["name"])
                continue
            options=[(row,1.0)]
        else:
            if row["type"] not in {"MESH","GROUP","SET"}:
                missing.append(row["name"])
                continue
            try:
                mode="STACK" if kind=="STACK" else "FILL"
                options=catalog.members(row,asset_index,mode)
            except ValueError:
                missing.append(row["name"])
                continue
        for prop,weight in options:
            meta=catalog.rules(prop)
            if kind!="DECAL":
                if mode not in meta["modes"] or mode=="STACK" and not meta["stackable"]:
                    continue
            value=weight*member.get("weight",1)*meta["weight"]
            if value>0:
                prior=out.get(prop["id"])
                out[prop["id"]]=(prop,value+(prior[1] if prior else 0))
    return list(out.values()),missing


def asset_choice(pool,rng,usage=None):
    rows,weights=zip(*pool)
    if usage:
        weights=[weight/(1+usage[row["id"]])**2 for row,weight in pool]
    return rng.choices(rows,weights,k=1)[0]


def distribution(state,rule):
    if rule.get("layout","AUTO")!="AUTO":
        return rule["layout"]
    if state.organization>=.72:
        return "GRID"
    return "CLUSTER" if state.clustering>=.43 else "RANDOM"


def site_window(patch,zone,rule):
    lo,hi=patch.low.copy(),patch.high.copy()
    if zone.volume:
        projected=[patch.project(co) for co in zone.volume.corners]
        for i in range(2):
            lo[i]=max(lo[i],min(p[i] for p in projected))
            hi[i]=min(hi[i],max(p[i] for p in projected))
    span=hi-lo
    w=rule.get("window",(0,0,1,1))
    return lo+Vector((span.x*w[0],span.y*w[1])),lo+Vector((span.x*w[2],span.y*w[3]))


def cloud(patch,zone,rule,pitch,mode,rng,count,clustering):
    lo,hi=site_window(patch,zone,rule)
    if min(hi-lo)<.015:
        return
    if zone.anchor is not None and zone.row.kind=="CORNER":
        guide=patch.project(zone.anchor)
        lo=Vector((max(lo[i],guide[i]-pitch*2.6) for i in range(2)))
        hi=Vector((min(hi[i],guide[i]+pitch*2.6) for i in range(2)))
    if min(hi-lo)<.015:
        return
    if mode=="EDGE":
        edge_points=[p for p in patch.candidates('EDGE',pitch,.024,rng,120)
                     if all(lo[i]<=p[i]<=hi[i] for i in (0,1))]
        if zone.routes:
            edge_points.sort(key=lambda p:min((p-patch.project(q)).length_squared for q in zone.routes[0].points))
        yield from edge_points[:128]
    span=hi-lo
    center=(lo+hi)*.5
    if mode=="GRID":
        steps=ceil if rule["kind"]=="STACK" else floor
        nx,ny=(max(1,min(22,int(steps(axis/max(pitch,.08))))) for axis in span)
        points=[lo+Vector((span.x*(x+.5)/nx,span.y*(y+.5)/ny)) for y in range(ny) for x in range(nx)]
        sort_point= center if count<=2 else center+Vector((rng.uniform(-.14,.14)*span.x,rng.uniform(-.14,.14)*span.y))
        points.sort(key=lambda p:((p-sort_point).length_squared,p.y,p.x))
        yield from points[:160]
    yield center
    span=hi-lo
    # Sample the interiors of long bays and narrow counters before trying random edge positions.
    nx,ny=(max(1,min(14,ceil(axis/max(pitch*.57,.085)))) for axis in span)
    sites=[lo+Vector((span.x*(x+.5)/nx,span.y*(y+.5)/ny))
           for y in range(ny) for x in range(nx)]
    if mode=="CLUSTER":
        focal=lo+Vector((span.x*rng.uniform(.28,.72),span.y*rng.uniform(.32,.68)))
        sites.sort(key=lambda point:(point-focal).length_squared)
    elif mode!="GRID":
        rng.shuffle(sites)
    yield from sites[:120]
    clusters=[lo+Vector((span.x*rng.uniform(.15,.85),span.y*rng.uniform(.15,.85))) for _ in range(2)]
    attempts=min(108,max(18,count*11)) if rule["kind"]=="STACK" else min(82,max(14,count*8))
    for i in range(attempts):
        if mode=="CLUSTER" and i%4!=0:
            anchor=clusters[i%len(clusters)]
            yield Vector(tuple(max(lo[j],min(hi[j],rng.gauss(anchor[j],max(pitch*.34,span[j]*(.24-.18*clustering))))) for j in range(2)))
        else:
            yield lo+Vector((span.x*rng.random(),span.y*rng.random()))
    # A narrow shelf may only admit a candidate close to a centerline. Try
    # deterministic small gaps after the primary pattern has been exhausted.
    if count<=3 and min(span)<max(pitch,.28):
        nx,ny=(max(1,min(9,int(ceil(axis/max(pitch*.40,.08))))) for axis in span)
        for y in range(ny):
            for x in range(nx):
                yield lo+Vector((span.x*(x+.5)/nx,span.y*(y+.5)/ny))


def png_ratio(row):
    image=row.get("scene_image")
    if image and image.size[0]:
        return image.size[1]/image.size[0]
    path=catalog.file_at(row["_root"],row["image"])
    if path.suffix.lower()==".png":
        with path.open("rb") as stream:
            head=stream.read(24)
        if len(head)==24 and head[:8]==b"\x89PNG\r\n\x1a\n":
            w,h=unpack(">II",head[16:])
            if w and h:
                return h/w
    return .78


class Planner:
    def __init__(self,context,keys,existing,recipe=None):
        self.context=context
        self.scene=context.scene
        self.state=model.settings(self.scene)
        self.recipe=recipe or presets.get(self.state.preset)
        self.keys=set(keys)
        self.result=Result()
        self.world=World(context,existing,ignore_decals=True,include_curves=True)
        from .outputs import owned
        already={item.original for item in self.world.meshes}
        for layer in self.state.layers:
            if layer.collection and layer.collection.hide_viewport:
                for obj in owned(self.scene,layer)-existing-already:
                    if collision_geometry(obj,True) and not obj.get(dm.TAG):
                        self.world.meshes.append(SceneMesh(obj,obj.matrix_world,self.world.depsgraph))
        self.existing=existing
        self.index=PlacementIndex(.46)
        self.active=active_zones(self.state,self.scene,self.world.depsgraph,self.result)
        self.exclusions=[zone.volume for zone in self.active if zone.row.kind=="EXCLUDE"]
        self.rows=catalog.records(self.scene)
        self.projectors={}
        self.scratch=None
        self.assets={}
        self.pools={}
        for key in self.recipe.get("dependencies",[]):
            if key not in self.rows:
                self.result.notes.append("Missing dependency: "+key)
        self.result.notes.extend(self.recipe.get("notes",[]))

    def prepare(self,rules):
        requests={}
        for rule in rules:
            if "assets" not in rule or not any(wants(rule,zone) for zone in self.active):
                continue
            pool,missing=expand(rule["assets"],self.rows,rule["kind"])
            self.pools[rule["id"]]=pool
            for item in missing:
                self.result.notes.append("Unavailable source: "+item)
            if rule["kind"]!="DECAL":
                requests.update({(row["id"],"Default"):row for row,weight in pool})
        if not requests:
            return
        available={}
        for key,row in requests.items():
            try:
                if not catalog.file_at(row["_root"],row["file"]).is_file():
                    raise ValueError("File missing")
                available[key]=row
            except ValueError:
                self.result.notes.append("Missing model: "+row["name"])
        try:
            loaded=sources.resolve((row,key[1]) for key,row in available.items())
        except ValueError:
            loaded={}
            for key,row in available.items():
                try:
                    loaded.update(sources.resolve([(row,key[1])]))
                except (ValueError,RuntimeError) as error:
                    self.result.notes.append(f"{row['name']}: {error}")
        for key,obj in loaded.items():
            try:
                self.assets[key]=Asset(obj,self.world.depsgraph)
            except ValueError as error:
                self.result.notes.append(str(error))

    def run(self):
        tier=model.density_tier(self.state.density)
        rules=sorted((rule for rule in self.recipe["rules"] if rule.get("tier",1)<=tier),
                     key=lambda rule:rule.get("tier",1))
        self.prepare([rule for rule in rules if rule["layer"] in self.keys])
        self.scratch=bpy.data.objects.new("Environment planning settings",None)
        fulfilled=set()
        try:
            for rule in rules:
                # Existing jobs from another layer can satisfy a dependency without rewriting that layer.
                if rule["layer"] not in self.keys:
                    saved=model.layer(self.state,rule["layer"])
                    if saved and any(ref.object and (ref.object.get(model.ROLE)==rule["id"] or
                                     rule["id"] in ref.object.get(model.ROLES,"").split())
                                     for ref in saved.roots):
                        fulfilled.add(rule["id"])
                    continue
                if self.result.trials>=MAX_TRIALS or sum(self.result.accepted.values())>=MAX_JOBS:
                    self.result.skipped["Planning budget reached"]+=1
                    break
                if not set(rule.get("requires",()))<=fulfilled:
                    self.result.skipped["Rule dependency missing"]+=1
                    continue
                targets=[zone for zone in self.active if wants(rule,zone)]
                if rule.get("wall_mount") and not rule.get("connect") and not any(zone.routes for zone in targets):
                    walls=[zone for zone in self.active if zone.row.kind=="WALL" and zone.patches]
                    wall=max(walls,key=lambda zone:max(patch.area for patch in zone.patches),default=None)
                    if wall:
                        targets=[wall]
                if not targets:
                    self.result.skipped["No matching zone"]+=1
                    continue
                limit=rule.get("site_limit")
                label=rule.get("tag","").casefold()
                if label or limit:
                    targets.sort(key=lambda z:(bool(label and z.row.tag.strip().casefold()==label),
                                               max((p.area for p in z.patches),default=0)),reverse=True)
                if label and any(z.row.tag.strip().casefold()==label for z in targets):
                    targets=[z for z in targets if z.row.tag.strip().casefold()==label]
                prior=self.result.accepted[rule["layer"]]
                successful=0
                for zone in targets:
                    before=self.result.accepted[rule["layer"]]
                    self.plan_zone(rule,zone)
                    successful+=self.result.accepted[rule["layer"]]>before
                    if limit and successful>=limit:
                        break
                if self.result.accepted[rule["layer"]]>prior:
                    fulfilled.add(rule["id"])
        finally:
            bpy.data.objects.remove(self.scratch)
        return self.result

    def reason(self,job):
        for item in job.occupied:
            if any(too_close(item,exclude,.01) for exclude in self.exclusions):
                return "Protected area"
            if self.index.conflicts(item,stack=job.kind=="DECAL"):
                return "Clearance from planned details"
            if self.world.collides(item):
                return "Existing geometry"
        if job.kind in {"DECAL","SIGN"}:
            site=job.payload["site"]
            spec=job.payload["spec"]
            if any(dm.overlaps(self.scene,site.target,site.point,site.normal,
                               max(spec.width,spec.height)*.52,exclude=self.existing)):
                return "Existing decal"
        return ""

    def accept(self,rule,job):
        if self.result.trials>=MAX_TRIALS or sum(self.result.accepted.values())>=MAX_JOBS:
            return False
        self.result.trials+=1
        problem=self.reason(job)
        if problem:
            self.result.rejected[problem]+=1
            return False
        for occupied in job.occupied:
            self.index.add(occupied)
        key=rule["layer"]
        self.result.jobs[key].append(job)
        self.result.accepted[key]+=1
        return True

    def plan_zone(self,rule,zone):
        key=rule["id"]
        rng=shape.random_for(self.state.seed,self.recipe["id"],key,zone.row.uid)
        layer=model.layer(self.state,rule["layer"])
        default_density=layer.density if layer else 1
        amount=(1 if "tier" in rule and self.state.density>0 else self.state.density)*default_density
        if amount<=.0001:
            self.result.skipped["Layer density is zero"]+=1
            return
        grime=rule.get("grime",0)
        repression=1-grime*self.state.cleanliness
        count=min(96,round(rule.get("count",1)*amount*repression))
        if count<1:
            self.result.skipped["Density or cleanliness"]+=1
            return
        kind=rule["kind"]
        if kind=="ROUTE" or rule.get("assembly")=="VENTILATION":
            guided=bool(not zone.routes and rule.get("wall_mount") and zone.row.kind=="WALL")
            if guided:
                runs=[points for points in (self.wall_run(zone,rule),) if points]
            else:
                runs=[[co.copy()+UP*rule.get("offset",0) for co in route.points] for route in zone.routes[:count]]
            if not runs:
                self.result.skipped["Route needs a clear wall or an editable curve"]+=1
                return
            self.result.requested[rule["layer"]]+=len(runs)
            for points in runs:
                job=(assemblies.ventilation(self.scratch.detailkit_arch,rule,zone,points,wall=guided,world=self.world)
                     if kind=="ASSEMBLY" else self.route(rule,zone,points))
                if guided and job and job.kind=="ROUTE":
                    job.payload["open_end"]="Adjust the editable cable ends to suit the installation."
                if job and job.occupied:
                    self.accept(rule,job)
                else:
                    self.result.trials+=1
                    self.result.rejected["Invalid or unconnected route"]+=1
            return
        if not zone.patches:
            self.result.skipped["No supporting face in zone"]+=1
            return
        pool=self.pools.get(key,[])
        if "assets" in rule and kind!="DECAL":
            pool=[(row,weight) for row,weight in pool if (row["id"],"Default") in self.assets]
        if "assets" in rule and not pool:
            self.result.skipped["No compatible asset"]+=1
            return
        if kind in {"STACK","ASSEMBLY"} and rule.get("assembly")!="STORAGE":
            desired=1
        else:
            desired=count
        widths=sorted(self.assets[row["id"],"Default"].width for row,weight in pool if (row["id"],"Default") in self.assets)
        spec=schema.COMPONENTS.get(rule.get("generator"))
        pitch=widths[len(widths)//2] if widths else (max(spec.width,spec.height) if spec else .40)
        pitch=max(.09,pitch)+rule.get("spacing",.08)+self.state.spacing
        accepted=0
        self.result.requested[rule["layer"]]+=desired
        usage=Counter()
        for patch in zone.patches[:24]:
            if zone.volume:
                # The patch plane must pass through the box. This discards parallel faces behind it.
                signed=[(co-patch.origin).dot(patch.normal) for co in zone.volume.corners]
                if min(signed)>.014 or max(signed)<-.014:
                    continue
            if min(patch.high-patch.low)<.045:
                continue
            visited=set()
            candidates=cloud(patch,zone,rule,pitch,distribution(self.state,rule),rng,
                             count if kind=="STACK" else desired,self.state.clustering)
            local=self.nearby(rule,patch,pitch,zone)
            for xy in local if "around" in rule else chain(local,candidates):
                if self.result.trials>=MAX_TRIALS or accepted>=desired or self.result.accepted.total()>=MAX_JOBS:
                    break
                cell=tuple(round(value/.016) for value in xy)
                if cell in visited:
                    continue
                visited.add(cell)
                self.result.sampled+=1
                if not patch.has_point(xy):
                    self.result.screened["Outside supporting face"]+=1
                    continue
                point=patch.world(xy)
                if zone.volume and not zone.volume.contains(point):
                    self.result.screened["Outside zone bounds"]+=1
                    continue
                if any(volume.contains(point) for volume in self.exclusions):
                    self.result.screened["Inside protected area"]+=1
                    continue
                choices=[pool]
                if kind=="PROP" or rule.get("assembly")=="STORAGE":
                    compatible=[(row,weight) for row,weight in pool
                                if self.assets[row["id"],"Default"].fits_surface(patch.normal)]
                    choices=[]
                    if compatible:
                        preferred=asset_choice(compatible,rng,usage)
                        choices.append([(preferred,1)])
                        alternates=[(row,weight) for row,weight in compatible if row!=preferred]
                        if alternates:
                            second=asset_choice(alternates,rng,usage)
                            choices.append([(second,1)])
                        alternates=[row for row,weight in alternates if row!=second] if alternates else []
                        if alternates:
                            compact=min(alternates,key=lambda row:(usage[row["id"]],self.assets[row["id"],"Default"].width))
                            choices.append([(compact,1)])
                for choice in choices:
                    if self.result.trials>=MAX_TRIALS:
                        break
                    job=self.site_job(rule,zone,patch,point,choice,count,rng,usage)
                    if job is None:
                        self.result.screened["No supported candidate"]+=1
                        continue
                    surface_items=(job.children if job.kind=="ASSEMBLY" else [job])
                    if any(not patch.fits(item.occupied[0],.012)
                           for item in surface_items if item.kind!="ROUTE"):
                        self.result.trials+=1
                        self.result.rejected["Face boundary or opening"]+=1
                        continue
                    if zone.volume and any(not zone.volume.contains(patch.world(patch.project(co)),pad=.014)
                                           for current in job.occupied for co in current.corners):
                        self.result.trials+=1
                        self.result.rejected["Zone bounds"]+=1
                        continue
                    if self.accept(rule,job):
                        accepted+=1
                        if "asset_id" in job.payload:
                            usage[job.payload["asset_id"]]+=1
                        if rule.get("group"):
                            job.payload["group"]=rule["group"]
                        break
            if accepted>=desired:
                break
        if accepted<desired:
            self.result.skipped["Requested details did not fit"]+=desired-accepted

    def nearby(self,rule,patch,pitch,zone):
        name=rule.get("near")
        if not name:
            return
        radius=rule.get("around")
        anchors=[item for batch in self.result.jobs.values() for job in batch
                 if job.rule==name and (radius is None or job.zone.target==zone.target)
                 for item in job.occupied[:1]]
        if radius is None:
            for item in anchors[:8]:
                point=item.matrix.translation
                if abs((point-patch.origin).dot(patch.normal))>.24:
                    continue
                center=patch.project(point)
                if not patch.has_point(center):
                    continue
                for distance in (max(.16,pitch*.95),max(.25,pitch*1.55),max(.35,pitch*2.05)):
                    for i in range(8):
                        angle=(i+.5)*pi/4
                        xy=center+Vector((distance*cos(angle),distance*sin(angle)))
                        if patch.has_point(xy) and (not zone.volume or zone.volume.contains(patch.world(xy))):
                            yield xy
            return
        low,high=site_window(patch,zone,rule)
        for item in anchors[:16]:
            point=item.anchor
            if abs((point-patch.origin).dot(patch.normal))>.035:
                continue
            center=patch.project(point)
            footprint=[patch.project(co)-center for co in item.corners]
            for clearance in (.04,.10,.18,.30,.46,.64,.84,1.07):
                for i in range(16):
                    angle=i*pi/8
                    direction=Vector((cos(angle),sin(angle)))
                    reach=max(vertex.dot(direction) for vertex in footprint)
                    distance=reach+max(.025,pitch*.30)+clearance
                    if distance>radius:
                        continue
                    xy=center+direction*distance
                    if all(low[j]-.002<=xy[j]<=high[j]+.002 for j in (0,1)):
                        yield xy

    def wall_run(self,zone,rule):
        patch=max((face for face in zone.patches if abs(face.normal.z)<.26),
                  key=lambda face:face.area,default=None)
        if not patch:
            return None
        left=patch.normal.cross(UP).normalized()
        corners=[patch.world(Vector((x,y))) for x in (patch.low.x,patch.high.x)
                 for y in (patch.low.y,patch.high.y)]
        if zone.volume:
            corners=list(zone.volume.corners)
        horizontal=[(corner-patch.origin).dot(left) for corner in corners]
        low,high=min(horizontal),max(horizontal)
        base,top=min(c.z for c in corners),max(c.z for c in corners)
        is_duct=rule.get("assembly")=="VENTILATION"
        if high-low<1.4 or top-base<1.1:
            return None
        height=top-(.53 if is_duct else .22)
        depth=.347 if is_duct else .10
        origin=patch.origin+UP*(height-patch.origin.z)
        start=origin+left*(low+.24)
        end=origin+left*(high-.24)
        for index in range(13):
            point=start.lerp(end,index/12)
            if not patch.has_point(patch.project(point)) or zone.volume and not zone.volume.contains(point,pad=.015):
                return None
        return [start+patch.normal*depth,end+patch.normal*depth]

    def route(self,rule,zone,points):
        key=rule["generator"]
        if key=="CABLE":
            points=[points[0],points[-1]]
        if len(points)<2 or (points[-1]-points[0]).length<.08:
            return None
        bindings=[]
        if rule.get("connect"):
            config=self.scratch.detailkit_arch
            if key in {"PIPE","CABLE"}:
                opts=shape.rule_options(key,rule.get("options",{}))
                profile=('ROUND' if key=='PIPE' else 'CABLE')
                family=(key,profile,opts["diameter"],opts["diameter"])
            else:
                from ..architecture.lifecycle import route_config
                family=route_config(shape.config(config,key,rule.get("options",{})))
            if not family:
                return None
            matches=ports.candidates(self.context,*family)
            for index in (0,len(points)-1):
                neighbors=[match for match in matches if match.owner not in self.existing]
                matches_at_end=[(m,(ports.world(m).point-points[index]).length) for m in neighbors]
                closest=min(matches_at_end,key=lambda item:(item[1],item[0].owner.name,item[0].socket.key),default=None)
                if closest and closest[1]<=.14:
                    match=closest[0]
                    socket=ports.world(match)
                    towards=(points[1 if index==0 else -2]-socket.point).normalized()
                    if socket.normal.dot(towards)>.35:
                        points[index]=socket.point
                        bindings.append((index,match.owner,match.socket.key))
            if not bindings:
                return None
        return shape.route_job(key,rule,zone,points,bindings=bindings)

    def prop(self,rule,zone,point,normal,row,rng,rotation=None):
        key=row["id"],"Default"
        variants=row.get("variants",())
        if variants and self.state.variation>0 and rng.random()<self.state.variation*.65:
            names=[item["name"] for item in variants]
            name=rng.choice(names)
            key=row["id"],name
            if key not in self.assets:
                try:
                    obj=sources.resolve([(row,name)])[key]
                    self.assets[key]=Asset(obj,self.world.depsgraph)
                except (ValueError,RuntimeError):
                    key=row["id"],"Default"
        asset=self.assets[key]
        if not asset.fits_surface(normal):
            return None
        low,high=rule.get("scale",(1,1))
        scale=1+(rng.uniform(low,high)-1)*self.state.variation
        angle=radians(rule.get("rotation",0))*rng.uniform(-1,1)*(1-self.state.organization*.67)
        opts=shape.prop_settings(self.state,rule)
        matrix=asset.matrix(point,normal,opts,rng,rotate=(0,0,angle+(rotation or 0)),scale=scale)
        gap=max(asset.rules.spacing,rule.get("spacing",0)+self.state.spacing)
        return Placement(asset,matrix,point,gap)

    def site_job(self,rule,zone,patch,point,pool,count,rng,usage):
        kind=rule["kind"]
        normal,u,v=patch.normal,patch.u,patch.v
        if kind=="PART":
            key,options=rule["generator"],rule.get("options",{})
            job,_=assemblies.component(self.scratch.detailkit_arch,rule,zone,key,options,point,normal,u,
                                       name=schema.COMPONENTS[key].name,gap=rule.get("spacing",.08)+self.state.spacing)
            return job
        if kind=="ASSEMBLY" and rule["assembly"]!="STORAGE":
            return assemblies.SURFACE[rule["assembly"]](self.scratch.detailkit_arch,rule,zone,point,normal,u,v,patch)
        if kind in {"SIGN","DECAL"}:
            return self.mark(rule,zone,patch,point,pool,rng,usage)
        row=asset_choice(pool,rng,usage)
        angle=None
        if distribution(self.state,rule)=="EDGE" and normal.z>.72 and patch.boundary:
            xy=patch.project(point)
            edge=min(patch.boundary,key=lambda pair:surfaces.segment_distance(xy,*pair))
            tangent=patch.world(edge[0])-patch.world(edge[1])
            source=self.assets[row["id"],"Default"]
            forward=source.source_rotation @ Vector((1,0,0))
            angle=atan2(tangent.dot(normal.cross(forward)),tangent.dot(forward))
        placement=self.prop(rule,zone,point,normal,row,rng,rotation=angle)
        if placement is None:
            return None
        if kind=="STACK":
            return self.stack(rule,zone,row,placement,count,rng)
        return shape.Job("PROP",row["name"],rule["id"],zone,{"placement":placement,"asset_id":row["id"]},[placement])

    def stack(self,rule,zone,row,first,count,rng):
        placements=[first]
        anchor=first.anchor
        last=first
        height=min(rule.get("height",.94),first.asset.rules.max_height or 10)
        for _ in range(min(12,count)-1):
            radius=(1-self.state.organization)*.08
            point=anchor+Vector((rng.uniform(-radius,radius),rng.uniform(-radius,radius),0))
            point.z=last.box[1][2]
            candidate=self.prop(rule,zone,point,UP,row,rng,rotation=0)
            if not candidate or not seat(candidate,last,0):
                break
            nest=candidate.asset.rules.nest
            if nest and candidate.asset.source==last.asset.source:
                rise=candidate.box[0][2]-last.box[0][2]
                candidate.lift(max(0,nest*candidate.matrix.to_scale().z-rise))
            if (candidate.box[1][2]-first.box[0][2]>height or self.world.collides(candidate)
                    or any(too_close(candidate,x,.01) for x in self.exclusions)
                    or any(candidate.shape().intersects(item.shape()) for item in placements)):
                break
            placements.append(candidate)
            last=candidate
        if len(placements)<min(count,2):
            return None
        return shape.Job("STACK",row["name"]+" stack",rule["id"],zone,{"placements":placements},placements)

    def mark(self,rule,zone,patch,point,pool,rng,usage):
        target=zone.target
        if not target:
            return None
        site=dp.Site(target,point,patch.normal,patch.u)
        angle=radians(rule.get("rotation",0))*rng.uniform(-1,1)
        if rule["kind"]=="SIGN":
            name=rule.get("sign","ROOM")
            body=rule.get("text") or signs.PRESETS[name][0]
            size=rule.get("size",.12)
            unit=body.replace("\\n","\n").splitlines()
            width=max(map(len,unit))*size*.60+size*.68
            height=len(unit)*size*1.23+size*.68
            spec=dp.Spec(width,height,angle,.006,False,8,.045,.002,0)
            item=shape.stamp_box(site,width,height,angle,.05)
            return shape.Job("SIGN","Sign · "+body.replace("\\n"," "),rule["id"],zone,
                             {"site":site,"spec":spec,"sign":name,"text":body,"size":size},[item])
        fresh=[(row,weight) for row,weight in pool if not usage[row["id"]]]
        row=asset_choice(fresh if fresh and "tier" in rule else pool,rng,usage)
        try:
            width=rule.get("size",.40)
            height=max(.015,width*png_ratio(row))
        except (OSError,ValueError,KeyError):
            self.result.skipped["Decal file unavailable"]+=1
            return None
        spec=dp.Spec(width,height,angle,.003,True,10,.06,.002,0)
        item=shape.stamp_box(site,width,height,angle,.05)
        if not patch.fits(item,.015):
            return None
        if target not in self.projectors:
            self.projectors[target]=dp.Projector(target,self.world.depsgraph)
        try:
            projected=dp.project(site,spec,self.projectors[target])
        except ValueError:
            self.result.rejected["Decal missed its target"]+=1
            return None
        if projected.coverage<.94:
            self.result.rejected["Insufficient decal coverage"]+=1
            return None
        return shape.Job("DECAL",row["name"],rule["id"],zone,
                         {"site":site,"spec":spec,"patch":projected,"asset":row,"asset_id":row["id"]},[item])

