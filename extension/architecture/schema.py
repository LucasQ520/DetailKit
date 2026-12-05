# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import dataclass

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy.types import Material, Object, PropertyGroup, Scene


@dataclass(frozen=True)
class Component:
    category: str
    name: str
    width: float
    height: float
    depth: float
    length: float
    thickness: float
    spacing: float
    radius: float
    path: bool = False
    repeat: bool = False
    icon: str = 'MESH_CUBE'


CATEGORIES = {'VENT': "Ventilation", 'DRAIN': "Drainage", 'STRUCTURE': "Structures",
              'UTILITY': "Utilities", 'MICRO': "Micro Details"}


def vent(name,w,h,d,l,t,s,r,path=False,icon='MESH_CUBE'):
    return Component('VENT',name,w,h,d,l,t,s,r,path,icon=icon)


def drain(name,w,h,d,l,t,s,r,path=False,icon='MESH_CUBE'):
    return Component('DRAIN',name,w,h,d,l,t,s,r,path,icon=icon)


def structure(name,w,h,d,l,t,s,r,path=False,icon='MOD_ARRAY'):
    return Component('STRUCTURE',name,w,h,d,l,t,s,r,path,icon=icon)


def utility(name,w,h,d,t=.004,icon='OUTLINER_OB_MESH'):
    return Component('UTILITY',name,w,h,d,1,t,.15,.025,icon=icon)


def micro(name,w,h,d,l,t,s,r,repeat=True,icon='MOD_SCREW',path=False):
    return Component('MICRO',name,w,h,d,l,t,s,r,path=path,repeat=repeat,icon=icon)


