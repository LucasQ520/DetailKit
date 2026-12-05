# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import materials, model, signs
from .. import navigation as nav


def start(layout,text,mode,icon):
    op=layout.operator("detailkit.decal_interact",text=text,icon=icon)
    op.mode=mode
    return op


def edit(layout,text,action,icon='NONE'):
    layout.operator("detailkit.decal_edit",text=text,icon=icon).action=action


def library_action(layout,text,action,icon='NONE'):
    layout.operator("detailkit.decal_library_action",text=text,icon=icon).action=action


def source(layout,context):
    settings=context.scene.detailkit_decal
    asset=model.active_asset(context.scene)
    image=settings.texture.image or (asset.texture.image if asset else None)
    if image:
        layout.label(text=(image.name if settings.texture.image else asset.name),icon='IMAGE_DATA')
        if not materials.available(image):
            layout.label(text="Image missing. Relink in Decal Library.",icon='ERROR')
    else:
        button=layout.operator("detailkit.asset_browser",text="Choose a Decal",icon='IMAGE_DATA')
        button.asset_type="DECAL"
    return image


def selection(layout,context,*,brush=False):
    from .. import workflow
    from ..assets import catalog

    scene=context.scene
    state=nav.page(context)
    active=model.active_asset(scene)
    selected=active.texture.image if active else None
    loaded={asset.texture.image:asset for asset in scene.detailkit_decal_assets if asset.texture.image}
    by_path={bpy.path.abspath(image.filepath).casefold():asset for image,asset in loaded.items()}

    def marked(row):
        source=loaded.get(row.get("scene_image"))
        if not source and row.get("image"):
            try:
                source=by_path.get(str(catalog.file_at(row["_root"],row["image"])).casefold())
            except ValueError:
                pass
        return bool(source and (source.variation if mix else source.texture.image==selected))

    mix=brush and state.decal_edit_mix
    row=layout.row(align=True)
    row.operator("detailkit.decal_import",text="Import Image",icon='IMPORT')
    if brush:
        row.prop(state,"decal_edit_mix",toggle=True)
    workflow.draw(layout,context,"DECAL",marked=marked,mix=mix)
    count=sum(bool(asset.variation) for asset in loaded.values())
    if mix:
        layout.label(text=f"{count} in mix. Click tiles to toggle.")
    elif brush and count:
        layout.label(text=f"Painting with {count} mixed decals.")
    elif active:
        workflow.readable(layout,active.name,icon='IMAGE_DATA')
    else:
        layout.label(text="Choose a decal above.",icon='INFO')


def decal_values(layout,context):
    options=context.scene.detailkit_decal
    asset=model.active_asset(context.scene)
    row=layout.row(align=True)
    row.prop(options.project,"width",text="Size")
    row.prop(options.project,"angle",text="Rotate")
    texture=options.texture if options.texture.image else asset.texture if asset else None
    if texture:
        layout.prop(texture,"opacity",slider=True)


def project_controls(layout,options,*,target=False):
    p=options.project
    layout.prop(p,"offset")
    layout.prop(p,"subdivisions")
    layout.prop(p,"distance")
    layout.prop(p,"depth_step")
    if target:
        row=layout.row(align=True)
        row.prop(options,"lock_target",text="Target")
        row.operator("detailkit.decal_lock_target",text="",icon='EYEDROPPER')


def maps(layout,texture):
    for name,_ in materials.MAPS:
        if name!='image':
            layout.prop(texture,name)
            bitmap=getattr(texture,name)
            if bitmap and not materials.available(bitmap):
                layout.label(text="Missing map. Relink or clear it.",icon='ERROR')
    layout.prop(texture,"tint")
    layout.prop(texture,"roughness")
    if not texture.metallic_map:
        layout.prop(texture,"metallic")
    if texture.normal:
        layout.prop(texture,"normal_strength")
    layout.prop(texture,"emission")


class DecalPanel:
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category="DetailKit"


class DKD_PT_decals(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_decals"
    bl_parent_id="DETAILKIT_PT_home"
    bl_label="Decals"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"DECALS")

    def draw(self,context):
        state=nav.page(context)
        self.layout.prop(state,"decals",text="")


