# SPDX-License-Identifier: GPL-3.0-or-later
from math import cos,pi,sin

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from ..geometry import frame

_states={}
_handler=None
_shader=None


def _image_shader():
    global _shader
    if _shader is None:
        interface=gpu.types.GPUStageInterfaceInfo("detailkit_decal_uv")
        interface.smooth('VEC2',"imageUV")
        info=gpu.types.GPUShaderCreateInfo()
        info.vertex_in(0,'VEC3',"pos")
        info.vertex_in(1,'VEC2',"uv")
        info.vertex_out(interface)
        info.fragment_out(0,'VEC4',"fragColor")
        info.push_constant('MAT4',"ModelViewProjectionMatrix")
        info.push_constant('VEC4',"tint")
        info.push_constant('INT',"useMask")
        info.sampler(0,'FLOAT_2D',"decalImage")
        info.sampler(1,'FLOAT_2D',"maskImage")
        info.vertex_source("void main(){imageUV=uv;gl_Position=ModelViewProjectionMatrix*vec4(pos,1.0);}")
        info.fragment_source("""
            void main(){
                vec4 tex=texture(decalImage,imageUV);
                if(useMask!=0){tex.a*=dot(texture(maskImage,imageUV).rgb,vec3(.2126,.7152,.0722));}
                fragColor=vec4(tex.rgb*tint.rgb,tex.a*tint.a);
            }
        """)
        _shader=gpu.shader.create_from_info(info)
    return _shader


def line(points,color):
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.bind()
    shader.uniform_float("color",color)
    batch_for_shader(shader,'LINE_STRIP',{"pos":points}).draw(shader)


def image(patch,look):
    shader=_image_shader()
    shader.bind()
    shader.uniform_float("ModelViewProjectionMatrix",gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
    shader.uniform_float("tint",(*look.tint,max(.01,look.opacity)*.94))
    texture=gpu.texture.from_image(look.image)
    shader.uniform_sampler("decalImage",texture)
    shader.uniform_sampler("maskImage",gpu.texture.from_image(look.mask) if look.mask else texture)
    shader.uniform_int("useMask",(int(bool(look.mask)),))
    if not hasattr(patch,"preview_batch"):
        patch.preview_batch=batch_for_shader(shader,'TRIS',{"pos":patch.vertices,"uv":patch.uv},indices=patch.triangles())
    patch.preview_batch.draw(shader)


def draw():
    context=bpy.context
    if not context.area:
        return
    state=_states.get(context.area.as_pointer())
    if state is None:
        return
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('ALPHA')
    try:
        for item in state.items:
            if item.texture:
                try:
                    image(item.patch,item.texture)
                except (RuntimeError,ValueError) as error:
                    state.preview_error=str(error)
                    line(item.outline(),(1,.42,.18,1))
        if state.hover:
            item=state.hover
            if item.texture:
                try:
                    image(item.patch,item.texture)
                except (RuntimeError,ValueError) as error:
                    # Keep cursor feedback available if a GPU backend cannot sample this image.
                    state.preview_error=str(error)
            color=(1,.42,.18,1) if state.preview_error or item.patch.coverage<.99 else (.41,.94,.84,.96)
            line(item.outline(),color)
        if state.failed_outline:
            line(state.failed_outline,(1,.26,.14,.98))
        if state.circle:
            site,radius,erase=state.circle
            u,v=frame(site.normal,site.horizontal)
            center=site.point+site.normal*.008
            line([center+radius*(cos(i*pi/32)*u+sin(i*pi/32)*v) for i in range(65)],
                 (1,.29,.19,1) if erase else (.36,.95,.81,1))
    finally:
        gpu.state.blend_set('NONE')
        gpu.state.depth_test_set('NONE')


def begin(area,state):
    _states[area.as_pointer()]=state


def end(area):
    _states.pop(area.as_pointer(),None)
    area.tag_redraw()


def register():
    global _handler
    if not bpy.app.background:
        _handler=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_VIEW')


def unregister():
    global _handler,_shader
    if _handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handler,'WINDOW')
        _handler=None
    _states.clear()
    _shader=None
