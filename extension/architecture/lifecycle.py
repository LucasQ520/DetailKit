# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import dataclass

import bpy
from mathutils import Matrix,Vector

from .. import pipe, ports, rigs
from ..geometry import EPSILON,UP
from . import drain,equipment,micro,patterns,schema,structures,vent
from .mesh import palette,trim_modifier

BUILDERS={'VENT':vent.build,'DRAIN':drain.build,'STRUCTURE':structures.build,
          'UTILITY':equipment.build,'MICRO':micro.build}


@dataclass
class Plan:
    geometry: object
    sockets: list
    colors: tuple
    bevel: float
    cutter: object=None


def plan(c,routes=()):
    component=schema.COMPONENTS.get(c.component)
    if not component:
        raise ValueError("Choose a component to generate.")
    result=Plan(*BUILDERS[component.category](c,c.component,routes))
    if not result.geometry.faces:
        raise ValueError("The geometry has no faces. Check the dimensions and path.")
    return result


def roots(scene):
    return [ref.object for ref in scene.detailkit_arch_objects if ref.object and ref.object.get(schema.TAG)
            and ref.object.name in scene.objects]


def active(context):
    obj=context.active_object
    if obj and obj.get(schema.PART) and obj.parent and obj in parts(obj.parent):
        obj=obj.parent
    return obj if obj and obj in roots(context.scene) else None


def parts(root):
    return [row.object for row in root.detailkit_arch_parts if row.object and row.object.parent==root
            and row.object.get(schema.PART) and row.object.get(schema.PART)!='CUTTER']


def mark(scene,root):
    refs=scene.detailkit_arch_objects
    for i in range(len(refs)-1,-1,-1):
        if refs[i].object is None:
            refs.remove(i)
    refs.add().object=root


def unmark(scene,root):
    refs=scene.detailkit_arch_objects
    for i in range(len(refs)-1,-1,-1):
        if refs[i].object==root:
            refs.remove(i)


def remove(obj):
    for child in list(obj.children):
        location=child.matrix_world.copy()
        child.parent=None
        child.matrix_world=location
    kind,data=obj.type,obj.data
    bpy.data.objects.remove(obj,do_unlink=True)
    if data and data.users==0 and data.get(schema.DATA):
        (bpy.data.curves if kind=='CURVE' else bpy.data.meshes).remove(data)


def data_mesh(label,geometry,mats):
    m=geometry.mesh(label,mats)
    m[schema.DATA]=True
    return m


def change_mesh(obj,mesh):
    previous=obj.data
    obj.data=mesh
    if previous and previous.users==0 and previous.get(schema.DATA):
        bpy.data.meshes.remove(previous)


def expose(context,objects):
    if not objects:
        return
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        if obj.name in context.view_layer.objects:
            obj.select_set(True)
    context.view_layer.objects.active=objects[-1]


def route_config(c):
    key=c.component
    if key in {'RECT_DUCT','ROUND_DUCT'}:
        shape='RECT' if key=='RECT_DUCT' else 'ROUND'
        return 'DUCT',shape,c.width,c.width if shape=='ROUND' else c.height
    if key=='DRAIN_CHANNEL':
        return 'DRAIN','CHANNEL',c.width,c.depth
    if key=='DOWNSPOUT':
        return 'DRAIN',c.profile,c.width,c.width if c.profile=='ROUND' else c.height
    return None


def lead(points,root,configuration):
    if not configuration:
        return points
    points=list(points)
    for index in (0,-1):
        end=points[index]
        neighbor=points[1 if index==0 else -2]
        control_index=index if index==0 else len(root.data.splines[0].points)-1
        forward=ports.guide(root,control_index,configuration)
        if forward is None:
            continue
        prev=(neighbor-end).normalized()
        cosine=prev.dot(forward)
        if -.2<cosine<.999:
            distance=min(max(configuration[-2:])*.72,(neighbor-end).length*.31)
            points.insert(1 if index==0 else len(points)-1,end+forward*distance)
    return points


def read_paths(obj):
    c=obj.detailkit_arch
    if not obj.data.splines:
        raise ValueError("The generator path has no splines.")
    result=[]
    for i,spline in enumerate(obj.data.splines):
        if c.component in {'RECT_DUCT','ROUND_DUCT','DOWNSPOUT','DRAIN_CHANNEL'} and spline.type=='POLY':
            points=[p.co.xyz for p in spline.points]
            if len(points)<2 or spline.use_cyclic_u:
                raise ValueError("Use an open route with at least two points.")
            if i==0:
                points=lead(points,obj,route_config(c))
            radius=max(c.radius,c.width*.56) if c.component in {'RECT_DUCT','ROUND_DUCT'} else c.radius
            points,_=pipe.round_corners(_clean(points),radius)
        else:
            points,_=pipe.read_spline(spline,0 if c.component in {'HANDRAIL','FENCE','SAFETY_RAIL'} else c.radius)
        result.append(points)
    return result


