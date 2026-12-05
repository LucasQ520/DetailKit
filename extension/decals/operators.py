# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import dataclass, replace
from math import cos, pi, radians, sin, sqrt
from random import Random
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras import view3d_utils
from bpy_extras.io_utils import ImportHelper
from mathutils import Vector

from .. import rigs
from ..geometry import frame
from ..placement.spatial import World
from . import library, materials, model, preview, projection, signs


@dataclass
class Candidate:
    site: projection.Site
    spec: projection.Spec
    patch: projection.Patch
    texture: object
    aspect: bool

    def outline(self):
        return outline(self.site,self.spec)


def outline(site,spec):
    u,v=projection.basis(site,spec.angle)
    point=site.point+site.normal*(spec.lift+.005)
    corners=((-1,-1),(1,-1),(1,1),(-1,1),(-1,-1))
    return [point+.5*x*spec.width*u+.5*y*spec.height*v for x,y in corners]


def select(context, objects):
    if not objects:
        return
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        if obj.name in context.view_layer.objects:
            obj.select_set(True)
    context.view_layer.objects.active=objects[-1]


def texture_from_scene(scene):
    settings=scene.detailkit_decal
    if settings.texture.image:
        return settings.texture
    asset=model.active_asset(scene)
    if asset is None:
        raise ValueError("Open Decal Library and choose or import an image. Add Starter Decals for examples.")
    return asset.texture


def stage_spec(obj, context, changes=(), texture=None):
    saved=obj.detailkit_decal
    site=projection.resolve(obj,context.evaluated_depsgraph_get())
    if obj[model.TAG]=='SIGN':
        spec=replace(projection.Spec.read(saved.project),**dict(changes))
        return site,spec,None,None
    texture=texture or saved.texture
    material=materials.build(texture)
    spec=replace(projection.Spec.read(saved.project,texture.image),**dict(changes))
    if saved.project.aspect and 'width' in dict(changes):
        spec=spec.fit(texture.image)
    target=projection.Projector(site.target,context.evaluated_depsgraph_get())
    patch=projection.project(site,spec,target)
    return site,spec,patch,material


def apply_update(context,obj,staged,*,from_text=False):
    site,spec,patch,material=staged
    if obj[model.TAG]=='SIGN':
        signs.rebuild(context,obj,site,spec,from_text=from_text)
    else:
        projection.apply(obj,site,spec,patch,material)


class DKD_OT_target(bpy.types.Operator):
    bl_idname="detailkit.decal_lock_target"
    bl_label="Lock Active Mesh"
    bl_description="Restrict the next placement or brush session to the active mesh"
    bl_options={'UNDO'}

    def execute(self,context):
        obj=context.active_object
        if not obj or obj.type!='MESH' or obj.get(model.TAG):
            self.report({'ERROR'},"Select the surface mesh you want to lock.")
            return {'CANCELLED'}
        context.scene.detailkit_decal.lock_target=obj
        return {'FINISHED'}


class DKD_OT_relink(bpy.types.Operator,ImportHelper):
    bl_idname="detailkit.decal_relink"
    bl_label="Relink Library Image"
    bl_description="Load a replacement for a missing image map in the selected library asset"
    bl_options={'UNDO'}
    field: EnumProperty(name="Map",items=[(key,key.replace('_',' ').title(),"")
                                         for key,_ in materials.MAPS],default='image')
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.webp;*.exr;*.tga;*.bmp",options={'HIDDEN'})

    def draw(self,context):
        self.layout.prop(self,"field")

    def execute(self,context):
        asset=model.active_asset(context.scene)
        if not asset:
            self.report({'ERROR'},"Select an asset in Decal Library.")
            return {'CANCELLED'}
        try:
            bitmap=library.open_image(self.filepath,pack=context.scene.detailkit_decal.pack_import)
            setattr(asset.texture,self.field,materials.role_image(bitmap,dict(materials.MAPS)[self.field]))
        except ValueError as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},"Library updated. Use Replace from Library on previously placed decals.")
        return {'FINISHED'}


