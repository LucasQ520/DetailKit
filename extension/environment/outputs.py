# SPDX-License-Identifier: GPL-3.0-or-later
"""Commit native editable tools and manage the exact objects owned by each layer."""
from dataclasses import replace

import bpy

from . import adapters, model
from .. import cable, pipe, ports, rigs
from ..architecture import lifecycle as arch, schema
from ..assets import actions as assets
from ..decals import model as decals, projection, signs
from ..placement import model as placement

LINKS="detailkit_environment_connection"


def members(root):
    if root.get(schema.TAG):
        return [root,*arch.parts(root)]
    if root.get(rigs.RIG):
        return [root,*rigs.generated(root)]
    if root.get(placement.KIND):
        return [root,*placement.registered_outputs(root)]
    if root.get(decals.TAG):
        child=root.detailkit_decal.lettering
        return [root,child] if child and child.parent==root else [root]
    return [root]


def owned_roots(scene,layer):
    return [ref.object for ref in layer.roots if ref.object and ref.object.get(model.OWNER)==layer.uid
            and ref.object.name in scene.objects]


def owned(scene,layer):
    return {child for root in owned_roots(scene,layer) for child in members(root)}


def delete_native(context,root):
    if root.get(schema.TAG):
        arch.delete(context,root)
    elif root.get(rigs.RIG):
        rigs.delete_rig(root)
    elif root.get(placement.KIND):
        placement.delete(root)
    elif root.get(decals.TAG):
        decals.discard(context.scene,[root])
    else:
        bpy.data.objects.remove(root,do_unlink=True)


def env_collection(scene):
    state=model.settings(scene)
    if not state.output:
        item=bpy.data.collections.new("DetailKit Environment")
        scene.collection.children.link(item)
        state.output=item
    return state.output


def layer_collection(scene,layer):
    if not layer.collection:
        item=bpy.data.collections.new(model.LAYERS[layer.key])
        env_collection(scene).children.link(item)
        layer.collection=item
    return layer.collection


def relocate(root,dest):
    for obj in members(root):
        if obj.name not in dest.objects:
            dest.objects.link(obj)
        for old in tuple(obj.users_collection):
            # Generated roots begin in DetailKit's native collection. Move only the exact objects created here.
            if old!=dest:
                old.objects.unlink(obj)


def port(owner,key):
    socket=ports.get(owner,key)
    if not socket:
        raise ValueError(f"{owner.name} has no compatible {key} connection.")
    return ports.Match(owner,socket)


def matches(payload,slots):
    return [(index,port(slots[target] if isinstance(target,str) else target,key))
            for index,target,key in payload.get("bindings",())]


def apply_native(context,job,scratch,slots):
    payload=job.payload
    if job.kind=="PART":
        key=payload["generator"]
        cfg=adapters.config(scratch.detailkit_arch,key,payload["options"])
        match=None
        matrix=payload["matrix"]
        if "match" in payload:
            slot,name=payload["match"]
            match=port(slots[slot],name)
            native=arch.plan(cfg).sockets[0]
            world=ports.world(match)
            if not ports.compatible(world,native.family,native.profile,native.width,native.height):
                raise ValueError("Duct terminal size does not match the generated outlet.")
            matrix=ports.fit_matrix(native,world)
        root=arch.create(context,cfg,matrix=matrix,match=match,label=job.name)
        try:
            if match:
                actual=ports.get(root,arch.plan(cfg).sockets[0].key)
                if not actual or (ports.world(ports.Match(root,actual)).point-ports.world(match).point).length>.003:
                    raise ValueError("Terminal contact could not be verified.")
                root[LINKS]="Matched terminal"
            return root
        except Exception:
            delete_native(context,root)
            raise
    if job.kind=="ROUTE":
        key=payload["generator"]
        points=[point.copy() for point in payload["points"]]
        connections=matches(payload,slots)
        for index,match in connections:
            points[index]=ports.world(match).point
        opts=payload["options"].copy()
        if key in {"PIPE","CABLE"}:
            if finish:=payload.get("finish"):
                opts["material"]=rigs.material(*finish)
            if key=="CABLE":
                opts["seed"]=model.settings(context.scene).seed
            root=rigs.create(context,key,points=points,configure=opts,
                             build=pipe.build if key=="PIPE" else cable.build,label=job.name)
            for index,match in connections:
                ports.bind(root,index,match)
        else:
            cfg=adapters.config(scratch.detailkit_arch,key,opts)
            root=arch.create(context,cfg,points=points,bindings=connections,label=job.name)
        if payload.get("open_end"):
            root["detailkit_endpoint_hint"]=payload["open_end"]
        try:
            context.view_layer.update()
            if connections:
                if key in {"PIPE","CABLE"}:
                    native=(key,"ROUND" if key=="PIPE" else "CABLE",opts["diameter"],opts["diameter"])
                else:
                    native=arch.route_config(root.detailkit_arch)
                for index,match in connections:
                    fixed=ports.world(match)
                    actual=ports.get(root,"IN" if index==0 else "OUT")
                    if (not native or not actual or not ports.compatible(fixed,*native)
                            or (ports.world(ports.Match(root,actual)).point-fixed.point).length>.004
                            or ports.world(ports.Match(root,actual)).normal.dot(fixed.normal)>-.25):
                        raise ValueError(f"{job.name} did not meet socket {match.socket.key}.")
                root[LINKS]=payload.get("status","Connected at both ends" if len(connections)>1 else "Connected at one end")
            return root
        except Exception:
            delete_native(context,root)
            raise
    if job.kind=="DECAL":
        index=assets.select_decal(context.scene,payload["asset"])
        texture=context.scene.detailkit_decal_assets[index].texture
        return projection.create(context,payload["site"],payload["spec"],payload["patch"],texture)
    if job.kind=="SIGN":
        cfg=scratch.detailkit_decal.sign
        signs.preset(cfg,payload["sign"])
        cfg.text,cfg.size=payload["text"],payload["size"]
        cfg.padding=cfg.size*.24
        cfg.border_width=cfg.size*.043
        site=payload["site"]
        if slot:=payload.get("target_slot"):
            site=replace(site,target=slots[slot])
        return signs.create(context,site,payload["spec"],cfg)
    raise ValueError("Unexpected Environment generation job.")


