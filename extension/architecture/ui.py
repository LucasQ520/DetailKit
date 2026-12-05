# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import lifecycle,schema
from .. import navigation as nav


def control(layout,name,text,icon='NONE',**values):
    op=layout.operator("detailkit."+name,text=text,icon=icon)
    for key,value in values.items():
        setattr(op,key,value)
    return op


def action(layout,name,text,icon='NONE'):
    control(layout,"arch_action",text,icon,action=name)


def settings(context,category):
    root=lifecycle.active(context)
    if root:
        config=root.detailkit_arch
        if config.component in schema.COMPONENTS and schema.COMPONENTS[config.component].category==category:
            return root,config
    return None,schema.draft(context.scene,category)


def dimensions(layout,c,spec,root):
    key=c.component
    row=layout.column(align=True)
    row.enabled=root is None or bpy.context.mode=='OBJECT'
    row.prop(c,"width",text="Diameter" if key in {'ROUND_DUCT','DOWNSPOUT','MANHOLE','FLOOR_DRAIN',
                                                 'HEX_BOLT','NUT','SCREW','RIVET','WASHER'} else "Width")
    if key not in {'ROUND_DUCT','DOWNSPOUT','MANHOLE','FLOOR_DRAIN','HEX_BOLT','NUT','SCREW','RIVET','WASHER',
                   'WELD','DRAIN_CHANNEL'}:
        row.prop(c,"height")
    if not spec.path:
        row.prop(c,"depth",text="Recess Depth" if key in {'FLOOR_DRAIN','MANHOLE','INSPECTION_COVER'} else "Depth")
    if spec.path and not root or key in {'DUCT_ELBOW','DUCT_TRANSITION','DUCT_REDUCER','DUCT_FLANGE'}:
        row.prop(c,"length")
    if key=='DRAIN_CHANNEL':
        row.prop(c,"depth",text="Channel Depth")
        row.prop(c,"covers")
    if key in {'HANDRAIL','SAFETY_RAIL','FENCE'}:
        row.prop(c,"spacing",text="Post Spacing")
    if key in {'VENT_LOUVER','VENT_GRILLE','EXHAUST_FAN'}:
        row.prop(c,"blade_count")
    if key=='VENT_LOUVER':
        row.prop(c,"blade_angle")
    if spec.category=='UTILITY':
        row.prop(c,"style")
    if key in {'FLOOR_DRAIN','MANHOLE','INSPECTION_COVER','DRAIN_CHANNEL'}:
        layout.label(text="Sits below the surrounding surface.",icon='INFO')


class Base:
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category="DetailKit"


class CategoryPanel(Base):
    bl_parent_id="DETAILKIT_PT_generators"
    bl_options={'HIDE_HEADER'}

    @classmethod
    def poll(cls,context):
        return nav.show(context,'GENERATORS',cls.category)

    def draw(self,context):
        root,c=settings(context,self.category)
        spec=schema.COMPONENTS.get(c.component)
        layout=self.layout
        if not spec:
            layout.label(text="Choose a component.",icon="INFO")
            return
        layout.label(text=spec.name,icon=spec.icon)
        dimensions(layout,c,spec,root)
        if root:
            if context.mode=='OBJECT':
                row=layout.row(align=True)
                if root[schema.TAG]=='PATH':
                    action(row,'PATH',"Edit Path",'EDITMODE_HLT')
                action(row,'REGEN',"Regenerate",'FILE_REFRESH')
                if root[schema.TAG]=='ARRAY':
                    layout.label(text=f"{len(lifecycle.parts(root))} linked parts")
            else:
                layout.label(text="Return to Object Mode to regenerate.")
        else:
            row=layout.column(align=True)
            row.scale_y=1.15
            control(row,"arch_interact","Draw Path" if spec.path else "Place on Surface",
                    'GREASEPENCIL' if spec.path else 'ORIENTATION_NORMAL',category=self.category)
            control(row,"arch_create","At Cursor",'PIVOT_CURSOR',category=self.category,method='CURSOR')
            if spec.path:
                control(layout,"arch_create","Use Selected Curve",'CURVE_DATA',category=self.category,method='CURVE')
                layout.label(text="Click points. Enter to finish.")
            else:
                layout.label(text="Click a mesh to place.")


