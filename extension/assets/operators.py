# SPDX-License-Identifier: GPL-3.0-or-later
"""Local library management operators and opt-in native Asset Browser registration."""
from pathlib import Path
from uuid import uuid4

import bpy
from bpy.props import (BoolProperty, BoolVectorProperty, CollectionProperty, EnumProperty, FloatProperty,
                       StringProperty)
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import catalog, packs, sources, user_library


def metadata_fields(layout,operator):
    for key in ("name","category","tags","description","author","license_name"):
        layout.prop(operator,key)


def metadata_values(operator):
    return {key:getattr(operator,key).strip() for key in
            ("name","category","tags","description","author","license_name")}


class Metadata:
    name: StringProperty(name="Asset Name",maxlen=128)
    category: StringProperty(name="Category",default="My Assets",maxlen=96)
    tags: StringProperty(name="Tags",description="Space- or comma-separated search terms",maxlen=400)
    description: StringProperty(name="Description",maxlen=2048)
    author: StringProperty(name="Author",maxlen=128)
    license_name: StringProperty(name="License or Usage Terms",default="Personal project",maxlen=256)


def asset_title(context):
    return context.object.name if context.object else ""


class DKL_OT_capture(Metadata,bpy.types.Operator):
    bl_idname="detailkit.asset_capture"
    bl_label="Register Scene Asset"
    bl_description="Save independent, reusable copies of your model and generate a thumbnail"
    capture_mode: EnumProperty(name="Source",items=[
        ('OBJECT',"Active Object","Save the active object as a single mesh"),
        ('SELECTION',"Selected Objects","Keep the selection together as an object group"),
        ('COLLECTION',"Active Collection","Use the active Outliner collection and its child collections")])

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT'

    def invoke(self,context,event):
        self.name=asset_title(context)
        return context.window_manager.invoke_props_dialog(self,width=470,confirm_text="Register Asset")

    def draw(self,context):
        self.layout.prop(self,"capture_mode")
        metadata_fields(self.layout,self)

    def execute(self,context):
        if self.capture_mode=='COLLECTION':
            collection=context.view_layer.active_layer_collection.collection
            objects=list(collection.all_objects)
        elif self.capture_mode=='SELECTION':
            objects=list(context.selected_objects)
        else:
            objects=[context.object] if context.object else []
        try:
            asset,missing=user_library.capture(context,objects,is_group=self.capture_mode!='OBJECT',
                                              **metadata_values(self))
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'WARNING'} if missing else {'INFO'},"Registered "+asset["name"]+
                    (". Missing textures: "+", ".join(missing) if missing else "."))
        return {'FINISHED'}


class DKL_OT_import_model(Metadata,bpy.types.Operator,ImportHelper):
    bl_idname="detailkit.asset_import_model"
    bl_label="Import Model to Library"
    filter_glob: StringProperty(default="*.blend;*.glb;*.gltf;*.obj",options={'HIDDEN'})
    datablock: StringProperty(name="Blender Object or Collection",
                              description="Optional if the file has exactly one compatible marked asset")
    group: BoolProperty(name="Import as Object Group")

    def draw(self,context):
        self.layout.prop(self,"group")
        self.layout.prop(self,"datablock")
        metadata_fields(self.layout,self)

    def execute(self,context):
        try:
            asset,missing=user_library.import_model(context,Path(self.filepath),datablock=self.datablock,
                                                   group=self.group,**metadata_values(self))
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'WARNING'} if missing else {'INFO'},"Imported "+asset["name"]+
                    (". Missing textures: "+", ".join(missing) if missing else "."))
        return {'FINISHED'}