COMPONENTS = {
    'RECT_DUCT': vent("Rectangular Duct",.54,.35,.18,2.4,.010,1.25,.38,True),
    'ROUND_DUCT': vent("Circular Duct",.38,.38,.18,2.4,.009,1.25,.43,True,'MESH_CYLINDER'),
    'DUCT_ELBOW': vent("Duct Elbow",.44,.32,.18,1.05,.010,.9,.51,icon='MOD_CURVE'),
    'DUCT_REDUCER': vent("Duct Reducer",.56,.38,.18,.58,.010,.9,.32),
    'DUCT_TRANSITION': vent("Rectangular-to-Round Transition",.58,.39,.18,.66,.010,.9,.32),
    'DUCT_FLANGE': vent("Connection Flange",.45,.32,.18,.071,.010,.9,.26,icon='MESH_TORUS'),
    'VENT_GRILLE': vent("Wall Ventilation Grille",.46,.30,.068,1,.016,.039,.045,icon='MOD_ARRAY'),
    'VENT_LOUVER': vent("Adjustable Louvers",.72,.52,.105,1,.022,.055,.075,icon='MOD_ARRAY'),
    'EXHAUST_FAN': vent("Exhaust Fan Unit",.57,.57,.205,1,.02,.055,.06,icon='MOD_FLUIDSIM'),
    'DUCT_SUPPORT': vent("Duct Mount and Ceiling Support",.57,.35,.32,1,.025,.12,.06),

    'DRAIN_CHANNEL': drain("Linear Drainage Channel",.34,.18,.23,3.6,.047,.61,.39,True),
    'DRAIN_GRATE': drain("Metal Drainage Grate",.31,.58,.045,1,.020,.041,.03,icon='MOD_ARRAY'),
    'DRAIN_COVER': drain("Modular Concrete Cover",.33,.58,.060,1,.022,.09,.03),
    'MANHOLE': drain("Circular Manhole Cover",.65,.65,.085,1,.036,.08,.03,icon='MESH_CIRCLE'),
    'INSPECTION_COVER': drain("Rectangular Inspection Cover",.55,.47,.080,1,.031,.084,.03),
    'FLOOR_DRAIN': drain("Interior Floor Drain",.21,.21,.092,1,.016,.027,.025,icon='MESH_CIRCLE'),
    'DOWNSPOUT': drain("Rainwater Downspout",.083,.083,.13,2.55,.004,1.02,.16,True,'MOD_CURVE'),

    'HANDRAIL': structure("Stair Handrail",.093,.96,.12,3.1,.046,1.03,.12,True),
    'SAFETY_RAIL': structure("Industrial Safety Railing",.14,1.10,.13,3.4,.049,1.25,.12,True),
    'FENCE': structure("Metal Fence",.15,1.74,.13,3.4,.049,1.37,.12,True),
    'WALL_LADDER': structure("Wall-Mounted Ladder",.49,3.15,.23,1,.040,.29,.12),
    'RAIL_BRACKET': structure("Wall Mounting Bracket",.075,.17,.13,1,.019,.15,.03),
    'WINDOW_BARS': structure("Window Security Bars",1.05,1.18,.125,1,.026,.16,.04),

    'JUNCTION_BOX': utility("Electrical Junction Box",.24,.20,.105),
    'DISTRIBUTION_PANEL': utility("Electrical Distribution Panel",.47,.60,.155),
    'AC_UNIT': utility("Outdoor Air-Conditioning Unit",.85,.57,.31,.016),
    'OUTLET': utility("Electrical Outlet",.086,.125,.030,.0025),
    'WALL_SWITCH': utility("Wall Switch",.087,.125,.030,.0025),
    'LIGHT_FIXTURE': utility("Industrial Light Fixture",.93,.16,.14,.010,'LIGHT_DATA'),
    'ACCESS_PANEL': utility("Inspection and Access Panel",.44,.52,.059),

    'HEX_BOLT': micro("Hex Bolt",.025,.025,.024,1,.008,.12,.02),
    'SCREW': micro("Slotted Screw",.018,.018,.016,1,.005,.12,.02),
    'NUT': micro("Hex Nut",.023,.023,.010,1,.004,.12,.02),
    'WASHER': micro("Washer",.026,.026,.003,1,.004,.12,.02),
    'RIVET': micro("Rivet",.013,.013,.007,1,.003,.095,.02),
    'HINGE': micro("Leaf Hinge",.085,.075,.011,1,.004,.17,.02),
    'WELD': micro("Weld Seam",.019,.019,.011,.50,.004,.018,.025,False,'MOD_CURVE',path=True),
    'PERFORATED': micro("Perforated Panel",.69,.47,.015,1,.010,.056,.03,False,'MESH_GRID'),
    'TREAD': micro("Diamond Tread Plate",.69,.48,.019,1,.007,.080,.055,False,'MESH_GRID'),
}

TAG = "detailkit_architecture"
PART = "detailkit_arch_part"
DATA = "detailkit_arch_data"


def length(name,default=.1):
    return FloatProperty(name=name,default=default,min=.0003,soft_max=8,subtype='DISTANCE')


class DKA_Ref(PropertyGroup):
    object: PointerProperty(type=Object)


class DKA_Index(PropertyGroup):
    index: IntProperty(min=0)