class DKD_OT_sign_preset(bpy.types.Operator):
    bl_idname="detailkit.decal_sign_preset"
    bl_label="Sign Preset"
    bl_options={'UNDO'}
    preset: EnumProperty(items=[(key,label,"") for key,label in (
        ('ROOM',"Room Number"),('WARNING',"Warning Sign"),('EQUIPMENT',"Equipment Label"),
        ('DIRECTION',"Directional Sign"),('DOOR',"Door Label"),('ID',"Industrial ID"),
    )])

    def execute(self,context):
        settings=context.scene.detailkit_decal.sign
        signs.preset(settings,self.preset)
        return {'FINISHED'}


class DKD_OT_edit(bpy.types.Operator):
    bl_idname="detailkit.decal_edit"
    bl_label="Manage Decals"
    bl_options={'UNDO'}
    action: EnumProperty(items=[(key,label,"") for key,label in (
        ('APPLY',"Apply / Reproject"),('FORWARD',"Bring Forward"),('BACK',"Send Backward"),
        ('DUPLICATE',"Duplicate"),('REPLACE',"Replace from Library"),('SCALE',"Batch Scale"),
        ('OPACITY',"Batch Opacity"),('DELETE',"Delete Decals"),('TEXT',"Edit Lettering"),
        ('FIT_TEXT',"Fit Plate to Lettering"),
    )])

    def invoke(self,context,event):
        if self.action=='DELETE':
            return context.window_manager.invoke_confirm(self,event)
        return self.execute(context)

    def execute(self,context):
        targets=model.selected(context)
        if context.mode != 'OBJECT' or not targets:
            self.report({'ERROR'},"Select one or more managed decals in Object Mode.")
            return {'CANCELLED'}
        settings=context.scene.detailkit_decal
        action=self.action
        try:
            if action=='DELETE':
                context.view_layer.objects.active=None
                model.discard(context.scene,targets)
                context.view_layer.update()
                return {'FINISHED'}
            if action=='TEXT':
                obj=model.active(context)
                if not obj or obj[model.TAG]!='SIGN' or not obj.detailkit_decal.lettering:
                    raise ValueError("Select a Text and Sign decal first.")
                select(context,[obj.detailkit_decal.lettering])
                return bpy.ops.object.mode_set(mode='EDIT')
            if action=='DUPLICATE':
                return self.duplicate(context,targets)
            if action in {'FORWARD','BACK'}:
                return self.layer(context,targets)

            chosen=model.active_asset(context.scene) if action=='REPLACE' else None
            if action=='REPLACE' and not chosen:
                raise ValueError("Choose the replacement in Decal Library first.")
            prepared=[]
            for obj in targets:
                data=obj.detailkit_decal
                project=data.project
                options={}
                texture=None
                if obj[model.TAG]=='SIGN' and action in {'REPLACE','OPACITY'}:
                    continue
                if action=='FIT_TEXT' and obj[model.TAG]!='SIGN':
                    continue
                if action=='SCALE':
                    factor=settings.batch_scale
                    if obj[model.TAG]=='IMAGE':
                        options={"width":max(.001,project.width*factor),"height":max(.001,project.height*factor)}
                if action=='REPLACE':
                    texture=chosen.texture
                if action=='OPACITY':
                    texture=SimpleNamespace(**{p.identifier:getattr(data.texture,p.identifier)
                                                for p in data.texture.bl_rna.properties if not p.is_readonly})
                    texture.opacity=settings.batch_opacity
                prepared.append((obj,stage_spec(obj,context,options.items(),texture)))
            if not prepared:
                raise ValueError("This action needs a matching image decal or sign selection.")
            for obj,plan in prepared:
                if action=='REPLACE':
                    projection.materials_copy(chosen.texture,obj.detailkit_decal.texture)
                elif action=='OPACITY':
                    obj.detailkit_decal.texture.opacity=settings.batch_opacity
                elif action=='SCALE' and obj[model.TAG]=='SIGN':
                    sign=obj.detailkit_decal.sign
                    sign.size*=settings.batch_scale
                    sign.padding*=settings.batch_scale
                    sign.border_width*=settings.batch_scale
                apply_update(context,obj,plan,from_text=action=='FIT_TEXT')
            clipped=sum(plan[2] is not None and plan[2].coverage<.99 for _,plan in prepared)
            if clipped:
                self.report({'INFO'},f"Updated {len(prepared)} decals. {clipped} were clipped to their targets.")
        except (ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}

    def layer(self,context,targets):
        count=1 if self.action=='FORWARD' else -1
        levels={}
        selected=set(targets)
        for obj in targets:
            data=obj.detailkit_decal
            site=projection.resolve(obj,context.evaluated_depsgraph_get())
            layer=data.project.layer
            nearby=list(model.overlaps(context.scene,site.target,site.point,site.normal,
                                       max(data.project.width,data.project.height)*.60,exclude=selected))
            if count>0:
                beyond=[other for other in nearby if other.detailkit_decal.project.layer>layer]
                if beyond:
                    next_item=min(beyond,key=lambda other: other.detailkit_decal.project.layer)
            else:
                beyond=[other for other in nearby if other.detailkit_decal.project.layer<layer]
                if beyond:
                    next_item=max(beyond,key=lambda other: other.detailkit_decal.project.layer)
            if beyond:
                levels[obj]=next_item.detailkit_decal.project.layer
                levels[next_item]=layer
            else:
                levels[obj]=min(255,max(0,layer+count))
        prepared=[(obj,stage_spec(obj,context,(('layer',layer),))) for obj,layer in levels.items()]
        for obj,plan in prepared:
            apply_update(context,obj,plan,from_text=obj[model.TAG]=='SIGN')
        return {'FINISHED'}

    def duplicate(self,context,targets):
        prepared=[]
        for obj in targets:
            layer=min(255,obj.detailkit_decal.project.layer+1)
            prepared.append((obj,stage_spec(obj,context,(('layer',layer),))))
        created=[]
        for obj,(site,spec,patch,_) in prepared:
            data=obj.detailkit_decal
            if obj[model.TAG]=='SIGN':
                fresh=signs.create(context,site,spec,data.sign)
                fresh.detailkit_decal.lettering.data.body=data.lettering.data.body
                signs.rebuild(context,fresh,site,spec,from_text=True)
            else:
                fresh=projection.create(context,site,spec,patch,data.texture,aspect=data.project.aspect)
            created.append(fresh)
        select(context,created)
        return {'FINISHED'}


