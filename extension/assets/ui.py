# SPDX-License-Identifier: GPL-3.0-or-later
"""Wide native Blender asset chooser, with a short shelf of context-specific actions."""
from collections import OrderedDict

import bpy
import bpy.utils.previews
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import actions, catalog
from ..decals import library as decals
from ..ui import ViewportPanel
from .. import navigation as nav

PAGE_SIZE=15
NO_ITEMS=[("NONE","No matching assets","")]
ICONS={"MESH":"MESH_DATA","GROUP":"OUTLINER_COLLECTION","SET":"ASSET_MANAGER","DECAL":"IMAGE_DATA",
       "GENERATOR":"MOD_BUILD","PRESET":"PRESET","MATERIAL":"MATERIAL"}
_preview=None
_recent_icons=OrderedDict()
_visible_cache=None
# Blender holds RNA enum string pointers. Retain item tuples for the life of their dialog.


def icon_for(row):
    if row.get("scene_image"):
        return decals.thumbnail(row["scene_image"])
    thumbnail=row.get("thumbnail")
    if not thumbnail:
        return 0
    try:
        path=catalog.file_at(row["_root"],thumbnail)
        key=str(path)
        if key in _preview:
            _recent_icons.move_to_end(key)
            return _preview[key].icon_id
        if not path.is_file():
            return 0
        if len(_preview)>=240:
            removed,_=_recent_icons.popitem(last=False)
            del _preview[removed]
        value=_preview.load(key,key,'IMAGE').icon_id
        _recent_icons[key]=None
        return value
    except (OSError,ValueError,RuntimeError):
        return 0


def tool_items():
    return [("ANY","Any Tool",""),("SURFACE","Surface Placement",""),("FILL","Smart Fill",""),
            ("STACK","Smart Stack",""),("BRUSH","Clutter Brush",""),("PATH","Path Placement","")]


_enum_strings={}


def preserve(key,items):
    dictionary=_enum_strings.setdefault(key,{})
    return [dictionary.setdefault(item,item) for item in items]


def category_items(self,context):
    if not context or not context.scene:
        return [("ALL","All Categories","")]
    rows=catalog.records(context.scene)
    names=sorted({row["category"] for row in rows.values()},key=str.casefold)
    return preserve("category",[("ALL","All Categories","")]+[(name,name,"") for name in names])


def list_entries(op,context):
    if not context or not context.scene:
        return []
    global _visible_cache
    scene=context.scene
    state=catalog.stored_state()
    key=(scene.as_pointer(),len(scene.detailkit_decal_assets),op.tool,op.query,op.category,op.category_menu,op.tags,op.asset_type,op.view)
    if _visible_cache and _visible_cache[0]==key and _visible_cache[1] is state:
        return _visible_cache[2]
    index=catalog.records(scene)
    view=op.tool if op.tool!="ANY" else ""
    rows=catalog.visible((row for row in index.values() if not view or actions.place_actions(row,view)),
                         op.query,op.category if op.category_menu=="ALL" else op.category_menu,op.tags,"" if op.asset_type=="ALL" else op.asset_type,op.view,state)
    _visible_cache=(key,state,rows)
    return rows


