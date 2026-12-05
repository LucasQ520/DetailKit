# SPDX-License-Identifier: GPL-3.0-or-later
from array import array
import json
from pathlib import Path
from uuid import uuid4

import bpy
import bpy.utils.previews
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, StringProperty
from bpy.types import Operator, OperatorFileListElement, UIList
from bpy_extras.io_utils import ImportHelper

from . import materials, model

MEDIA = Path(__file__).with_name("starter")
FORMATS = {".png",".jpg",".jpeg",".tif",".tiff",".webp",".exr",".tga",".bmp"}
_ICONS = None


def open_image(path, *, pack=False):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"Can't read image {path.name}.")
    try:
        image = bpy.data.images.load(str(path),check_existing=True)
        if image.size[0] == 0:
            raise ValueError(f"Couldn't decode {path.name}.")
        if pack and not image.packed_file:
            image.pack()
    except (RuntimeError, OSError) as error:
        raise ValueError(f"Couldn't load or pack {path.name}.") from error
    return image


def entry(scene, path, *, category="Stickers", pack=False, name="", tags="", credit="", favorite=False):
    image = open_image(path, pack=pack)
    existing = next((asset for asset in scene.detailkit_decal_assets if asset.texture.image == image), None)
    if existing:
        if pack and not image.packed_file:
            image.pack()
        return existing
    asset = scene.detailkit_decal_assets.add()
    asset.library_id="scene.decal."+uuid4().hex
    asset.name,asset.category = name or Path(path).stem.replace('_',' ').replace('-',' '),category
    asset.tags,asset.credit,asset.favorite = tags,credit,favorite
    asset.texture.image = image
    scene.detailkit_decal_active = len(scene.detailkit_decal_assets)-1
    return asset


def starter(scene, *, only=None):
    with (MEDIA/"index.json").open(encoding="utf-8") as f:
        catalog=json.load(f)
    entries = {}
    for item in catalog:
        if only and item["file"]!=only:
            continue
        asset = entry(scene, MEDIA/item["file"], name=item["name"],category=item["category"],tags=item["tags"],
                      pack=True,credit="DetailKit original procedural artwork. CC0-1.0.")
        for slot, filename in item.get("maps",{}).items():
            colorspace = dict(materials.MAPS)[slot]
            image = open_image(MEDIA/filename,pack=True)
            mapped = materials.role_image(image,colorspace)
            if not mapped.packed_file:
                mapped.pack()
            setattr(asset.texture,slot,mapped)
        if item.get("maps"):
            asset.texture.roughness = .91
            asset.texture.emission = .20
        entries[item["file"]] = asset.texture.image
    # Scene collection entries can move when rows are appended. Resolve references after all imports.
    return {filename:next(asset for asset in scene.detailkit_decal_assets if asset.texture.image==bitmap)
            for filename,bitmap in entries.items()}


def matches(settings, asset):
    hay = (asset.name + " " + asset.category + " " + asset.tags).casefold()
    query = settings.query.casefold().split()
    return (all(word in hay for word in query) and
            (not settings.category_filter or settings.category_filter.casefold() in asset.category.casefold()) and
            (not settings.favorites or asset.favorite))