class AdvancedPanel(Base):
    bl_label="Advanced"
    bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        return bool(settings(context,cls.category)[1].component)

    def draw(self,context):
        root,c=settings(context,self.category)
        key=c.component
        spec=schema.COMPONENTS[key]
        layout=self.layout
        layout.enabled=context.mode=='OBJECT'
        layout.prop(c,"detail")
        layout.prop(c,"thickness",text="Rail Thickness" if spec.category=='STRUCTURE' else "Wall / Part Thickness")
        if spec.path or key=='DUCT_ELBOW':
            layout.prop(c,"radius")
            if key=='WELD':
                layout.prop(c,"angle",text="Seam Roll")
        if key in {'DUCT_REDUCER','DUCT_TRANSITION'}:
            layout.prop(c,"reduction")
        if key in {'DUCT_ELBOW','DUCT_REDUCER','DUCT_FLANGE','DOWNSPOUT'}:
            layout.prop(c,"profile")
        if key in {'RECT_DUCT','ROUND_DUCT','DUCT_ELBOW','DUCT_SUPPORT','DOWNSPOUT','WALL_LADDER'}:
            layout.prop(c,"supports")
            if c.supports:
                layout.prop(c,"spacing",text="Support Interval" if key!='WALL_LADDER' else "Rung Spacing")
                if key in {'RECT_DUCT','ROUND_DUCT','DUCT_ELBOW','DUCT_SUPPORT'}:
                    layout.prop(c,"ceiling")
                    if spec.path:
                        layout.prop(c,"depth",text="Support Stand-off")
        if key in {'RECT_DUCT','ROUND_DUCT','DUCT_ELBOW','DUCT_REDUCER','DUCT_TRANSITION'}:
            layout.prop(c,"flanges")
        if key in {'HANDRAIL','SAFETY_RAIL','FENCE','WINDOW_BARS'}:
            layout.prop(c,"rail_count")
            if key in {'FENCE','WINDOW_BARS'}:
                layout.prop(c,"bar_spacing")
            if spec.path:
                layout.prop(c,"end_posts")
            layout.prop(c,"plates")
        if key in {'DRAIN_CHANNEL','DRAIN_GRATE','FLOOR_DRAIN','PERFORATED','WELD','TREAD'}:
            layout.prop(c,"spacing",text="Cover Interval" if key=='DRAIN_CHANNEL' else "Spacing")
            if key=='DRAIN_CHANNEL' and c.covers=='GRATE':
                layout.prop(c,"bar_spacing",text="Grate Bar Spacing")
        for name in ("primary","secondary","accent"):
            layout.prop(c,name)
        if not root:
            layout.prop(c,"offset")
            if not spec.path:
                layout.prop(c,"angle")
            layout.prop(context.scene,"detailkit_snap_ports")
        else:
            self.editing(layout,context,root,c,key)

    @staticmethod
    def editing(layout,context,root,c,key):
        layout.separator()
        if root.detailkit_ports:
            layout.label(text=f"{len(root.detailkit_ports)} connection points",icon='EMPTY_AXIS')
        if root.detailkit_port_bindings:
            for link in root.detailkit_port_bindings:
                layout.label(text=link.owner_name+" / "+link.key,icon='LINKED' if link.owner else 'ERROR')
            action(layout,'DETACH',"Clear Connections",'UNLINKED')
        if key in {'DRAIN_CHANNEL','FLOOR_DRAIN','MANHOLE','INSPECTION_COVER'}:
            layout.prop(c,"recess_target")
            row=layout.row(align=True)
            action(row,'RECESS',"Add Recess",'MOD_BOOLEAN')
            if c.cutter:
                action(row,'CLEAR_RECESS',"Remove",'X')
            layout.label(text="Adds an editable Boolean to the target.")
        row=layout.row(align=True)
        action(row,'SELECT',"Select Results",'RESTRICT_SELECT_OFF')
        action(row,'COPY',"Editable Mesh Copy",'MESH_DATA')
        action(layout,'DUPLICATE',"Duplicate Generator",'DUPLICATE')
        action(layout,'DELETE',"Delete Generator",'TRASH')


class DKA_PT_patterns(Base,bpy.types.Panel):
    bl_idname="DKA_PT_patterns"
    bl_parent_id="DKA_PT_micro"
    bl_label="Repeat Placement"
    bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        _,c=settings(context,'MICRO')
        spec=schema.COMPONENTS.get(c.component)
        return bool(spec and spec.repeat)

    def draw(self,context):
        root,c=settings(context,'MICRO')
        layout=self.layout
        if root and root[schema.TAG]!='ARRAY':
            layout.label(text="Deselect to use the draft for a pattern.")
            return
        layout.prop(c,"array_mode")
        layout.prop(c,"spacing")
        layout.prop(c,"angle")
        layout.prop(c,"offset")
        if c.array_mode=='GRID':
            row=layout.row(align=True)
            row.prop(c,"columns")
            row.prop(c,"rows")
            layout.label(text="Grid is centered on the 3D Cursor.")
        else:
            if c.repeat_target:
                layout.label(text=c.repeat_target.name,icon='OBJECT_DATA')
            if root:
                layout.label(text=f"{len(c.selection)} captured mesh elements")
            else:
                layout.operator("detailkit.arch_capture_pattern",icon='RESTRICT_SELECT_OFF')
                labels={'CURVE':"Select a curve in Object Mode.",'EDGES':"Select edges in Mesh Edit Mode.",
                        'FACES':"Select faces in Mesh Edit Mode.",'BORDER':"Select a mesh or planar faces."}
                layout.label(text=labels[c.array_mode])
        if c.array_mode=='BORDER':
            layout.prop(c,"border_inset")
        layout.prop(c,"maximum")
        if not root:
            control(layout,"arch_create","Generate Linked Pattern",'MOD_ARRAY',category='MICRO',method='REPEAT')


def panel_pair(key,label):
    simple="DKA_PT_"+key.lower()
    advanced=simple+"_advanced"
    return (
        type(simple,(CategoryPanel,bpy.types.Panel),{"__module__":__name__,"bl_idname":simple,"bl_label":label,"category":key}),
        type(advanced,(AdvancedPanel,bpy.types.Panel),{"__module__":__name__,"bl_idname":advanced,
                                                      "bl_parent_id":simple,"category":key}),
    )


CLASSES=tuple(cls for key,label in schema.CATEGORIES.items() for cls in panel_pair(key,label))+(DKA_PT_patterns,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