def _clean(points):
    valid=[]
    for point in points:
        if not valid or (point-valid[-1]).length>EPSILON:
            valid.append(point)
    if len(valid)<2:
        raise ValueError("The route needs at least two distinct points.")
    return valid


def default_route(c):
    if c.component=='DOWNSPOUT':
        return [(0,0,c.length),(0,0,c.radius*.82),(c.radius*1.35,0,0)]
    return [(0,0,0),(c.length,0,0)]


def managed_cutter(root):
    obj=root.detailkit_arch.cutter
    return obj if obj and obj.parent==root and obj.get(schema.PART)=='CUTTER' else None


def modifier_for(target,cutter):
    if target and cutter:
        return next((mod for mod in target.modifiers if mod.type=='BOOLEAN' and mod.object==cutter
                     and mod.name.startswith("DetailKit · Recess")),None)
    return None


def descoped_recess(root):
    c=root.detailkit_arch
    cutter=managed_cutter(root)
    if not cutter:
        return
    for target in bpy.data.objects:
        mod=modifier_for(target,cutter)
        if mod:
            target.modifiers.remove(mod)
    c.cutter=None
    remove(cutter)


def apply_recess(context,root,result=None):
    c=root.detailkit_arch
    target=c.recess_target
    if not target or target.type!='MESH' or target==root or target.get(schema.PART) or target.get(schema.TAG):
        raise ValueError("Choose a plain mesh as the recess target.")
    if result is None:
        result=plan(c,read_paths(root) if root[schema.TAG]=='PATH' else ())
    if result.cutter is None:
        raise ValueError("This component has no recessed footprint.")
    old=managed_cutter(root)
    if old:
        for previous in bpy.data.objects:
            if previous!=target:
                mod=modifier_for(previous,old)
                if mod:
                    previous.modifiers.remove(mod)
    mesh=data_mesh(root.name+" · Recess volume",result.cutter,[])
    if old:
        change_mesh(old,mesh)
        cutter=old
    else:
        cutter=bpy.data.objects.new(root.name+" · Recess cutter",mesh)
        root.users_collection[0].objects.link(cutter)
        cutter.parent=root
        cutter[schema.PART]='CUTTER'
        cutter.hide_render=True
        cutter.hide_select=True
        cutter.display_type='WIRE'
        c.cutter=cutter
    modifier=modifier_for(target,cutter)
    if modifier is None:
        modifier=target.modifiers.new("DetailKit · Recess",'BOOLEAN')
    modifier.operation='DIFFERENCE'
    modifier.solver='EXACT'
    modifier.object=cutter
    if cutter.name in context.view_layer.objects:
        cutter.hide_set(True)
    return cutter


def generated_mesh(root,result):
    c=root.detailkit_arch
    mats=palette(c,*result.colors)
    if c.component=='LIGHT_FIXTURE' and c.accent is None:
        shader=mats[2].node_tree.nodes.get("Principled BSDF")
        shader.inputs['Emission Color'].default_value=(*mats[2].diffuse_color[:3],1)
        shader.inputs['Emission Strength'].default_value=.31
    return data_mesh(root.name+" · Generated Mesh",result.geometry,mats)


def set_path_mesh(root,mesh,bevel):
    previous=parts(root)
    if previous:
        body=previous[0]
        change_mesh(body,mesh)
    else:
        body=bpy.data.objects.new(root.name+" · Geometry",mesh)
        root.users_collection[0].objects.link(body)
        body.parent=root
        body[schema.PART]='BODY'
        root.detailkit_arch_parts.add().object=body
    trim_modifier(body,bevel,root.detailkit_arch.detail=='HIGH')


def set_array(context,root,result):
    matrices=list(patterns.matrices(context,root,root.detailkit_arch))
    if not matrices:
        raise ValueError("No repeat sites found. Check selected elements and spacing.")
    mesh=generated_mesh(root,result)
    refs=root.detailkit_arch_parts
    previous=parts(root)
    created=[]
    try:
        for i,matrix in enumerate(matrices,1):
            obj=bpy.data.objects.new(f"{root.name} · {i:03}",mesh)
            created.append(obj)
            root.users_collection[0].objects.link(obj)
            obj.parent=root
            obj.matrix_parent_inverse=matrix
            obj.matrix_basis=Matrix.Identity(4)
            obj[schema.PART]='REPEAT'
            trim_modifier(obj,result.bevel,root.detailkit_arch.detail=='HIGH')
    except Exception:
        for obj in created:
            remove(obj)
        raise
    refs.clear()
    for obj in created:
        refs.add().object=obj
    for obj in previous:
        remove(obj)
    for i,obj in enumerate(created,1):
        obj.name=f"{root.name} · {i:03}"