def thumbnail(image):
    if not image or not materials.available(image):
        return 0
    key = str(image.session_uid)
    if key in _ICONS:
        return _ICONS[key].icon_id
    width,height = image.size[:]
    if not width or not height:
        return 0
    path=bpy.path.abspath(image.filepath,library=image.library)
    if path and Path(path).is_file():
        try:
            return _ICONS.load(key,path,'IMAGE').icon_id
        except RuntimeError:
            pass
    if width*height > 4194304:
        return 0
    icon=_ICONS.new(key)
    side=56
    icon.image_size=(side,side)
    icon.icon_size=(side,side)
    pixels=array('f',[0.0])*(width*height*4)
    image.pixels.foreach_get(pixels)
    colors=[]
    # Thumbnail color is sampled once. A checker makes transparent parts readable.
    ratio=min(side/width,side/height)
    w,h=width*ratio,height*ratio
    for y in range(side):
        for x in range(side):
            checker = .24 if ((x//7)+(y//7))%2 else .31
            u,v=(x+.5-(side-w)/2)/w,(y+.5-(side-h)/2)/h
            if 0<=u<1 and 0<=v<1:
                index=(int(v*height)*width+int(u*width))*4
                r,g,b,a=pixels[index:index+4]
                colors.extend((r*a+checker*(1-a),g*a+checker*(1-a),b*a+checker*(1-a),1))
            else:
                colors.extend((checker,checker,checker,1))
    icon.image_pixels_float=colors
    icon.icon_pixels_float=colors
    return icon.icon_id


class DKD_UL_assets(UIList):
    def filter_items(self, context, data, propname):
        settings=context.scene.detailkit_decal
        return ([self.bitflag_filter_item if matches(settings,asset) else 0
                 for asset in getattr(data,propname)], [])

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row=layout.row(align=True)
        preview=thumbnail(item.texture.image)
        if preview:
            row.template_icon(icon_value=preview,scale=1.45)
        else:
            row.label(text="",icon='ERROR')
        row.prop(item,"name",text="",emboss=False)
        row.prop(item,"favorite",text="",emboss=False,icon='SOLO_ON' if item.favorite else 'SOLO_OFF')


class DKD_OT_import(Operator, ImportHelper):
    bl_idname="detailkit.decal_import"
    bl_label="Import Decal Images"
    bl_description="Import one or several image files into the scene's decal library"
    bl_options={'UNDO'}
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.webp;*.exr;*.tga;*.bmp", options={'HIDDEN'})
    directory: StringProperty(subtype='DIR_PATH')
    files: CollectionProperty(type=OperatorFileListElement)

    def execute(self, context):
        paths=[Path(self.directory)/file.name for file in self.files] or [Path(self.filepath)]
        results=import_set(context,paths)
        return {'FINISHED'} if results else self.fail()

    def fail(self):
        self.report({'ERROR'},"Choose readable image files.")
        return {'CANCELLED'}


class DKD_OT_folder(Operator):
    bl_idname="detailkit.decal_import_folder"
    bl_label="Import Decal Folder"
    bl_description="Import supported images in one chosen folder, using its name as category"
    bl_options={'UNDO'}
    directory: StringProperty(subtype='DIR_PATH')
    filter_folder: BoolProperty(default=True,options={'HIDDEN'})

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self,context):
        folder=Path(self.directory)
        if not self.directory or not folder.is_dir():
            self.report({'ERROR'},"Choose an existing image folder.")
            return {'CANCELLED'}
        files=sorted(file for file in folder.iterdir() if file.is_file() and file.suffix.lower() in FORMATS)
        if not import_set(context,files,folder.name):
            self.report({'ERROR'},"The folder contains no readable supported images.")
            return {'CANCELLED'}
        return {'FINISHED'}


def import_set(context, paths, category="Stickers"):
    scene = context.scene
    count=0
    for path in paths:
        try:
            entry(scene,path,category=category,pack=scene.detailkit_decal.pack_import)
            count+=1
        except ValueError:
            continue
    return count


class DKD_OT_library_action(Operator):
    bl_idname="detailkit.decal_library_action"
    bl_label="Decal Library Action"
    bl_options={'UNDO'}
    action: EnumProperty(items=[(key,label,"") for key,label in (
        ('STARTER',"Add Starter Decals"),('REMOVE',"Remove Library Entry"),
        ('PACK',"Pack Active Asset"),('USE',"Use Selected Asset"),
    )])

    def execute(self,context):
        scene=context.scene
        try:
            if self.action=='STARTER':
                items=starter(scene)
                scene.detailkit_decal.texture.image=None
                first = next(iter(items.values())).texture.image
                scene.detailkit_decal_active=next(i for i,asset in enumerate(scene.detailkit_decal_assets)
                                                 if asset.texture.image==first)
                self.report({'INFO'},f"{len(items)} starter decals are ready.")
                return {'FINISHED'}
            asset=model.active_asset(scene)
            if asset is None:
                raise ValueError("Choose an asset in the decal library.")
            if self.action=='PACK':
                materials.validate(asset.texture)
                for name,_ in materials.MAPS:
                    image=getattr(asset.texture,name)
                    if image and image.source=='FILE' and not image.packed_file:
                        image.pack()
            elif self.action=='REMOVE':
                scene.detailkit_decal_assets.remove(scene.detailkit_decal_active)
                scene.detailkit_decal_active=max(0,scene.detailkit_decal_active-1)
            else:
                scene.detailkit_decal.texture.image=None
        except (ValueError, OSError, RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


CLASSES = (DKD_UL_assets,DKD_OT_import,DKD_OT_folder,DKD_OT_library_action)


def register():
    global _ICONS
    _ICONS=bpy.utils.previews.new()
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    global _ICONS
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    bpy.utils.previews.remove(_ICONS)
    _ICONS=None