def apply_props(context,jobs,label=None):
    stack=jobs[0].kind=="STACK"
    if stack:
        items=jobs[0].payload["placements"]
    else:
        items=[job.payload["placement"] for job in jobs]
    owner=placement.create_group(context,"STACK" if stack else "SURFACE",
                                 placement.draft(context.scene,"STACK" if stack else "SURFACE"),
                                 label or (jobs[0].name if stack else jobs[0].zone.row.name+" · Props"))
    try:
        cfg=owner.detailkit_placement_settings
        cfg.copy_mode='LINKED'
        cfg.source_mode='LIBRARY'
        cfg.sources.clear()
        cfg.target=None
        cfg.faces.clear()
        cfg.stamps.clear()
        cfg.paths.clear()
        for source in dict.fromkeys(p.asset.source for p in items):
            cfg.sources.add().object=source
        placement.replace(owner,items)
        return owner
    except Exception:
        placement.delete(owner)
        raise


def staged_jobs(context,key,jobs,scratch,dest,created,result):
    groups={}
    for job in jobs:
        if job.kind=="PROP":
            groups.setdefault((job.payload.get("group") or job.rule,job.zone.row.uid),[]).append(job)
            continue
        if job.kind=="STACK":
            root=apply_props(context,[job])
            created.append(root)
            relocate(root,dest)
            root[model.ROLE]=job.rule
            continue
        slots={}
        tasks=job.children if job.children else [job]
        start=len(created)
        try:
            for child in tasks:
                root=apply_native(context,child,scratch,slots)
                created.append(root)
                relocate(root,dest)
                root[model.ROLE]=job.rule
                if slot:=child.payload.get("slot"):
                    slots[slot]=root
        except ValueError as error:
            for partial in reversed(created[start:]):
                delete_native(context,partial)
            del created[start:]
            result.accepted[key]-=1
            result.rejected["Generator validation"]+=1
            result.notes.append(str(error))
    for related in groups.values():
        label=related[0].payload.get("group")
        root=apply_props(context,related,label=label)
        created.append(root)
        relocate(root,dest)
        root[model.ROLE]=related[0].rule
        if label:
            root[model.ROLES]=" ".join(dict.fromkeys(job.rule for job in related))