def page_rows(op,context):
    rows=list_entries(op,context)
    size=12 if op.direct else PAGE_SIZE
    page=min(op.page-1,max(0,(len(rows)-1)//size))
    return rows[page*size:(page+1)*size],page,len(rows)


def asset_items(self,context):
    rows,_,_=page_rows(self,context)
    return preserve("assets",[(row["id"],row["name"],row["description"],0,i+1)
                              for i,row in enumerate(rows)]+[("NONE","Choose an asset","",0,0)])


def current_row(op,context):
    rows,_,_=page_rows(op,context)
    return next((row for row in rows if row["id"]==op.asset),rows[0] if rows else None)


def action_items(self,context):
    row=current_row(self,context)
    if not row:
        return NO_ITEMS
    entries=actions.place_actions(row,self.tool if self.tool!="ANY" else "")
    # The fastest safe action in an empty file is cursor placement.
    if context and not any(obj.type=='MESH' for obj in (getattr(context,"visible_objects",None) or ())):
        entries=sorted(entries,key=lambda item:item[0]!="CURSOR")
    if self.tool=="ANY":
        entries.append(("FAVORITE","Toggle Favorite","Save or remove this asset in Favorites"))
    return preserve("actions",entries) or NO_ITEMS


def variant_items(self,context):
    row=current_row(self,context)
    variants=[("DEFAULT","Default","Use the original material and model")]
    if row:
        variants.extend((f"VAR{i}",variant["name"],"") for i,variant in enumerate(row.get("variants",[])))
    return preserve("variants",variants)


def reset_action(self,context):
    self.variant="DEFAULT"
    self.action=action_items(self,context)[0][0]


def clear_selection(self,_context):
    if self.clear_staged:
        self.staged=""
        self.clear_staged=False


def page_reset(self,context):
    self.page=1
    page_change(self,context)


def page_change(self,context):
    self.asset="NONE"
    reset_action(self,context)


def change_asset(self,context):
    reset_action(self,context)
    if self.pick_multiple and self.asset not in ("","NONE"):
        choices=self.staged.split()
        if self.asset in choices:
            choices.remove(self.asset)
        elif len(choices)<60:
            choices.append(self.asset)
        self.staged=" ".join(choices)


class DKL_OT_browser(bpy.types.Operator):
    bl_idname="detailkit.asset_browser"
    bl_label="DetailKit Asset Library"
    bl_description="Browse included props, generators, decals and your own assets"
    bl_options={'UNDO'}
    query: StringProperty(name="Search",update=page_reset)
    category: StringProperty(name="Category",options={'HIDDEN'},update=page_reset)
    category_menu: EnumProperty(name="Category",items=category_items,update=page_reset)
    tags: StringProperty(name="Tags",update=page_reset)
    asset_type: EnumProperty(name="Type",items=[("ALL","All Types","")]+[(key,name,"") for key,name in catalog.TYPE_NAMES.items()],
                             update=page_reset)
    view: EnumProperty(name="Show",items=[("ALL","All Assets",""),("FAVORITES","Favorites",""),("RECENT","Recently Used","")],
                       update=page_reset)
    tool: EnumProperty(items=tool_items(),options={'SKIP_SAVE'})
    direct: BoolProperty(options={'HIDDEN','SKIP_SAVE'})
    show_information: BoolProperty(name="Asset Information")
    filters: BoolProperty(name="More Filters")

    page: IntProperty(name="Page",default=1,min=1,soft_max=9,update=page_change)
    asset: EnumProperty(name="Asset",items=asset_items,update=change_asset)
    action: EnumProperty(name="Action",items=action_items)
    variant: EnumProperty(name="Variant",items=variant_items)
    pick_multiple: BoolProperty(name="Select Multiple",description="Click assets to add or remove them from this selection")
    staged: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    clear_staged: BoolProperty(name="Clear Selection",update=clear_selection)
    append: BoolProperty(name="Keep Existing Sources",default=False)
    favorite: BoolProperty(name="Toggle Favorite",description="Change the selected asset's favorite status when applying")
    favorite_only: BoolProperty(name="Only Update Favorite",description="Toggle the favorite without running the selected action")

    @classmethod
    def poll(cls,context):
        return context.area and context.area.type=='VIEW_3D'

    def invoke(self,context,event):
        global _visible_cache
        try:
            _visible_cache=None
            catalog.stored_state()
            self.staged=""
            self.favorite=self.favorite_only=False
            page_reset(self,context)
            if self.direct and self.tool=="ANY":
                return context.window_manager.invoke_popup(self,width=max(450,min(775,context.window.width-56)))
            return context.window_manager.invoke_props_dialog(
                self,width=max(430,min(760,context.window.width-56)),title="DetailKit Asset Library",
                confirm_text="Use Selected Assets" if self.direct else "Apply")
        except (OSError,ValueError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}

    def check(self,context):
        return True

    def draw(self,context):
        layout=self.layout
        row=layout.row(align=True)
        row.prop(self,"query",text="",icon='VIEWZOOM')
        if self.direct:
            row.prop(self,"category_menu",text="")
            row.prop(self,"filters",text="",icon='FILTER',toggle=True)
            if self.filters:
                filters=layout.row(align=True)
                filters.prop(self,"view",text="")
                filters.prop(self,"asset_type",text="")
                filters.prop(self,"tags",text="Tags")
        else:
            row.prop(self,"view",text="")
            row.prop(self,"asset_type",text="")
            filters=layout.row(align=True)
            filters.prop(self,"category_menu",text="")
            filters.prop(self,"tags",text="Tags")
        tabs=layout.row(align=True)
        tabs.prop(self,"pick_multiple")
        staged=set(self.staged.split()) if self.pick_multiple else set()
        if staged:
            tabs.label(text=f"{len(staged)} selected")
            tabs.prop(self,"clear_staged",text="",icon="X")
        cards,page,total=page_rows(self,context)
        if not cards:
            layout.label(text="No matching assets. Try clearing the search or filters.",icon='INFO')
            return
        state=catalog.stored_state()
        starred=set(state["favorites"])
        columns=4 if self.direct else 5
        for start in range(0,len(cards),columns):
            band=layout.row(align=True)
            entries=cards[start:start+columns]
            for item in entries:
                tile=band.box().column(align=True)
                icon=icon_for(item)
                image=tile.row()
                image.alignment='CENTER'
                if icon:
                    image.template_icon(icon_value=icon,scale=4.25 if self.direct else 3.4)
                else:
                    image.scale_y=2.15
                    image.label(text="",icon=ICONS[item["type"]])
                icon_name='CHECKMARK' if item["id"] in staged else ('SOLO_ON' if item["id"] in starred else 'NONE')
                tile.prop_enum(self,"asset",item["id"],text=item["name"],icon=icon_name)
            for _ in range(columns-len(entries)):
                band.column().separator()
        size=12 if self.direct else PAGE_SIZE
        pages=(total+size-1)//size
        pagination=layout.row(align=True)
        pagination.label(text=f"{total} assets  ·  Page {page+1} of {pages}")
        if pages>1:
            pagination.prop(self,"page",text="Page")
        current=current_row(self,context)
        if not current:
            return
        if self.direct:
            direct_actions(layout,self,context,current)
            if not self.show_information:
                return
        box=layout.box()
        header=box.row()
        header.label(text=current["name"],icon=ICONS[current["type"]])
        header.label(text=current["category"])
        if current["description"]:
            box.label(text=current["description"])
        dimensions=catalog.dimensions(current)
        if any(dimensions):
            box.label(text=" × ".join(f"{dim:.3f}" for dim in dimensions)+" m")
        detail=box.row()
        detail.label(text=current.get("source","DetailKit"))
        detail.label(text=" · ".join(filter(None,(current.get("author"),current.get("license")))))
        if current.get("tags"):
            box.label(text=" · ".join(current["tags"]))
        if current["type"]=="SET":
            box.label(text=f"{len(current.get('members',[]))} referenced assets")
        if current.get("variants"):
            box.prop(self,"variant")
        if current["type"] in {"MESH","GROUP","SET","DECAL"}:
            copy=box.operator("detailkit.asset_quick_action",text="Copy Asset ID",icon='COPYDOWN')
            copy.assets,copy.action=current["id"],"COPY_ID"
        if self.direct:
            return
        row=layout.row(align=True)
        row.prop(self,"action")
        row.prop(self,"favorite",text="",icon='SOLO_ON' if current["id"] in starred else 'SOLO_OFF')
        if self.favorite:
            row.label(text="Apply to update Favorites.")
        if current.get("file") or current.get("image"):
            try:
                available=catalog.file_at(current["_root"],current.get("file") or current["image"]).is_file()
            except (OSError,ValueError):
                available=False
            if not available:
                box.label(text="Source file missing. Restore the source or reinstall its pack.",icon="ERROR")
        if self.action in {"FILL","STACK","PATH","BRUSH","PLACE","CHOOSE"}:
            layout.prop(self,"append")

    def execute(self,context):
        row=current_row(self,context)
        if not row:
            self.report({'WARNING'},"Choose an asset first.")
            return {'CANCELLED'}
        try:
            if self.favorite:
                catalog.toggle_favorite(row["id"])
                self.report({'INFO'},"Updated Favorites.")
                return {'FINISHED'}
            action=self.action or next(iter(action_items(self,context)))[0]
            if action=="FAVORITE":
                catalog.toggle_favorite(row["id"])
                self.report({'INFO'},"Updated Favorites.")
                return {'FINISHED'}
            if action=="COPY_SET":
                return hand_off(bpy.ops.detailkit.asset_set('INVOKE_DEFAULT',template_id=row["id"]))
            if action=="EDIT":
                return hand_off(bpy.ops.detailkit.asset_edit('INVOKE_DEFAULT',entry_id=row["id"]))
            index=catalog.records(context.scene)
            chosen=[index[key] for key in self.staged.split() if key in index] if self.pick_multiple else []
            if action=="COLLECTION":
                ids=" ".join(entry["id"] for entry in chosen or [row])
                return hand_off(bpy.ops.detailkit.asset_set('INVOKE_DEFAULT',members=ids))
            variant="Default"
            if self.variant.startswith("VAR"):
                variants=row.get("variants",[])
                i=int(self.variant[3:])
                if i<len(variants):
                    variant=variants[i]["name"]
            if action in actions.PLACEMENT_ACTIONS or action=="CHOOSE":
                chosen=[entry for entry in chosen if entry["type"] in {"MESH","GROUP","SET"}]
            else:
                chosen=[]
            result,message=actions.execute(context,chosen or [row],action,variant if not chosen else "Default",
                                           tool=self.tool,append=self.append)
            if message:
                self.report({'INFO'},message)
            return hand_off(result)
        except (OSError,RuntimeError,ValueError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


QUICK_LABELS={
    "PLACE":"Place on Surface", "CURSOR":"Place at Cursor", "FILL":"Fill a Surface",
    "BRUSH":"Paint Objects", "STACK":"Stack Objects", "PATH":"Repeat Along Path",
    "CHOOSE":"Use Selected Assets", "DECAL":"Place Decal", "PAINT":"Paint Decals",
    "DRAW":"Draw in Viewport", "SURFACE_GEN":"Place Component", "LOAD":"Open in Generate",
    "CREATE":"Create Component", "MATERIAL":"Apply Material",
    "COPY_SET":"Copy Collection", "EDIT":"Edit Entry", "COLLECTION":"Add to Collection",
}


def direct_actions(layout,browser,context,current):
    header=layout.row(align=True)
    header.label(text=current["name"],icon=ICONS[current["type"]])
    header.prop(browser,"show_information",text="",icon='INFO',toggle=True)
    starred=current["id"] in catalog.stored_state()["favorites"]
    favorite=header.operator("detailkit.asset_quick_action",text="",icon='SOLO_ON' if starred else 'SOLO_OFF')
    favorite.assets,favorite.action=current["id"],"FAVORITE"
    variant="Default"
    if current.get("variants"):
        layout.prop(browser,"variant")
        if browser.variant.startswith("VAR"):
            options=current.get("variants",[])
            index=int(browser.variant[3:])
            if index<len(options):
                variant=options[index]["name"]
    chosen=browser.staged if browser.pick_multiple and browser.staged else current["id"]
    choices=[entry[0] for entry in action_items(browser,context) if entry[0] not in {"FAVORITE","NONE"}]
    if not choices:
        return
    if browser.tool!="ANY":
        layout.prop(browser,"append")
        return
    primary=layout.row()
    primary.scale_y=1.36
    make_quick_button(primary,choices[0],chosen,browser,variant,current["id"])
    for offset in range(1,len(choices),3):
        band=layout.row(align=True)
        for action in choices[offset:offset+3]:
            make_quick_button(band,action,chosen,browser,variant,current["id"])


def make_quick_button(layout,action,chosen,browser,variant,current):
    controls=layout.operator("detailkit.asset_quick_action",text=QUICK_LABELS.get(action,action))
    controls.assets=chosen if action in {"CHOOSE","COLLECTION"}|set(actions.PLACEMENT_ACTIONS) else current
    controls.tool=browser.tool
    controls.action=action
    controls.variant=variant
    controls.append=browser.append


class DKL_OT_quick_action(bpy.types.Operator):
    bl_idname="detailkit.asset_quick_action"
    bl_label="Use Asset"
    bl_options={'UNDO'}
    assets: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    tool: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    variant: StringProperty(default="Default",options={'HIDDEN','SKIP_SAVE'})
    append: BoolProperty(options={'HIDDEN','SKIP_SAVE'})

    def execute(self,context):
        try:
            index=catalog.records(context.scene)
            rows=[index[key] for key in self.assets.split() if key in index]
            if not rows:
                raise ValueError("Choose an available asset first.")
            row=rows[0]
            if self.action=="FAVORITE":
                catalog.toggle_favorite(row["id"])
                return {'FINISHED'}
            if self.action=="COPY_ID":
                context.window_manager.clipboard=row["id"]
                self.report({'INFO'},"Asset ID copied.")
                return {'FINISHED'}
            if self.action=="COPY_SET":
                return hand_off(bpy.ops.detailkit.asset_set('INVOKE_DEFAULT',template_id=row["id"]))
            if self.action=="EDIT":
                return hand_off(bpy.ops.detailkit.asset_edit('INVOKE_DEFAULT',entry_id=row["id"]))
            if self.action=="COLLECTION":
                return hand_off(bpy.ops.detailkit.asset_set('INVOKE_DEFAULT',members=self.assets))
            if self.action in {"PLACE","BRUSH","DECAL","PAINT","DRAW","SURFACE_GEN"}:
                # Run viewport modal tools after the native picker has dismissed itself.
                snapshot=(tuple(item["id"] for item in rows),self.action,self.variant,self.tool,self.append)
                window,area=context.window,context.area

                def start():
                    if not any(win==window for win in bpy.context.window_manager.windows):
                        return None
                    if not any(candidate==area for candidate in window.screen.areas):
                        return None
                    region=next(item for item in area.regions if item.type=="WINDOW")
                    with bpy.context.temp_override(window=window,area=area,region=region):
                        op=bpy.ops.detailkit.asset_run_choice
                        op(assets=" ".join(snapshot[0]),action=snapshot[1],variant=snapshot[2],
                           tool=snapshot[3],append=snapshot[4])
                    return None

                bpy.app.timers.register(start,first_interval=.12)
                return {'FINISHED'}
            return self.run_choice(context,rows)
        except (OSError,RuntimeError,ValueError) as error:
            self.report({'WARNING'},str(error))
            return {'CANCELLED'}

    def run_choice(self,context,rows):
        result,message=actions.execute(context,rows,self.action,self.variant,
                                       tool=self.tool,append=self.append)
        if message:
            self.report({'INFO'},message)
        return hand_off(result)


class DKL_OT_run_choice(bpy.types.Operator):
    bl_idname="detailkit.asset_run_choice"
    bl_label="Use Chosen Asset"
    bl_options={'INTERNAL','UNDO'}
    assets: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    tool: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    variant: StringProperty(default="Default",options={'HIDDEN','SKIP_SAVE'})
    append: BoolProperty(options={'HIDDEN','SKIP_SAVE'})

    def execute(self,context):
        try:
            index=catalog.records(context.scene)
            rows=[index[key] for key in self.assets.split()]
            return DKL_OT_quick_action.run_choice(self,context,rows)
        except (OSError,RuntimeError,ValueError,KeyError) as error:
            self.report({'WARNING'},str(error))
            return {'CANCELLED'}


def hand_off(result):
    # A child operator has installed its own modal handler, so this dialog can finish.
    return {'FINISHED'} if result=={'RUNNING_MODAL'} else result


class DKL_PT_library(ViewportPanel,bpy.types.Panel):
    bl_idname="DKL_PT_library"
    bl_label="Library"
    bl_options={'HIDE_HEADER'}
    bl_parent_id="DETAILKIT_PT_home"
    @classmethod
    def poll(cls,context):
        return nav.show(context,"LIBRARY")

    def draw(self,context):
        row=self.layout.row()
        row.scale_y=1.3
        row.operator("detailkit.asset_browser",text="Browse Assets",icon='ASSET_MANAGER').direct=True


class DKL_PT_manage_library(ViewportPanel,bpy.types.Panel):
    bl_idname="DKL_PT_manage_library"
    bl_label="Manage Library"
    bl_parent_id="DKL_PT_library"
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        layout=self.layout
        layout.operator("detailkit.asset_capture",icon='ADD')
        layout.operator("detailkit.asset_import_model",icon='IMPORT')
        layout.operator("detailkit.asset_set",icon='OUTLINER_COLLECTION')
        layout.operator("detailkit.asset_import_pack",icon='PACKAGE')
        layout.operator("detailkit.asset_export_pack",icon='EXPORT')
        layout.operator("detailkit.asset_native_library",icon='FILE_FOLDER')
        layout.operator("detailkit.asset_cleanup",icon='TRASH')


CLASSES=(DKL_OT_browser,DKL_OT_quick_action,DKL_OT_run_choice,DKL_PT_library,DKL_PT_manage_library)


def register():
    global _preview
    _preview=bpy.utils.previews.new()
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    global _preview,_visible_cache
    _visible_cache=None
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    bpy.utils.previews.remove(_preview)
    _preview=None
    _recent_icons.clear()
    _enum_strings.clear()