class DKL_OT_edit(Metadata,bpy.types.Operator):
    bl_idname="detailkit.asset_edit"
    bl_label="Edit Library Entry"
    entry_id: StringProperty(options={'HIDDEN'})
    upright: BoolProperty(name="Keep Upright")
    align: BoolProperty(name="Align to Surface")
    rotation_axes: BoolVectorProperty(name="Allow Rotation",size=3,subtype='XYZ')
    surface: EnumProperty(name="Preferred Surface",items=[("ANY","Any",""),("GROUND","Upward",""),
                                                           ("WALL","Vertical",""),("CEILING","Downward","")])
    contact_offset: FloatProperty(name="Contact Offset",subtype='DISTANCE',min=-1,max=1)
    stackable: BoolProperty(name="Stackable")
    nest: FloatProperty(name="Nested Stack Pitch",subtype='DISTANCE',min=0,max=1000)
    max_height: FloatProperty(name="Stack Height Limit",subtype='DISTANCE',min=0,max=1000,
                              description="Zero uses the tool's stack height")
    spacing: FloatProperty(name="Minimum Spacing",subtype='DISTANCE',min=0,max=1000)
    weight: FloatProperty(name="Placement Weight",min=0,max=1000)
    scale_min: FloatProperty(name="Minimum Scale",min=.01,max=20)
    scale_max: FloatProperty(name="Maximum Scale",min=.01,max=20)
    cluster: BoolProperty(name="Prefer Brush Clusters")
    modes: EnumProperty(name="Compatible Tools",options={'ENUM_FLAG'},items=[
        ('SURFACE',"Surface",""),('PATH',"Path",""),('FILL',"Fill",""),('STACK',"Stack",""),('BRUSH',"Brush","")])
    edit_mode: EnumProperty(name="Operation",items=[
        ('UPDATE',"Update Entry",""),('THUMBNAIL',"Regenerate Thumbnail",""),('REMOVE',"Remove Entry","")])

    def invoke(self,context,event):
        entry=catalog.records(context.scene).get(self.entry_id)
        if not entry or not entry.get("_editable"):
            return {'CANCELLED'}
        for key in ("name","category","description","author"):
            setattr(self,key,entry.get(key,""))
        self.license_name=entry["license"]
        self.tags=" ".join(entry.get("tags",[]))
        for key,value in catalog.rules(entry).items():
            setattr(self,key,set(value) if key=="modes" else value)
        return context.window_manager.invoke_props_dialog(self,width=530,confirm_text="Apply")

    def draw(self,context):
        layout=self.layout
        current=catalog.records(context.scene).get(self.entry_id)
        if not current:
            return
        layout.prop(self,"edit_mode")
        if self.edit_mode!="UPDATE":
            if self.edit_mode=="REMOVE":
                layout.label(text="Removes this entry from your library and source sets.",icon='INFO')
                layout.label(text="Previously placed copies remain in their Blender files.")
            return
        metadata_fields(layout,self)
        if current["type"]=="SET":
            op=layout.operator("detailkit.asset_set",text="Edit Collection Members",icon='OUTLINER_COLLECTION')
            op.collection_id=self.entry_id
            return
        layout.separator()
        row=layout.row()
        row.prop(self,"surface")
        row.prop(self,"contact_offset")
        row=layout.row()
        row.prop(self,"upright")
        row.prop(self,"align")
        row.prop(self,"rotation_axes")
        row=layout.row()
        row.prop(self,"spacing")
        row.prop(self,"weight")
        row=layout.row()
        row.prop(self,"scale_min")
        row.prop(self,"scale_max")
        row=layout.row()
        row.prop(self,"stackable")
        row.prop(self,"nest")
        row.prop(self,"max_height")
        layout.prop(self,"cluster")
        layout.prop(self,"modes")

    def execute(self,context):
        row=catalog.records(context.scene).get(self.entry_id)
        if not row or not row.get("_editable"):
            self.report({'ERROR'},"Choose an editable entry from My Assets.")
            return {'CANCELLED'}
        try:
            if self.edit_mode=="REMOVE":
                def remove(doc):
                    for key in ("assets","collections"):
                        doc[key]=[item for item in doc[key] if item["id"]!=self.entry_id]
                    for collection in doc["collections"]:
                        collection["members"]=[member for member in collection["members"] if member["id"]!=self.entry_id]
                    for key in ("favorites","recent"):
                        doc[key]=[item for item in doc[key] if item!=self.entry_id]
                catalog.edit_state(remove)
                self.report({'INFO'},"Removed the library entry.")
                return {'FINISHED'}
            if self.edit_mode=="THUMBNAIL":
                if row["type"] not in {"MESH","GROUP"}:
                    raise ValueError("Thumbnail generation is available for saved models and object groups.")
                obj=sources.resolve([(row,"Default")])[row["id"],"Default"]
                path=catalog.file_at(row["_root"],row["thumbnail"])
                user_library.thumbnail(context,obj.data,path)
                from . import ui
                if str(path) in ui._preview:
                    del ui._preview[str(path)]
                    ui._recent_icons.pop(str(path),None)
                return {'FINISHED'}
            values=metadata_values(self)
            values["tags"]=values["tags"].replace(","," ").split()[:48]
            values["license"]=values.pop("license_name")
            if not all(values.get(key) for key in ("name","category","author","license")):
                raise ValueError("Enter a name, category, author, and license or usage terms.")
            if row["type"]!="SET":
                values["rules"]={key:getattr(self,key) for key in catalog.RULE_FIELDS}
                values["rules"]["modes"]=sorted(values["rules"]["modes"])
                values["rules"]["rotation_axes"]=list(values["rules"]["rotation_axes"])
                packs.validate_rules(values["rules"])
            group="collections" if row["type"]=="SET" else "assets"
            catalog.edit_state(lambda doc:next(item for item in doc[group] if item["id"]==self.entry_id).update(values))
        except (OSError,RuntimeError,ValueError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},"Updated "+values["name"]+". Newly chosen sources use revised rules.")
        return {'FINISHED'}