class DKA_Settings(PropertyGroup):
    component: StringProperty()
    service_entry: BoolProperty(options={"HIDDEN"})
    meter_face: BoolProperty(options={"HIDDEN"})
    tool_wall: BoolProperty(options={"HIDDEN"})
    width: length("Width")
    height: length("Height")
    depth: length("Depth / Stand-off")
    length: length("Run Length",2)
    thickness: length("Thickness",.01)
    radius: length("Corner Radius",.2)
    spacing: length("Interval",.75)
    bar_spacing: length("Vertical Bar Spacing",.115)
    border_inset: length("Border Inset",.035)
    blade_count: IntProperty(name="Blade Count",default=7,min=2,max=40)
    blade_angle: FloatProperty(name="Louver Angle",default=.42,min=-1.2,max=1.2,subtype='ANGLE')
    rail_count: IntProperty(name="Horizontal Rails",default=2,min=1,max=8)
    supports: BoolProperty(name="Supports",default=True)
    ceiling: BoolProperty(name="Ceiling Hangers",default=True)
    flanges: BoolProperty(name="Connection Flanges",default=True)
    end_posts: BoolProperty(name="End Posts",default=True)
    plates: BoolProperty(name="Mounting Plates",default=True)
    reduction: FloatProperty(name="Outlet Size Ratio",default=.65,min=.15,max=2,subtype='FACTOR')
    profile: EnumProperty(name="Profile",items=[('RECT',"Rectangular",""),('ROUND',"Circular","")])
    covers: EnumProperty(name="Channel Cover",items=[('GRATE',"Metal Grate",""),('CONCRETE',"Concrete Covers",""),
                                                     ('OPEN',"Open Channel","")])
    style: EnumProperty(name="Housing Variant",items=[('STANDARD',"Standard",""),('HEAVY',"Heavy Duty",""),
                                                      ('FLUSH',"Low Profile","")])
    detail: EnumProperty(name="Detail",items=[('LOW',"Low","Simpler profiles and fewer fasteners"),
                                              ('HIGH',"High","Rounded edges and secondary hardware")],default='HIGH')
    primary: PointerProperty(name="Body Material",type=Material)
    secondary: PointerProperty(name="Hardware Material",type=Material)
    accent: PointerProperty(name="Insert / Accent",type=Material)
    angle: FloatProperty(name="Placement Rotation",default=0,subtype='ANGLE')
    offset: FloatProperty(name="Surface Offset",default=.001,min=-10,soft_max=.25,subtype='DISTANCE')
    array_mode: EnumProperty(name="Repeat Layout",items=[(key,label,"") for key,label in (
        ('GRID',"Grid"),('CURVE',"Along Curve"),('EDGES',"Selected Edges"),
        ('FACES',"Across Faces"),('BORDER',"Panel Borders"))])
    rows: IntProperty(name="Rows",default=4,min=1,max=100)
    columns: IntProperty(name="Columns",default=6,min=1,max=100)
    maximum: IntProperty(name="Max Instances",default=250,min=1,max=1500)
    repeat_target: PointerProperty(name="Repeat Target",type=Object)
    selection: CollectionProperty(type=DKA_Index)
    recess_target: PointerProperty(name="Recess Target",type=Object,poll=lambda self,obj:obj.type=='MESH' and not obj.get(TAG) and not obj.get(PART))
    cutter: PointerProperty(type=Object)


def configure(settings,key):
    c=COMPONENTS[key]
    settings.component=key
    for attr in ("width","height","depth","length","thickness","spacing","radius"):
        setattr(settings,attr,getattr(c,attr))
    settings.bar_spacing={'WINDOW_BARS':.13,'DRAIN_CHANNEL':.043}.get(key,.115)
    settings.rail_count=1 if key=='HANDRAIL' else 2
    settings.profile='ROUND' if key in {'ROUND_DUCT','DOWNSPOUT'} else 'RECT'
    settings.blade_count=7 if key=='EXHAUST_FAN' else 8
    settings.reduction=.65
    settings.ceiling=key!='DUCT_SUPPORT'


def clone(source,target):
    for prop in source.bl_rna.properties:
        if not prop.is_readonly and prop.identifier!='cutter':
            setattr(target,prop.identifier,getattr(source,prop.identifier))
    target.selection.clear()
    for item in source.selection:
        target.selection.add().index=item.index


def draft(scene,category):
    return getattr(scene,"detailkit_arch_"+category.lower())


CLASSES=(DKA_Ref,DKA_Index,DKA_Settings)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for c in CATEGORIES:
        setattr(Scene,"detailkit_arch_"+c.lower(),PointerProperty(type=DKA_Settings))
    Scene.detailkit_arch_objects=CollectionProperty(type=DKA_Ref)
    Object.detailkit_arch=PointerProperty(type=DKA_Settings)
    Object.detailkit_arch_parts=CollectionProperty(type=DKA_Ref)


def unregister():
    del Object.detailkit_arch_parts
    del Object.detailkit_arch
    del Scene.detailkit_arch_objects
    for c in CATEGORIES:
        delattr(Scene,"detailkit_arch_"+c.lower())
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