class DKD_PT_place(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_place"
    bl_parent_id="DKD_PT_decals"
    bl_label="Place Decal"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"DECALS","PLACE")

    def draw(self,context):
        settings=context.scene.detailkit_decal
        layout=self.layout
        selection(layout,context)
        decal_values(layout,context)
        row=layout.row()
        row.enabled=bool(settings.texture.image or model.active_asset(context.scene))
        row.scale_y=1.25
        start(row,"Start Placement",'IMAGE','ORIENTATION_NORMAL').single_click=not settings.continuous
        layout.label(text="Click a surface to place.")
        if settings.continuous:
            layout.label(text="Press Enter when finished.")


class DKD_PT_place_advanced(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_place_advanced"
    bl_parent_id="DKD_PT_place"
    bl_label="Advanced"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        options=context.scene.detailkit_decal
        layout=self.layout
        layout.prop(options.texture,"image",text="Image Override")
        layout.prop(options,"continuous")
        layout.prop(options.project,"aspect")
        if not options.project.aspect:
            layout.prop(options.project,"height")
        layout.prop(options.project,"conform")
        project_controls(layout,options,target=True)


class DKD_PT_brush(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_brush"
    bl_parent_id="DKD_PT_decals"
    bl_label="Paint Decals"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,"DECALS","BRUSH")

    def draw(self,context):
        layout=self.layout
        settings=context.scene.detailkit_decal
        layout.prop(settings,"brush_mode",expand=True)
        selected=model.active_asset(context.scene)
        count=sum(bool(asset.variation) for asset in context.scene.detailkit_decal_assets)
        if settings.brush_mode!="ERASE":
            selection(layout,context,brush=True)
            decal_values(layout,context)
        layout.prop(settings,"radius")
        layout.prop(settings,"density")
        row=layout.row()
        row.enabled=bool(count or selected or settings.texture.image or settings.brush_mode=="ERASE")
        row.scale_y=1.25
        start(row,"Start Brush",'BRUSH','BRUSH_DATA')
        layout.label(text="Drag to paint. Enter to apply.")


class DKD_PT_brush_advanced(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_brush_advanced"
    bl_parent_id="DKD_PT_brush"
    bl_label="Advanced"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        settings=context.scene.detailkit_decal
        layout=self.layout
        for name in ("spacing","allow_overlap","random_rotation","random_scale","seed"):
            layout.prop(settings,name)
        layout.prop(settings.project,"aspect")
        layout.prop(settings.project,"conform")
        project_controls(layout,settings,target=True)


def sign_fields(layout,sign,*,font=True):
    layout.prop(sign,"text")
    layout.prop(sign,"size")
    if font:
        layout.prop(sign,"font")
    layout.prop(sign,"transparent")
    layout.prop(sign,"color")
    if not sign.transparent:
        layout.prop(sign,"background")
    layout.prop(sign,"align")
    layout.prop(sign,"padding")
    layout.prop(sign,"border")
    if sign.border:
        layout.prop(sign,"border_width")


class DKD_PT_sign(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_sign"
    bl_parent_id="DKD_PT_decals"
    bl_label="Create Text and Sign"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,'DECALS','SIGN')

    def draw(self,context):
        layout=self.layout
        sign=context.scene.detailkit_decal.sign
        layout.operator_menu_enum("detailkit.decal_sign_preset","preset",text="Choose Preset")
        sign_fields(layout,sign)
        start(layout,"Place Text or Sign",'SIGN','FONT_DATA')
        layout.label(text="Lettering stays editable as Blender Text.")


class DKD_PT_library(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_library"
    bl_parent_id="DKD_PT_decals"
    bl_label="Decal Library"

    @classmethod
    def poll(cls,context):
        return nav.show(context,'DECALS','MEDIA')

    def draw(self,context):
        scene=context.scene
        layout=self.layout
        settings=scene.detailkit_decal
        if not scene.detailkit_decal_assets:
            library_action(layout,"Add Starter Decals",'STARTER','ASSET_MANAGER')
        row=layout.row(align=True)
        row.operator("detailkit.decal_import",text="Import Images",icon='IMAGE_DATA')
        row.operator("detailkit.decal_import_folder",text="Folder",icon='FILE_FOLDER')
        layout.prop(settings,"query",text="",icon='VIEWZOOM')
        row=layout.row(align=True)
        row.prop(settings,"category_filter",text="Category")
        row.prop(settings,"favorites",text="",icon='SOLO_ON')
        layout.template_list("DKD_UL_assets","detailkit",scene,"detailkit_decal_assets",
                             scene,"detailkit_decal_active",rows=4)
        asset=model.active_asset(scene)
        if asset:
            texture=asset.texture
            from .library import thumbnail
            icon=thumbnail(texture.image)
            if icon:
                layout.template_icon(icon_value=icon,scale=4.4)
            row=layout.row(align=True)
            library_action(row,"Use for Placement",'USE','CHECKMARK')
            library_action(row,"",'REMOVE','X')
            layout.prop(asset,"variation")
            if texture.image:
                state="Packed image" if texture.image.packed_file else "External image"
                layout.label(text=state if materials.available(texture.image) else "Missing image",icon='PACKAGE')
            layout.prop(asset,"category")
            layout.prop(asset,"tags")


class DKD_PT_library_media(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_library_media"
    bl_parent_id="DKD_PT_library"
    bl_label="Material Maps and File Settings"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        layout=self.layout
        asset=model.active_asset(context.scene)
        layout.prop(context.scene.detailkit_decal,"pack_import")
        library_action(layout,"Add Starter Decals",'STARTER','ASSET_MANAGER')
        if not asset:
            return
        layout.prop(asset,"credit")
        layout.prop(asset.texture,"image")
        row=layout.row(align=True)
        row.operator("detailkit.decal_relink",text="Relink Image",icon='FILE_REFRESH')
        library_action(row,"Pack Asset",'PACK','PACKAGE')
        layout.prop(asset.texture,"opacity")
        maps(layout,asset.texture)


class DKD_PT_manage(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_manage"
    bl_parent_id="DKD_PT_decals"
    bl_label="Manage Decals"

    @classmethod
    def poll(cls,context):
        return nav.show(context,'DECALS','EDIT')

    def draw(self,context):
        layout=self.layout
        obj=model.active(context)
        if not obj:
            layout.label(text="Select a placed decal or its lettering.")
            return
        layout.label(text=obj.name,icon='OUTLINER_OB_MESH')
        settings=obj.detailkit_decal
        p=settings.project
        if obj[model.TAG]=='SIGN':
            row=layout.row(align=True)
            row.enabled=context.mode=='OBJECT'
            edit(row,"Edit Lettering",'TEXT','FONT_DATA')
            edit(row,"Fit Plate",'FIT_TEXT','FILE_REFRESH')
            if context.mode=='EDIT_TEXT':
                layout.label(text="Tab to leave Edit Mode, then Fit Plate.")
        else:
            layout.prop(p,"width")
            if not p.aspect:
                layout.prop(p,"height")
            layout.prop(p,"aspect")
            layout.prop(p,"conform")
            layout.prop(settings.texture,"opacity")
            if not materials.available(settings.texture.image):
                layout.label(text="Image missing. Choose a library replacement.",icon='ERROR')
        layout.prop(p,"angle")
        layout.prop(p,"layer")
        row=layout.row(align=True)
        edit(row,"Bring Forward",'FORWARD','TRIA_UP')
        edit(row,"Send Backward",'BACK','TRIA_DOWN')
        row=layout.row(align=True)
        start(row,"Reposition",'MOVE','TRANSFORM_MOVE')
        edit(row,"Apply / Reproject",'APPLY','FILE_REFRESH')


class DKD_PT_manage_advanced(DecalPanel,bpy.types.Panel):
    bl_idname="DKD_PT_manage_advanced"
    bl_parent_id="DKD_PT_manage"
    bl_label="Editing and Batch Actions"
    bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        return model.active(context) is not None

    def draw(self,context):
        obj=model.active(context)
        layout=self.layout
        settings=obj.detailkit_decal
        edit(layout,"Duplicate",'DUPLICATE','DUPLICATE')
        if obj[model.TAG]=='IMAGE':
            edit(layout,"Replace from Library",'REPLACE','IMAGE_DATA')
            project_controls(layout,settings)
        else:
            layout.prop(settings.project,"offset")
            layout.prop(settings.project,"depth_step")
            sign_fields(layout,settings.sign)
        defaults=context.scene.detailkit_decal
        row=layout.row(align=True)
        row.prop(defaults,"batch_scale",text="Scale")
        edit(row,"Batch Scale",'SCALE')
        row=layout.row(align=True)
        row.prop(defaults,"batch_opacity",text="Opacity")
        edit(row,"Batch Opacity",'OPACITY')
        edit(layout,"Delete Selected Decals",'DELETE','TRASH')


CLASSES=(DKD_PT_decals,DKD_PT_place,DKD_PT_place_advanced,DKD_PT_brush,DKD_PT_brush_advanced,
         DKD_PT_sign,DKD_PT_library,DKD_PT_library_media,DKD_PT_manage,DKD_PT_manage_advanced)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
