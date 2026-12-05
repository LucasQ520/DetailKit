# SPDX-License-Identifier: GPL-3.0-or-later
"""Thumbnail choices shared by the artist-facing tool panels."""

from math import ceil
from textwrap import wrap

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import navigation as nav
from .assets import actions, catalog


def rows(context, kind, query="", category=""):
    records=catalog.records(context.scene)
    found=catalog.visible(records.values(),query=query,category=category,kind=kind)
    if kind=="DECAL" and not query and not category:
        priority=("northline_poster","service_arrow","hot_oil_warning")
        order={f"detailkit.decal.{value}":i for i,value in enumerate(priority)}
        found.sort(key=lambda row:order.get(row["id"],len(priority)))
    if kind=="GENERATOR" and (category=="Pipes and Cables" or query):
        found.extend(row for row in catalog.visible(records.values(),query=query,category=category,kind="PRESET")
                     if row.get("generator"))
    if kind=="GENERATOR" and not query and not category:
        order={name:i for i,name in enumerate(("PIPE","CABLE","RECT_DUCT"))}
        found.sort(key=lambda row:order.get(row.get("generator"),len(order)))
    return found


def readable(layout, text, *, icon='NONE'):
    for i,line in enumerate(wrap(text,width=30,break_long_words=True)[:2]):
        layout.label(text=line,icon=icon if not i else 'NONE')


class DETAILKIT_OT_picker_category(bpy.types.Operator):
    bl_idname="detailkit.picker_category"
    bl_label="Filter Thumbnails"
    kind: StringProperty(options={'SKIP_SAVE'})
    category: StringProperty(options={'SKIP_SAVE'})

    def execute(self,context):
        state=nav.page(context)
        prefix=self.kind.lower()
        setattr(state,prefix+"_category",self.category)
        setattr(state,prefix+"_page",0)
        return {'FINISHED'}


class DETAILKIT_MT_decal_categories(bpy.types.Menu):
    bl_label="Decal Categories"

    def draw(self,context):
        category_menu(self.layout,context,"DECAL")


class DETAILKIT_MT_generator_categories(bpy.types.Menu):
    bl_label="Component Categories"

    def draw(self,context):
        category_menu(self.layout,context,"GENERATOR")


def category_menu(layout,context,kind):
    for value in ["",*sorted({item["category"] for item in rows(context,kind)})]:
        op=layout.operator("detailkit.picker_category",text=value or "All Categories")
        op.kind=kind
        op.category=value


class DETAILKIT_OT_picker_page(bpy.types.Operator):
    bl_idname="detailkit.picker_page"
    bl_label="Browse Thumbnails"
    kind: StringProperty(options={'SKIP_SAVE'})
    page: IntProperty(min=0,options={'SKIP_SAVE'})

    def execute(self,context):
        setattr(nav.page(context),self.kind.lower()+"_page",self.page)
        return {'FINISHED'}


class DETAILKIT_OT_choose_tile(bpy.types.Operator):
    bl_idname="detailkit.choose_tile"
    bl_label="Choose Asset"
    bl_options={'UNDO'}
    asset_id: StringProperty(options={'SKIP_SAVE'})
    label: StringProperty(options={'SKIP_SAVE'})
    use: EnumProperty(items=[("ACTIVE","Use",""),("MIX","Toggle variation","")],options={'SKIP_SAVE'})

    @classmethod
    def description(cls,context,properties):
        return ("Add or remove "+properties.label+" from the brush mix"
                if properties.use=="MIX" else "Choose "+properties.label)

    def execute(self,context):
        row=catalog.records(context.scene).get(self.asset_id)
        if not row:
            self.report({'WARNING'},"This asset is no longer available.")
            return {'CANCELLED'}
        try:
            if row["type"]=="DECAL":
                scene=context.scene
                previous=scene.detailkit_decal_active
                asset=scene.detailkit_decal_assets[actions.select_decal(scene,row)]
                if self.use=="MIX":
                    asset.variation=not asset.variation
                    scene.detailkit_decal_active=previous
                else:
                    scene.detailkit_decal.texture.image=None
                return {'FINISHED'}
            return actions.generator(context,row,"LOAD")
        except (ValueError,OSError,RuntimeError) as error:
            self.report({'ERROR'},str(error))
            return {'CANCELLED'}


class DETAILKIT_OT_browse_components(bpy.types.Operator):
    bl_idname="detailkit.browse_components"
    bl_label="Choose Component"

    def execute(self,context):
        nav.page(context).generator_picking=True
        return {'FINISHED'}


def draw(layout,context,kind,*,marked=None,mix=False):
    from .assets.ui import ICONS, icon_for
    state=nav.page(context)
    prefix=kind.lower()
    category=getattr(state,prefix+"_category")
    entries=rows(context,kind,getattr(state,prefix+"_query"),category)
    row=layout.row(align=True)
    row.prop(state,prefix+"_query",text="",icon='VIEWZOOM')
    row.menu("DETAILKIT_MT_"+prefix+"_categories",text="",
             icon='FILTER' if not category else 'CHECKMARK')
    if category:
        readable(layout,category)
    if not entries:
        readable(layout,"No matches. Change your search or category.",icon='INFO')
        return
    size=3 if kind=="DECAL" else 6
    pages=ceil(len(entries)/size)
    page=min(pages-1,getattr(state,prefix+"_page"))
    batch=entries[page*size:(page+1)*size]
    for start in range(0,len(batch),3):
        band=layout.row(align=True)
        for item in batch[start:start+3]:
            tile=band.box().column(align=True)
            picture=tile.row(align=True)
            picture.alignment='CENTER'
            icon=icon_for(item)
            if icon:
                picture.template_icon(icon_value=icon,scale=2.55)
            else:
                picture.label(text="",icon=ICONS[item["type"]])
            selected=marked(item) if marked else False
            word=item["name"].split()[0]
            short=word if len(word)<=8 and kind=="GENERATOR" else "Choose"
            if mix:
                short="In Mix" if selected else "Add"
            op=tile.operator("detailkit.choose_tile",text=short,depress=selected,
                             icon='CHECKMARK' if selected and mix else 'NONE')
            op.asset_id,op.label,op.use=item["id"],item["name"],"MIX" if mix else "ACTIVE"
        for _ in range(3-len(batch[start:start+3])):
            band.column().separator()
    if pages>1:
        row=layout.row(align=True)
        prev=row.row(align=True)
        prev.enabled=page>0
        item=prev.operator("detailkit.picker_page",text="",icon='TRIA_LEFT')
        item.kind,item.page=kind,max(0,page-1)
        row.label(text=f"{page+1} / {pages}")
        next_row=row.row(align=True)
        next_row.enabled=page+1<pages
        item=next_row.operator("detailkit.picker_page",text="",icon='TRIA_RIGHT')
        item.kind,item.page=kind,min(pages-1,page+1)


CLASSES=(DETAILKIT_OT_picker_category,DETAILKIT_MT_decal_categories,DETAILKIT_MT_generator_categories,
         DETAILKIT_OT_picker_page,DETAILKIT_OT_choose_tile,DETAILKIT_OT_browse_components)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