class DKL_Member(bpy.types.PropertyGroup):
    asset_id: StringProperty(options={'HIDDEN'})
    label: StringProperty()
    weight: FloatProperty(name="Weight",default=1,min=0,max=1000,soft_max=10)
    use: BoolProperty(name="Include",default=True)


_collection_enum={}


def collection_choices(self,context):
    cache=[("NEW","New Collection","",0,0)]
    if context:
        rows=catalog.stored_state()["collections"]
        cache.extend((row["id"],row["name"],"",0,i+1) for i,row in enumerate(rows))
    return [_collection_enum.setdefault(x,x) for x in cache]


def setup_members(self,context):
    self.rows.clear()
    index=catalog.records(context.scene)
    selected=index.get(self.collection_id)
    template=index.get(self.template_id)
    if selected or template:
        selected=selected or template
        self.name=selected["name"]+(" Copy" if selected==template else "")
        self.spacing=selected.get("defaults",{}).get("spacing",.05)
        self.layout_mode=selected.get("defaults",{}).get("layout","GRID")
    existing={row["id"]:row["weight"] for row in selected.get("members",[])} if selected else {}
    for key in self.members.split():
        if key in index and index[key]["type"] in {"MESH","GROUP"}:
            existing.setdefault(key,1.0)
    for key,weight in existing.items():
        row=self.rows.add()
        row.asset_id=key
        row.label=index.get(key,{}).get("name","Missing Asset")
        row.weight=weight


class DKL_OT_collection(bpy.types.Operator):
    bl_idname="detailkit.asset_set"
    bl_label="Create or Edit Asset Collection"
    members: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    template_id: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    collection_id: EnumProperty(name="Collection",items=collection_choices,update=setup_members)
    name: StringProperty(name="Collection Name",default="My Collection",maxlen=128)
    rows: CollectionProperty(type=DKL_Member,options={'SKIP_SAVE'})
    spacing: FloatProperty(name="Default Gap",default=.05,min=0,subtype='DISTANCE')
    layout_mode: EnumProperty(name="Smart Fill Layout",items=[
        ("GRID","Grid",""),("RANDOM","Random",""),("CLUSTER","Cluster",""),("EDGE","Edge",""),
        ("ALTERNATE","Alternate",""),("STACK","Stack","")])

    def invoke(self,context,event):
        setup_members(self,context)
        return context.window_manager.invoke_props_dialog(self,width=545,confirm_text="Save Collection")

    def draw(self,context):
        layout=self.layout
        layout.prop(self,"collection_id")
        layout.prop(self,"name")
        row=layout.row()
        row.prop(self,"layout_mode")
        row.prop(self,"spacing")
        if not self.rows:
            layout.label(text="In Browse Assets, select props and choose Add to a Collection.",icon='INFO')
        for item in self.rows:
            row=layout.row(align=True)
            row.prop(item,"use",text=item.label)
            row.prop(item,"weight")

    def execute(self,context):
        name=self.name.strip()
        members=[{"id":item.asset_id,"weight":item.weight} for item in self.rows if item.use]
        if not name or not members:
            self.report({'ERROR'},"Enter a collection name and include at least one asset.")
            return {'CANCELLED'}
        old=catalog.records(context.scene).get(self.collection_id)
        fallback={"id":"user.collection."+uuid4().hex,"type":"SET","category":"My Collections",
                  "source":"Curated in DetailKit","license":"Member assets keep their individual licenses",
                  "author":"Local artist","description":"Reusable selection of library props.","dimensions":[0,0,0],"tags":[]}
        entry={**({key:val for key,val in old.items() if not key.startswith("_")} if old and old.get("_editable") else fallback),
               "name":name,"members":members,"defaults":{"layout":self.layout_mode,"spacing":self.spacing}}
        try:
            def save(doc):
                rows=doc["collections"]
                rows[:]=[item for item in rows if item["id"]!=entry["id"]]+[entry]
            catalog.edit_state(save)
        except OSError as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},f"Saved {name} with {len(members)} assets.")
        return {'FINISHED'}


