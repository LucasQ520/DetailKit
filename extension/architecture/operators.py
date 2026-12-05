# SPDX-License-Identifier: GPL-3.0-or-later
from math import radians

import bmesh
import bpy
import gpu
from bpy.props import EnumProperty
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix,Vector
from mathutils.geometry import intersect_line_plane

from .. import ports, viewport
from ..geometry import EPSILON,UP
from . import lifecycle,patterns,schema
from .mesh import X

CATEGORY_ITEMS=[(key,label,"") for key,label in schema.CATEGORIES.items()]


def category():
    return EnumProperty(items=CATEGORY_ITEMS,options={'SKIP_SAVE'})


def choose(context,key):
    spec=schema.COMPONENTS[key]
    schema.configure(schema.draft(context.scene,spec.category),key)
    return {'FINISHED'}


def choose_class(kind):
    cat=schema.CATEGORIES[kind]
    entries=[(key,item.name,"",item.icon,i) for i,(key,item) in enumerate(schema.COMPONENTS.items())
             if item.category==kind]
    return type("DKA_OT_choose_"+kind.lower(),(bpy.types.Operator,),{
        "__module__":__name__,
        "bl_idname":"detailkit.arch_choose_"+kind.lower(),
        "bl_label":"Choose "+cat+" Component",
        "bl_description":"Choose a component and load its dimension defaults",
        "bl_options":{'UNDO'},
        "__annotations__":{"component":EnumProperty(items=entries)},
        "execute":lambda self,context:choose(context,self.component),
    })


class DKA_OT_new(bpy.types.Operator):
    bl_idname="detailkit.arch_create"
    bl_label="Create Architectural Component"
    bl_options={'UNDO'}
    category: category()
    method: EnumProperty(items=[('CURSOR',"At 3D Cursor",""),('CURVE',"From Selected Curve",""),
                               ('REPEAT',"Generate Linked Pattern","")])

    def execute(self,context):
        if context.mode!='OBJECT':
            self.report({'ERROR'},"Return to Object Mode before creating geometry.")
            return {'CANCELLED'}
        c=schema.draft(context.scene,self.category)
        spec=schema.COMPONENTS.get(c.component)
        if not spec:
            self.report({'ERROR'},"Choose a component to create.")
            return {'CANCELLED'}
        source=None
        matrix=None
        kind=None
        if self.method=='CURVE':
            source=context.active_object
            if not spec.path or not source or source.type!='CURVE' or not source.select_get():
                self.report({'ERROR'},"Select an open Poly or Bézier curve and a path component.")
                return {'CANCELLED'}
        elif self.method=='REPEAT':
            if not spec.repeat:
                self.report({'ERROR'},"Choose a repeatable fastener or hinge.")
                return {'CANCELLED'}
            kind='ARRAY'
            if c.array_mode=='GRID':
                matrix=Matrix.Translation(context.scene.cursor.location)
            else:
                if not c.repeat_target:
                    self.report({'ERROR'},"Capture a source curve, edges, faces, or borders.")
                    return {'CANCELLED'}
                matrix=Matrix.Translation(c.repeat_target.matrix_world.translation)
        elif not spec.path:
            matrix=patterns.pose(context.scene.cursor.location,UP,X,c.angle)
        try:
            obj=lifecycle.create(context,c,source=source,matrix=matrix,kind=kind)
        except ValueError as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        if spec.category=='DRAIN' and c.component in {'FLOOR_DRAIN','DRAIN_CHANNEL','MANHOLE','INSPECTION_COVER'}:
            self.report({'INFO'},"This component sits in a recess. Set a recess target under Editing.")
        else:
            self.report({'INFO'},"Created "+obj.name+".")
        return {'FINISHED'}


class DKA_OT_capture(bpy.types.Operator):
    bl_idname="detailkit.arch_capture_pattern"
    bl_label="Capture Repeat Target"
    bl_description="Capture the active curve, selected mesh edges or faces, or a mesh boundary"
    bl_options={'UNDO'}

    def execute(self,context):
        c=schema.draft(context.scene,'MICRO')
        mode=c.array_mode
        target=context.active_object
        wanted='CURVE' if mode=='CURVE' else 'MESH'
        if not target or target.type!=wanted:
            self.report({'ERROR'},"Make the target "+wanted.lower()+" active.")
            return {'CANCELLED'}
        if mode in {'EDGES','FACES'} and context.mode!='EDIT_MESH':
            self.report({'ERROR'},"Select "+("edges" if mode=='EDGES' else "faces")+" in Mesh Edit Mode, then Capture.")
            return {'CANCELLED'}
        selected=[]
        if context.mode=='EDIT_MESH' and wanted=='MESH':
            bm=bmesh.from_edit_mesh(target.data)
            elements=bm.edges if mode=='EDGES' else bm.faces
            elements.index_update()
            selected=[item.index for item in elements if item.select and not item.hide]
            if not selected:
                self.report({'ERROR'},"Select visible mesh elements before capturing.")
                return {'CANCELLED'}
        c.repeat_target=target
        c.selection.clear()
        for index in selected:
            c.selection.add().index=index
        self.report({'INFO'},f"Captured {len(selected)} mesh elements." if selected else "Captured "+target.name+".")
        return {'FINISHED'}


