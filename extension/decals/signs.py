# SPDX-License-Identifier: GPL-3.0-or-later
from mathutils import Matrix, Vector

import bpy

from . import materials, model, projection

PRESETS = {
    'ROOM': ("204", .26, (.95,.92,.78), (.064,.080,.08), False, 'CENTER'),
    'WARNING': ("CAUTION\\nHIGH VOLTAGE", .17, (.035,.030,.017), (.94,.55,.055), False, 'CENTER'),
    'EQUIPMENT': ("PUMP 07\\nISOLATION VALVE", .15, (.84,.93,.91), (.041,.15,.18), False, 'LEFT'),
    'DIRECTION': ("EXIT  >", .22, (.87,.94,.87), (.046,.24,.135), False, 'CENTER'),
    'DOOR': ("STAFF ONLY", .18, (.91,.88,.74), (.085,.105,.13), False, 'CENTER'),
    'ID': ("UNIT 03 / A-C", .14, (.84,.90,.93), (.09,.13,.15), False, 'LEFT'),
}


def preset(settings, name):
    (settings.text, settings.size, settings.color, settings.background, settings.transparent,
     settings.align) = PRESETS[name]
    settings.padding = settings.size*.32
    settings.border_width = settings.size*.049
    settings.border = True


def estimate(settings):
    lines = settings.text.replace("\\n","\n").splitlines()
    return max(1,max(map(len,lines),default=1)) * settings.size*.61 + settings.padding*2, (
           max(1,len(lines))*settings.size*1.17 + settings.padding*2)


def rebuild(context, obj, site, spec, *, from_text=False):
    settings = obj.detailkit_decal
    sign = settings.sign
    text = settings.lettering
    if not text or text.parent != obj:
        curve = bpy.data.curves.new(obj.name + " · Editable lettering", 'FONT')
        curve[model.MESH_TAG] = True
        text = bpy.data.objects.new(obj.name + " · Editable lettering", curve)
        obj.users_collection[0].objects.link(text)
        text.parent = obj
        settings.lettering = text
    curve = text.data
    if from_text:
        sign.text = curve.body
    curve.body = sign.text.replace("\\n","\n")
    curve.font = sign.font or bpy.data.fonts.get("Bfont Regular") or next(font for font in bpy.data.fonts if font.filepath == "<builtin>")
    curve.size = sign.size
    curve.align_x = sign.align
    curve.fill_mode = 'BOTH'
    curve.materials.clear()
    curve.materials.append(materials.solid(sign.color,"Lettering"))
    text.location = (0,0,max(.00025,min(.001,spec.depth_step*.54)))
    u,v = projection.basis(site,spec.angle)
    matrix = Matrix((u,v,site.normal)).transposed().to_4x4()
    matrix.translation = site.point+site.normal*spec.lift
    model.set_plane(obj,site.target,matrix)
    model.attach(settings,site.target,site.point,site.normal,site.horizontal)
    context.view_layer.update()
    bb = text.bound_box
    low_x, high_x = min(v[0] for v in bb), max(v[0] for v in bb)
    low_y, high_y = min(v[1] for v in bb), max(v[1] for v in bb)
    text.location.x = -.5*(low_x+high_x)
    text.location.y = -.5*(low_y+high_y)
    width = max(.01,high_x-low_x)+2*sign.padding
    height = max(.01,high_y-low_y)+2*sign.padding
    x,y = width/2,height/2
    b = min(sign.border_width, x*.5, y*.5)
    vertices=[]
    faces=[]
    indices=[]

    def quad(left,bottom,right,top,z,index):
        first=len(vertices)
        vertices.extend(((left,bottom,z),(right,bottom,z),(right,top,z),(left,top,z)))
        faces.append(tuple(first+j for j in range(4)))
        indices.append(index)

    if not sign.transparent:
        quad(-x,-y,x,y,0,0)
    if sign.border:
        z = text.location.z*.65
        quad(-x,-y,x,-y+b,z,1)
        quad(-x,y-b,x,y,z,1)
        quad(-x,-y+b,-x+b,y-b,z,1)
        quad(x-b,-y+b,x,y-b,z,1)
    mesh = bpy.data.meshes.new(obj.name+" · Sign plate")
    mesh[model.MESH_TAG]=True
    mesh.from_pydata(vertices,[],faces)
    mesh.materials.append(materials.solid(sign.background,"Plate"))
    mesh.materials.append(materials.solid(sign.color,"Lettering"))
    for face,index in zip(mesh.polygons,indices):
        face.material_index=index
    mesh.update()
    model.own_mesh(obj,mesh)
    settings.project.width,settings.project.height = width,height
    settings.project.angle,settings.project.offset = spec.angle,spec.offset
    settings.project.layer,settings.project.depth_step = spec.layer,spec.depth_step


def create(context, site, spec, settings):
    if not settings.text.strip():
        raise ValueError("Enter the sign text before placing it.")
    label = settings.text.replace("\\n"," ").splitlines()[0][:26]
    obj = model.prepare_object(context,site.target,'SIGN',"Sign · "+label)
    try:
        model.clone(settings,obj.detailkit_decal.sign)
        rebuild(context,obj,site,spec)
        model.register_object(context.scene,obj)
    except Exception:
        child=obj.detailkit_decal.lettering
        if child:
            model._remove(child)
        model._remove(obj)
        raise
    return obj