def assemble(context,root,result):
    mode=root[schema.TAG]
    if mode=='ARRAY':
        set_array(context,root,result)
        return
    mesh=generated_mesh(root,result)
    if mode=='PATH':
        set_path_mesh(root,mesh,result.bevel)
    else:
        change_mesh(root,mesh)
        trim_modifier(root,result.bevel,root.detailkit_arch.detail=='HIGH')
    ports.update(root,result.sockets)
    if managed_cutter(root):
        if root.detailkit_arch.recess_target:
            apply_recess(context,root,result)
        else:
            descoped_recess(root)


def regenerate(context,root):
    c=root.detailkit_arch
    mode=root[schema.TAG]
    warnings=[]
    if mode=='PATH':
        config=route_config(c)
        if config:
            with ports.rebase(root,config) as warnings:
                result=plan(c,read_paths(root))
                assemble(context,root,result)
        else:
            assemble(context,root,plan(c,read_paths(root)))
    else:
        result=plan(c)
        if mode=='PART':
            for binding in root.detailkit_port_bindings:
                own=next((info for info in result.sockets if info.key==binding.own_key),None)
                match=ports.resolve(binding,(own.family,own.profile,own.width,own.height)) if own else None
                if not match:
                    warnings.append(binding.owner_name+" / "+binding.key)
                    continue
                matrix=ports.fit_matrix(own,match,root.matrix_world.to_scale())
                root.matrix_world=matrix
        assemble(context,root,result)
    context.view_layer.update()
    return warnings


def create(context,c,*,points=None,source=None,matrix=None,style=None,kind=None,
           bindings=(),match=None,label=None):
    source_spec=schema.COMPONENTS.get(c.component)
    if not source_spec:
        raise ValueError("Choose an architectural component first.")
    mode=kind or ('PATH' if source_spec.path else 'PART')
    label=label or ("DetailKit "+source_spec.name+(" Pattern" if mode=='ARRAY' else ""))
    if mode=='PATH':
        if source:
            origin,data=rigs.copy_curve(source)
        else:
            points=_clean([Vector(p) for p in (points if points is not None else default_route(c))])
            origin=points[0]
            from ..geometry import curve_data
            data=curve_data(label+" · Path",[[point-origin for point in points]])
        data[schema.DATA]=True
        root=bpy.data.objects.new(label,data)
        root.location=origin
        root.hide_render=True
        root.display_type='WIRE'
        root.show_in_front=True
    elif mode=='ARRAY':
        root=bpy.data.objects.new(label,None)
        root.empty_display_type='PLAIN_AXES'
        root.empty_display_size=.12
    else:
        data=bpy.data.meshes.new(label)
        data[schema.DATA]=True
        root=bpy.data.objects.new(label,data)
    root[schema.TAG]=mode
    rigs.collection_for(context.scene).objects.link(root)
    schema.clone(c,root.detailkit_arch)
    if style:
        for prop,value in style.items():
            setattr(root.detailkit_arch,prop,value)
    if matrix is not None:
        root.matrix_world=matrix
    elif mode!='PATH':
        root.location=context.scene.cursor.location
    try:
        for index,linked in bindings:
            ports.bind(root,index,linked)
        if match:
            source_port=plan(root.detailkit_arch).sockets[0]
            ports.bind(root,-1,match,source_port.key)
        context.view_layer.update()
        regenerate(context,root)
    except Exception:
        delete(context,root,unregistered=True)
        raise
    mark(context.scene,root)
    expose(context,[root])
    return root


def delete(context,root,unregistered=False):
    if not unregistered and root not in roots(context.scene):
        raise ValueError("Select a registered architectural generator.")
    owned=parts(root)
    root.detailkit_arch_parts.clear()
    descoped_recess(root)
    unmark(context.scene,root)
    if context.view_layer.objects.active==root or context.view_layer.objects.active in owned:
        context.view_layer.objects.active=None
    for obj in owned:
        remove(obj)
    remove(root)
    context.view_layer.update()


def duplicate(context,root):
    mode=root[schema.TAG]
    c=root.detailkit_arch
    source=root if mode=='PATH' else None
    matrix=root.matrix_world.copy() if mode!='PATH' else None
    clone=create(context,c,source=source,matrix=matrix,kind=mode,style={'recess_target':None})
    return clone


def editable(context,root):
    source=[root] if root[schema.TAG]=='PART' else parts(root)
    depsgraph=context.evaluated_depsgraph_get()
    made=[]
    for obj in source:
        data=bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph),preserve_all_data_layers=True,depsgraph=depsgraph)
        if schema.DATA in data:
            del data[schema.DATA]
        copy=bpy.data.objects.new(rigs.editable_name(obj.name),data)
        context.collection.objects.link(copy)
        copy.matrix_world=obj.matrix_world
        made.append(copy)
    expose(context,made)
    return made