class DKL_OT_import_pack(bpy.types.Operator,ImportHelper):
    bl_idname="detailkit.asset_import_pack"
    bl_label="Import Local Asset Pack"
    filter_glob: StringProperty(default="*.zip;*.dkpack",options={'HIDDEN'})

    def execute(self,context):
        try:
            result=packs.import_pack(Path(self.filepath))
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},"Installed "+result["name"]+".")
        return {'FINISHED'}


class DKL_OT_export_pack(bpy.types.Operator,ExportHelper):
    bl_idname="detailkit.asset_export_pack"
    bl_label="Export My Assets as a Pack"
    filename_ext=".dkpack"
    filter_glob: StringProperty(default="*.dkpack",options={'HIDDEN'})
    pack_name: StringProperty(name="Pack Name",default="My DetailKit Assets",maxlen=128)

    def draw(self,context):
        self.layout.prop(self,"pack_name")
        self.layout.label(text="Includes your registered models and collection dependencies.")

    def execute(self,context):
        index=catalog.records(context.scene)
        try:
            packs.export_pack(Path(self.filepath),[row for row in index.values() if row.get("_editable")],
                              index,name=self.pack_name)
        except (OSError,ValueError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}
        self.report({'INFO'},"Exported the local asset pack.")
        return {'FINISHED'}


class DKL_OT_native(bpy.types.Operator):
    bl_idname="detailkit.asset_native_library"
    bl_label="Register Native Asset Library"
    bl_description="Add DetailKit asset folders to Blender's preferences without changing other libraries"
    variant: EnumProperty(name="Library",items=[
        ("STARTER","DetailKit Starter Props","Register native starter objects and collections"),
        ("USER","My DetailKit Assets","Register the separate folder of your saved native model assets"),
    ])

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=460,confirm_text="Register Library")

    def execute(self,context):
        path=catalog.NATIVE if self.variant=="STARTER" else user_library.native_user_dir()
        name="DetailKit Starter Props" if self.variant=="STARTER" else "My DetailKit Assets"
        old=next((lib for lib in context.preferences.filepaths.asset_libraries
                  if Path(bpy.path.abspath(lib.path)).resolve()==path.resolve()),None)
        if not old:
            result=bpy.ops.preferences.asset_library_add('EXEC_DEFAULT',directory=str(path),name=name)
            if result!={'FINISHED'}:
                self.report({'ERROR'},"Blender could not register the asset library.")
                return result
        self.report({'INFO'},name+" is available in Blender’s Asset Browser.")
        return {'FINISHED'}


class DKL_OT_cleanup(bpy.types.Operator):
    bl_idname="detailkit.asset_cleanup"
    bl_label="Clean Unused Library Sources"
    bl_description="Remove unreferenced DetailKit placement sources from this file"
    bl_options={'UNDO'}

    def execute(self,context):
        count=sources.cleanup()
        self.report({'INFO'},f"Cleaned {count} unused library sources.")
        return {'FINISHED'}


CLASSES=(DKL_Member,DKL_OT_capture,DKL_OT_import_model,DKL_OT_edit,DKL_OT_collection,
         DKL_OT_import_pack,DKL_OT_export_pack,DKL_OT_native,DKL_OT_cleanup)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