def commit(context,result,replace_layers):
    """Stage all new geometry before replacing live output. Leave empty or blocked layers intact."""
    eligible=[(model.layer(model.settings(context.scene),key),jobs) for key,jobs in result.jobs.items() if jobs]
    if not eligible:
        return 0
    scratch=bpy.data.objects.new("Environment generation settings",None)
    selected=tuple(obj.name for obj in context.selected_objects)
    active=context.view_layer.objects.active
    active_name=active.name if active else None
    transaction=[]
    try:
        for layer,jobs in eligible:
            if not layer or layer.locked:
                continue
            existing=owned_roots(context.scene,layer) if replace_layers else []
            collection=bpy.data.collections.new("Environment staging")
            context.scene.collection.children.link(collection)
            made=[]
            transaction.append((layer,existing,collection,made))
            staged_jobs(context,layer.key,jobs,scratch,collection,made,result)
        for layer,existing,stage,made in transaction:
            if not made:
                continue
            dest=layer_collection(context.scene,layer)
            for obj in existing:
                if len(obj.users_scene)>1:
                    release(context,layer,[obj])
                else:
                    delete_native(context,obj)
            prune(layer)
            for root in made:
                relocate(root,dest)
                ref=layer.roots.add()
                ref.object=root
                root[model.OWNER]=layer.uid
            layer.summary=f"{len(owned_roots(context.scene,layer))} editable controllers"
        return sum(len(made) for _,_,_,made in transaction)
    except Exception:
        for _,_,_,made in reversed(transaction):
            for root in reversed(made):
                if not root.get(model.OWNER):
                    delete_native(context,root)
        raise
    finally:
        bpy.data.objects.remove(scratch)
        for _,_,stage,_ in transaction:
            if not stage.objects and not stage.children:
                bpy.data.collections.remove(stage)
        context.view_layer.update()
        for obj in context.selected_objects:
            obj.select_set(False)
        for name in selected:
            obj=context.view_layer.objects.get(name)
            if obj and obj.visible_get(view_layer=context.view_layer):
                obj.select_set(True)
        if active_name:
            context.view_layer.objects.active=context.view_layer.objects.get(active_name)


def remove_inactive_details(context,layers,recipe,density):
    """Discard tier-only output when the user confirms replacement at a lower density."""
    inactive={rule["id"] for rule in recipe["rules"] if rule.get("tier",1)>model.density_tier(density)}
    if not inactive:
        return 0
    removed=0
    for layer in layers:
        for root in owned_roots(context.scene,layer):
            roles=set(root.get(model.ROLES,root.get(model.ROLE,"")).split())
            if roles and roles<=inactive and len(root.users_scene)==1:
                delete_native(context,root)
                removed+=1
        prune(layer)
        layer.summary=f"{len(owned_roots(context.scene,layer))} editable controllers"
    return removed


def prune(layer):
    for index in range(len(layer.roots)-1,-1,-1):
        root=layer.roots[index].object
        if not root or root.get(model.OWNER)!=layer.uid:
            layer.roots.remove(index)


def release(context,layer,roots):
    dest=rigs.collection_for(context.scene)
    for root in roots:
        for obj in members(root):
            if obj.name not in dest.objects:
                dest.objects.link(obj)
            if layer.collection and obj.name in layer.collection.objects:
                layer.collection.objects.unlink(obj)
        if model.OWNER in root:
            del root[model.OWNER]
    prune(layer)


def forget_layer(context,layer):
    for root in owned_roots(context.scene,layer):
        if len(root.users_scene)>1:
            release(context,layer,[root])
        else:
            delete_native(context,root)
    prune(layer)
    if layer.collection and not layer.collection.objects and not layer.collection.children and layer.collection.users<=1:
        bpy.data.collections.remove(layer.collection)
    layer.summary=""


def ordinary_objects(context,layer):
    stage=[]
    destination=context.scene.collection
    dg=context.evaluated_depsgraph_get()
    try:
        for root in owned_roots(context.scene,layer):
            for obj in members(root):
                if obj.type not in {"CURVE","MESH","FONT"} or obj.type=='CURVE' and obj.hide_render:
                    continue
                # Font curves retain editable lettering; other native geometry becomes sampled meshes.
                evaluated=obj.evaluated_get(dg)
                if obj.type=='FONT':
                    data=obj.data.copy()
                else:
                    data=bpy.data.meshes.new_from_object(evaluated,preserve_all_data_layers=True,depsgraph=dg)
                if data is None:
                    continue
                for key in list(data.keys()):
                    if key.startswith("detailkit_"):
                        del data[key]
                for i, slot in enumerate(evaluated.material_slots):
                    if i<len(data.materials):
                        data.materials[i]=slot.material
                copied=bpy.data.objects.new(rigs.editable_name(obj.name),data)
                destination.objects.link(copied)
                copied.matrix_world=evaluated.matrix_world
                stage.append(copied)
        if not stage:
            raise ValueError("This layer has no geometry to convert.")
        forget_layer(context,layer)
    except Exception:
        for obj in stage:
            data=obj.data
            kind=obj.type
            bpy.data.objects.remove(obj,do_unlink=True)
            if data.users==0:
                (bpy.data.meshes if kind=='MESH' else bpy.data.curves).remove(data)
        raise
    return len(stage)