class DKD_OT_interact(bpy.types.Operator):
    bl_idname="detailkit.decal_interact"
    bl_label="Place or Paint Decals"
    bl_description="Project a decal onto a mesh, with a live viewport preview"
    bl_options={'UNDO'}
    single_click: BoolProperty(default=False,options={'HIDDEN','SKIP_SAVE'})
    asset_index: IntProperty(default=-1,options={'HIDDEN','SKIP_SAVE'})
    mode: EnumProperty(items=[(key,name,"") for key,name in (
        ('IMAGE',"Place Decal"),('BRUSH',"Paint Decals"),('SIGN',"Place Sign"),('MOVE',"Reposition Decal"),
    )])

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT' and context.area and context.area.type=='VIEW_3D'

    def invoke(self,context,event):
        self.area=context.area
        self.region=next(region for region in self.area.regions if region.type=='WINDOW')
        self.space=context.space_data
        self.workspace=context.workspace
        if len(self.space.region_quadviews):
            self.report({'ERROR'},"Exit Quad View before projecting decals.")
            return {'CANCELLED'}
        self.scene=context.scene
        self.defaults=context.scene.detailkit_decal
        self.moving=model.active(context) if self.mode=='MOVE' else None
        if self.mode=='MOVE' and self.moving is None:
            self.report({'ERROR'},"Select one managed decal to reposition.")
            return {'CANCELLED'}
        self.data=self.moving.detailkit_decal if self.moving else self.defaults
        self.brush=self.mode=='BRUSH'
        self.sign=self.mode=='SIGN' or bool(self.moving and self.moving[model.TAG]=='SIGN')
        self.erase=self.brush and self.defaults.brush_mode=='ERASE'
        self.texture=None
        self.variations=[]
        self.missing=[]
        try:
            if self.sign and not self.data.sign.text.strip():
                raise ValueError("Enter text in Create Text and Sign.")
            if not self.sign and not self.erase:
                explicit=(self.scene.detailkit_decal_assets[self.asset_index].texture
                          if 0<=self.asset_index<len(self.scene.detailkit_decal_assets) else None)
                if self.brush and explicit is None:
                    for asset in self.scene.detailkit_decal_assets:
                        if asset.variation:
                            try:
                                materials.validate(asset.texture)
                                self.variations.append(asset.texture)
                            except ValueError:
                                self.missing.append(asset.name)
                if self.moving:
                    self.texture=self.data.texture
                elif explicit is not None:
                    self.texture=explicit
                elif self.variations:
                    self.texture=self.variations[0]
                else:
                    self.texture=texture_from_scene(self.scene)
                materials.validate(self.texture)
        except ValueError as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        if self.missing:
            self.report({'WARNING'},"Skipped unreadable brush variations: "+", ".join(self.missing))
        self.project=self.data.project
        self.rng=Random(self.defaults.seed)
        self.factor=1.0
        self.angle=self.project.angle
        self.radius=self.defaults.radius
        self.world=World(context,model.managed(self.scene),ignore_decals=True)
        self.projectors={}
        self.items=[]
        self.removed=set()
        self.hidden={}
        self.hover=None
        self.circle=None
        self.failed_outline=None
        self.preview_error=""
        self.error=""
        self.hit=None
        self.painting=False
        self.last_dab=None
        preview.begin(self.area,self)
        self.status()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def status(self):
        if self.brush:
            mode="Erase" if self.erase else "Paint"
            text=f"{mode} · Drag: stroke   E: switch   [ ]: radius   Enter: apply   Esc: cancel"
        elif self.single_click:
            text="Click: place   Q/E: rotate   [ ]: scale   Esc: cancel"
        else:
            text="Click: place   Q/E: rotate   [ ]: scale   Enter: apply   Esc: cancel"
        if self.error:
            text += "  |  "+self.error
        self.workspace.status_text_set(text)

    def cancel(self,context):
        self.cleanup()

    def cleanup(self):
        for obj,hide in self.hidden.items():
            obj.hide_set(hide)
        self.hidden.clear()
        preview.end(self.area)
        self.workspace.status_text_set(None)

    def hit_at(self,event):
        x,y=event.mouse_x,event.mouse_y
        local=(x-self.region.x,y-self.region.y)
        if not (0<=local[0]<self.region.width and 0<=local[1]<self.region.height):
            return None
        for overlay in self.area.regions:
            shown=(overlay.type=='UI' and self.space.show_region_ui) or (overlay.type=='TOOLS' and self.space.show_region_toolbar)
            if shown and overlay.x<=x<overlay.x+overlay.width and overlay.y<=y<overlay.y+overlay.height:
                return None
        rv=self.space.region_3d
        origin=view3d_utils.region_2d_to_origin_3d(self.region,rv,local,clamp=10000)
        direction=view3d_utils.region_2d_to_vector_3d(self.region,rv,local)
        hit=self.world.ray(origin,direction)
        locked=self.defaults.lock_target
        if not hit or (locked and hit[2]!=locked):
            self.error="Move over the locked mesh." if locked else ""
            return None
        point,normal,target=hit
        if normal.dot(direction)>0:
            self.error="The hit face points away. View its front side or correct the mesh normals."
            return None
        right=rv.view_rotation @ Vector((1,0,0))
        return projection.Site(target,point,normal,frame(normal,right)[0])

    def projector(self,site):
        existing=self.projectors.get(site.target)
        if existing is None:
            existing=projection.Projector(site.target,self.world.depsgraph)
            self.projectors[site.target]=existing
        return existing

    def spec(self,texture=None,*,brush=False):
        spec=projection.Spec.read(self.project,texture.image if texture else None)
        if self.sign:
            width,height=signs.estimate(self.data.sign)
            return replace(spec,width=width*self.factor,height=height*self.factor,angle=self.angle,
                           conform=False,subdivisions=5)
        factor=self.factor
        angle=self.angle
        if brush:
            factor*=self.rng.uniform(1-self.defaults.random_scale,1+self.defaults.random_scale)
            angle+=self.rng.uniform(-self.defaults.random_rotation,self.defaults.random_rotation)
        return spec.fit(factor=factor,angle=angle)

    def layer(self,site,spec):
        if self.moving:
            return spec.layer
        radius=max(spec.width,spec.height)*.60
        nearby=model.overlaps(self.scene,site.target,site.point,site.normal,radius,exclude=self.removed)
        order=[obj.detailkit_decal.project.layer for obj in nearby]
        for item in self.items:
            if (item.site.target==site.target and item.site.normal.dot(site.normal)>.45
                    and (site.point-item.site.point).length<radius+.60*max(item.spec.width,item.spec.height)):
                order.append(item.spec.layer)
        return min(255,max([spec.layer-1,*order])+1)

    def propose(self,site,texture,spec):
        spec=replace(spec,layer=self.layer(site,spec))
        patch=projection.project(site,spec,self.projector(site))
        return Candidate(site,spec,patch,texture,self.project.aspect)

    def refresh(self):
        self.hover=None
        self.failed_outline=None
        self.circle=None
        self.preview_error=""
        if self.hit:
            if self.brush:
                self.circle=self.hit,self.radius,self.erase
            else:
                spec=self.spec(self.texture)
                try:
                    self.hover=self.propose(self.hit,self.texture,spec)
                    self.error="" if self.hover.patch.coverage>.99 else "Some of the decal is clipped to the target."
                except ValueError as error:
                    self.failed_outline=outline(self.hit,spec)
                    self.error=str(error)
        self.status()
        self.area.tag_redraw()

    def spacing(self,site,spec):
        space=self.defaults.spacing
        if not self.defaults.allow_overlap:
            space=max(space,.78*max(spec.width,spec.height))
        for item in self.items:
            if item.site.target==site.target and (item.site.point-site.point).length < space:
                return False
        nearby=model.overlaps(self.scene,site.target,site.point,site.normal,space,exclude=self.removed)
        for obj in nearby:
            origin,_,_=model.world_frame(obj.detailkit_decal)
            if (origin-site.point).length < space:
                return False
        return True

    def brush_dab(self,site):
        if self.erase:
            for obj in model.overlaps(self.scene,site.target,site.point,site.normal,self.radius):
                if obj[model.TAG]=='IMAGE' and (model.world_frame(obj.detailkit_decal)[0]-site.point).length<=self.radius:
                    self.removed.add(obj)
                    if obj not in self.hidden and obj.name in bpy.context.view_layer.objects:
                        self.hidden[obj]=obj.hide_get()
                        obj.hide_set(True)
            self.items[:]=[item for item in self.items if item.site.target!=site.target or
                          (item.site.point-site.point).length>self.radius]
            return
        if self.texture is None:
            try:
                self.texture=texture_from_scene(self.scene)
                materials.validate(self.texture)
            except ValueError as error:
                self.error=str(error)
                self.texture=None
                return
        u,v=frame(site.normal,site.horizontal)
        fraction=self.radius/max(.08,self.defaults.spacing,self.project.width*.18)
        attempts=min(20,max(1,int(fraction*self.defaults.density*3)))
        projector=self.projector(site)
        for i in range(attempts):
            if len(self.items)>=500:
                self.error="This stroke has 500 decals. Apply it to start another."
                break
            radius,theta=(0.0,0.0) if i==0 else (self.radius*sqrt(self.rng.random()),2*pi*self.rng.random())
            base=site.point+radius*(cos(theta)*u+sin(theta)*v)
            tube=max(self.radius*.52,.03)
            hit=projector.nearest(base,site.normal,tube)
            if hit is None:
                continue
            candidate_site=projection.Site(site.target,hit[0],hit[1],frame(hit[1],site.horizontal)[0])
            texture=self.rng.choice(self.variations) if self.variations else self.texture
            spec=self.spec(texture,brush=True)
            if not self.spacing(candidate_site,spec):
                continue
            try:
                self.items.append(self.propose(candidate_site,texture,spec))
            except ValueError:
                continue

    def dab(self):
        site=self.hit
        interval=max(.015,self.radius*.35,self.defaults.spacing*.45)
        old=self.last_dab
        if old and old.target==site.target:
            travel=(old.point-site.point).length
            if travel<interval:
                return
            steps=max(1,min(8,int(travel/interval)))
            for i in range(1,steps):
                base=old.point.lerp(site.point,i/steps)
                hit=self.projector(site).nearest(base,site.normal,max(.05,self.radius*.35))
                if hit:
                    self.brush_dab(projection.Site(site.target,hit[0],hit[1],site.horizontal))
        self.brush_dab(site)
        self.last_dab=site

    def finish(self,context):
        self.cleanup()
        if not self.items and not self.removed:
            return {'CANCELLED'}
        new=[]
        try:
            if self.moving:
                item=self.items[-1]
                if self.sign:
                    self.data.sign.size*=self.factor
                    self.data.sign.padding*=self.factor
                    self.data.sign.border_width*=self.factor
                    signs.rebuild(context,self.moving,item.site,item.spec,from_text=True)
                else:
                    material=materials.build(item.texture)
                    projection.apply(self.moving,item.site,item.spec,item.patch,material)
                new.append(self.moving)
            else:
                for item in self.items:
                    if self.sign:
                        decal=signs.create(context,item.site,item.spec,self.data.sign)
                        if self.factor!=1:
                            decal.detailkit_decal.sign.size*=self.factor
                            decal.detailkit_decal.sign.padding*=self.factor
                            decal.detailkit_decal.sign.border_width*=self.factor
                            signs.rebuild(context,decal,item.site,item.spec)
                    else:
                        decal=projection.create(context,item.site,item.spec,item.patch,item.texture,aspect=item.aspect)
                    new.append(decal)
            if self.removed:
                context.view_layer.objects.active=None
                model.discard(self.scene,self.removed)
            context.view_layer.update()
        except (ValueError,RuntimeError) as error:
            if not self.moving:
                model.discard(self.scene,new)
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        if new:
            select(context,new)
        self.report({'INFO'},f"Applied {len(new)} placements and {len(self.removed)} erasures.")
        return {'FINISHED'}

    def modal(self,context,event):
        if context.area!=self.area or context.mode!='OBJECT' or context.scene!=self.scene:
            self.cleanup()
            return {'CANCELLED'}
        if event.type=='MOUSEMOVE':
            self.error=""
            self.hit=self.hit_at(event)
            if self.hit and self.painting:
                self.dab()
            self.refresh()
            return {'RUNNING_MODAL'} if self.painting else {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='RELEASE':
            self.painting=False
            self.last_dab=None
            return {'RUNNING_MODAL'}
        if event.value!='PRESS':
            return {'PASS_THROUGH'}
        if event.type in {'ESC','RIGHTMOUSE'}:
            self.cleanup()
            return {'CANCELLED'}
        if event.type in {'RET','NUMPAD_ENTER'}:
            return self.finish(context)
        if event.type in {'LEFT_BRACKET','RIGHT_BRACKET'}:
            factor=1.15 if event.type=='RIGHT_BRACKET' else 1/1.15
            if self.brush:
                self.radius=max(.01,min(100,self.radius*factor))
            else:
                self.factor=max(.02,min(30,self.factor*factor))
        elif event.type in {'E','Q'}:
            if self.brush and event.type=='E':
                self.erase=not self.erase
            elif not self.brush:
                self.angle+=radians(15 if event.type=='E' else -15)
        elif event.type=='LEFTMOUSE' and not (event.shift or event.alt or event.ctrl or event.oskey):
            self.hit=self.hit_at(event)
            if self.hit:
                if self.brush:
                    self.painting=True
                    self.dab()
                else:
                    self.refresh()
                    if self.hover:
                        if self.moving or self.single_click:
                            self.items[:]=[self.hover]
                            return self.finish(context)
                        self.items.append(self.hover)
        else:
            return {'PASS_THROUGH'}
        self.refresh()
        return {'RUNNING_MODAL'}


CLASSES=(DKD_OT_target,DKD_OT_relink,DKD_OT_sign_preset,DKD_OT_edit,DKD_OT_interact)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