class DKA_OT_action(bpy.types.Operator):
    bl_idname="detailkit.arch_action"
    bl_label="Edit Architectural Generator"
    bl_options={'UNDO'}
    action: EnumProperty(items=[(key,label,"") for key,label in (
        ('REGEN',"Regenerate"),('PATH',"Edit Path"),('SELECT',"Select Results"),
        ('COPY',"Editable Mesh Copy"),('DUPLICATE',"Duplicate Generator"),('DELETE',"Delete Generator"),
        ('RECESS',"Add or Update Recess"),('CLEAR_RECESS',"Remove Recess"),('DETACH',"Clear Connections"),
    )])

    def invoke(self,context,event):
        if self.action=='DELETE':
            return context.window_manager.invoke_confirm(self,event)
        return self.execute(context)

    def execute(self,context):
        root=lifecycle.active(context)
        if context.mode!='OBJECT' or not root:
            self.report({'ERROR'},"Select an architectural generator in Object Mode.")
            return {'CANCELLED'}
        try:
            if self.action=='PATH':
                if root.get(schema.TAG)!='PATH':
                    raise ValueError("This generator does not use an editable path.")
                lifecycle.expose(context,[root])
                return bpy.ops.object.mode_set(mode='EDIT')
            if self.action=='REGEN':
                issues=lifecycle.regenerate(context,root)
                if issues:
                    self.report({'WARNING'},"Kept last locations for unresolved connections: "+", ".join(issues))
            elif self.action=='SELECT':
                lifecycle.expose(context,lifecycle.parts(root) or [root])
            elif self.action=='COPY':
                self.report({'INFO'},f"Created {len(lifecycle.editable(context,root))} editable meshes.")
            elif self.action=='DUPLICATE':
                lifecycle.duplicate(context,root)
            elif self.action=='DELETE':
                lifecycle.delete(context,root)
            elif self.action=='RECESS':
                lifecycle.apply_recess(context,root)
                context.view_layer.update()
            elif self.action=='CLEAR_RECESS':
                lifecycle.descoped_recess(root)
                root.detailkit_arch.recess_target=None
                context.view_layer.update()
            elif self.action=='DETACH':
                root.detailkit_port_bindings.clear()
        except (ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class DKA_OT_interact(bpy.types.Operator):
    bl_idname="detailkit.arch_interact"
    bl_label="Draw or Place Component"
    bl_description="Draw an editable path or preview a component against a surface"
    bl_options={'UNDO'}
    category: category()

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT' and context.area and context.area.type=='VIEW_3D'

    def invoke(self,context,event):
        self.settings=schema.draft(context.scene,self.category)
        self.component=schema.COMPONENTS.get(self.settings.component)
        if not self.component:
            self.report({'ERROR'},"Choose a component before placing it.")
            return {'CANCELLED'}
        self.area=context.area
        if len(context.space_data.region_quadviews):
            self.report({'ERROR'},"Exit Quad View before drawing.")
            return {'CANCELLED'}
        self.path=self.component.path
        self.region=next(r for r in self.area.regions if r.type=='WINDOW')
        self.view=context.space_data.region_3d
        self.workspace=context.workspace
        self.cursor=context.scene.cursor.location.copy()
        self.points=[]
        self.anchors=[]
        self.hover=None
        self.preview_matrix=None
        self.hover_port=None
        self.guides=[]
        self.matches=[]
        self.mesh_data=None
        self.socket=None
        self.angle=self.settings.angle
        self.snapping=context.scene.detailkit_snap_ports
        try:
            if self.path:
                self.configuration=lifecycle.route_config(self.settings)
            else:
                plan=lifecycle.plan(self.settings)
                self.mesh_data=plan.geometry
                if plan.sockets:
                    self.socket=plan.sockets[0]
                s=self.socket
                self.configuration=(s.family,s.profile,s.width,s.height) if s else None
        except ValueError as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.get_matches(context)
        self.handler=bpy.types.SpaceView3D.draw_handler_add(self.paint,(),'WINDOW','POST_VIEW')
        self.update_status()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def get_matches(self,context):
        self.matches=ports.candidates(context,*self.configuration) if self.configuration and self.snapping else []

    def update_status(self):
        text=("Click: add a point  ·  Enter: generate  ·  Backspace: remove  ·  Esc: cancel" if self.path
              else "Move: preview  ·  Click: place  ·  Q/E: rotate  ·  Esc: cancel")
        if self.configuration:
            text+="  ·  S: snap "+("on" if self.snapping else "off")
        if self.hover_port:
            text+="  ·  "+self.hover_port.owner.name+" / "+self.hover_port.socket.key
        self.workspace.status_text_set(text)

    def paint(self):
        if bpy.context.region!=self.region:
            return
        if self.matches:
            ports.draw(self.matches,self.hover_port)
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind()
        if self.path:
            pts=self.points+([self.hover] if self.hover is not None else [])
            shader.uniform_float("color",(.22,.91,.78,1))
            if len(pts)>1:
                batch_for_shader(shader,'LINE_STRIP',{"pos":pts}).draw(shader)
            if pts:
                gpu.state.point_size_set(8)
                try:
                    batch_for_shader(shader,'POINTS',{"pos":pts}).draw(shader)
                finally:
                    gpu.state.point_size_set(1)
        elif self.preview_matrix is not None:
            if not self.guides:
                self.guides=batch_for_shader(shader,'TRIS',{"pos":self.mesh_data.vertices},
                                            indices=self.mesh_data.triangles())
            gpu.state.blend_set('ALPHA')
            gpu.state.depth_test_set('LESS_EQUAL')
            try:
                with gpu.matrix.push_pop():
                    gpu.matrix.multiply_matrix(self.preview_matrix)
                    shader.uniform_float("color",(.18,.76,.67,.38))
                    self.guides.draw(shader)
            finally:
                gpu.state.depth_test_set('NONE')
                gpu.state.blend_set('NONE')

    def cleanup(self):
        if self.handler:
            bpy.types.SpaceView3D.draw_handler_remove(self.handler,'WINDOW')
            self.handler=None
        self.workspace.status_text_set(None)
        self.area.tag_redraw()

    def cancel(self,context):
        self.cleanup()

    def pointer(self,context,event):
        xy=viewport.position(self.area,self.region,event)
        self.hover=None
        self.preview_matrix=None
        self.hover_port=None
        if xy is None:
            return
        if self.matches:
            self.hover_port=ports.nearest(self.matches,self.region,self.view,xy)
        if self.hover_port:
            found=ports.world(self.hover_port)
            self.hover=found.point
            if not self.path:
                self.preview_matrix=ports.fit_matrix(self.socket,found)
            return
        origin,direction=viewport.ray(self.region,self.view,xy)
        hit,p,normal,*_=context.scene.ray_cast(context.evaluated_depsgraph_get(),origin,direction)
        if not hit:
            plane=self.view.view_rotation@UP if self.path else UP
            p=intersect_line_plane(origin,origin+direction,self.cursor,plane)
            normal=UP
            if p is None and not self.path:
                p=intersect_line_plane(origin,origin+direction,self.cursor,self.view.view_rotation@UP)
        if p is None:
            return
        self.hover=p+normal*self.settings.offset
        if not self.path:
            self.preview_matrix=patterns.pose(self.hover,normal,self.view.view_rotation@X,self.angle)

    def finish(self,context):
        self.cleanup()
        try:
            root=lifecycle.create(context,self.settings,
                points=self.points if self.path else None,matrix=None if self.path else self.preview_matrix,
                bindings=enumerate(self.anchors) if self.path else (),
                match=self.hover_port if not self.path else None)
        except (ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},"Created "+root.name+".")
        return {'FINISHED'}

    def modal(self,context,event):
        if context.area!=self.area or context.mode!='OBJECT':
            self.cleanup()
            return {'CANCELLED'}
        if event.type=='MOUSEMOVE':
            self.pointer(context,event)
            self.update_status()
            self.area.tag_redraw()
            return {'PASS_THROUGH'}
        if event.value!='PRESS':
            return {'PASS_THROUGH'}
        if event.type in {'ESC','RIGHTMOUSE'}:
            self.cleanup()
            return {'CANCELLED'}
        if event.type=='S' and self.configuration:
            self.snapping=not self.snapping
            self.get_matches(context)
        elif event.type in {'Q','E'} and not self.path:
            self.angle+=radians(15 if event.type=='E' else -15)
        elif event.type=='BACK_SPACE' and self.path:
            if self.points:
                self.points.pop()
                self.anchors.pop()
        elif event.type in {'RET','NUMPAD_ENTER'} and self.path:
            if len(self.points)<2:
                self.report({'WARNING'},"Click at least two distinct route points.")
                return {'RUNNING_MODAL'}
            return self.finish(context)
        elif event.type=='LEFTMOUSE' and not (event.alt or event.ctrl or event.shift or event.oskey):
            self.pointer(context,event)
            if self.path and self.hover is not None and (not self.points or (self.hover-self.points[-1]).length>EPSILON):
                self.points.append(self.hover)
                self.anchors.append(self.hover_port)
                self.area.tag_redraw()
            elif not self.path and self.preview_matrix is not None:
                return self.finish(context)
            return {'RUNNING_MODAL'}
        else:
            return {'PASS_THROUGH'}
        self.pointer(context,event)
        self.update_status()
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}


CLASSES=tuple(choose_class(kind) for kind in schema.CATEGORIES)+(DKA_OT_new,DKA_OT_capture,DKA_OT_action,DKA_OT_interact)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
