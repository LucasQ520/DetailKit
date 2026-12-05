# SPDX-License-Identifier: GPL-3.0-or-later
"""Original DetailKit starter prop construction. Geometry and shader assets are CC0."""
from math import cos, pi, sin
from random import Random

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


def material(name, color, rough=.45, metal=0, grain=0, scale=85, transmission=0):
    mat = bpy.data.materials.new("DK Starter · " + name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    for socket, value in (("Base Color", (*color, 1)), ("Roughness", rough),
                          ("Metallic", metal), ("Transmission Weight", transmission)):
        bsdf.inputs[socket].default_value = value
    if grain:
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        coords = nodes.new("ShaderNodeTexCoord")
        links.new(coords.outputs['Object'], tex.inputs['Vector'])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*(v * .69 for v in color), 1)
        ramp.color_ramp.elements[1].color = (*(v * 1.12 for v in color), 1)
        links.new(tex.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        variation=nodes.new("ShaderNodeMapRange")
        variation.inputs["To Min"].default_value=max(.14,rough-.075)
        variation.inputs["To Max"].default_value=min(.97,rough+.10)
        links.new(tex.outputs["Fac"],variation.inputs["Value"])
        links.new(variation.outputs["Result"],bsdf.inputs["Roughness"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = grain
        bump.inputs["Distance"].default_value = .002
        links.new(tex.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def palette():
    return dict(card=material("Kraft board", (.36,.19,.082),.81,grain=.22,scale=390),
                edge=material("Corrugated edge", (.15,.066,.027),.86,grain=.24,scale=570),
                tape=material("Kraft sealing tape", (.52,.31,.135),.52),
                pine=material("Raw pine", (.45,.26,.13),.66,grain=.27,scale=95),
                darkwood=material("Weathered timber", (.19,.11,.057),.82,grain=.35,scale=80),
                steel=material("Brushed steel", (.32,.36,.38),.32,.88, .15, 530),
                zinc=material("Galvanized zinc", (.49,.52,.51),.42,.72,.19,285),
                iron=material("Cast iron", (.042,.05,.054),.48,.62,.3,310),
                black=material("Black rubber", (.024,.026,.026),.69,grain=.25,scale=550),
                teal=material("Petrol polymer", (.029,.235,.223),.33,grain=.12),
                olive=material("Olive polymer", (.175,.225,.059),.45,grain=.13),
                orange=material("Safety orange", (.81,.155,.024),.37, grain=.1),
                blue=material("Workshop blue", (.036,.16,.32),.42,.2, .14),
                red=material("Oxide red", (.42,.054,.041),.44,.18,.17),
                cream=material("Ivory glaze", (.79,.70,.52),.24),
                porcelain=material("Off-white porcelain", (.81,.88,.86),.22),
                dark=material("Charcoal glaze", (.063,.081,.09),.25),
                honey=material("Honey stoneware", (.48,.23,.068),.36,grain=.15,scale=220),
                milk=material("Clouded food-safe plastic", (.60,.63,.57),.31,transmission=.32),
                amber=material("Amber glass", (.23,.077,.017),.19,transmission=.57),
                jade=material("Green glass", (.071,.20,.078),.23,transmission=.51),
                paper=material("Paper stock", (.72,.66,.53),.83,grain=.18,scale=460),
                text=material("Muted ink", (.085,.094,.088),.8),
                canvas=material("Natural canvas", (.39,.32,.2),.85,grain=.49,scale=640),
                indigo=material("Dyed canvas", (.045,.079,.135),.84,grain=.42,scale=650),
                leather=material("Oiled boot leather", (.153,.084,.045),.53,grain=.16,scale=580),
                binding=material("Boot collar lining", (.052,.036,.025),.84,grain=.24,scale=610),
                woven=material("Woven reed", (.50,.32,.136),.72,grain=.32,scale=200),
                refuse=material("Black refuse film", (.031,.039,.039),.3,grain=.27,scale=125),
                leaf=material("Dry copper leaf", (.37,.096,.022),.72,grain=.21,scale=750),
                yellowleaf=material("Dry ochre leaf", (.50,.26,.036),.73,grain=.22,scale=750),
                mortar=material("Brick fracture", (.34,.176,.094),.86,grain=.45,scale=230),
                brick=material("Fired clay", (.47,.115,.062),.78,grain=.42,scale=250),
                stone=material("Granite aggregate", (.28,.298,.275),.73,grain=.48,scale=300),
                gold=material("Brass", (.57,.32,.095),.31,.82, .14, 290))


class Prop:
    def __init__(self, materials):
        self.materials = materials
        self.vertices, self.faces, self.slots, self.indices, self.smooth = [], [], [], [], []

    def part(self, vertices, faces, material_key, smooth=False):
        mat = self.materials[material_key]
        if mat not in self.slots:
            self.slots.append(mat)
        start = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(start+i for i in face) for face in faces)
        self.indices.extend([self.slots.index(mat)] * len(faces))
        self.smooth.extend([smooth] * len(faces))

    def box(self, xyz, size, key, bevel=.003, rotation=(0,0,0), segments=2):
        data = bmesh.new()
        bmesh.ops.create_cube(data, size=1)
        dims = Vector(size)
        for vertex in data.verts:
            vertex.co = Vector([v*s for v,s in zip(vertex.co,dims)])
        if bevel:
            bmesh.ops.bevel(data, geom=list(data.edges), offset=min(bevel,min(size)*.38),
                            segments=segments, affect='EDGES')
        data.verts.index_update()
        transform = Euler(rotation).to_matrix()
        self.part([transform @ vertex.co + Vector(xyz) for vertex in data.verts],
                  [tuple(vertex.index for vertex in face.verts) for face in data.faces], key)
        data.free()

    def lathe(self, profile, key, xyz=(0,0,0), n=32, ellipse=1.0, rotation=(0,0,0),
              wave=0, twist=0):
        """A radially swept wall. Profile is a closed cross section or pole-to-pole."""
        rot, shift = Euler(rotation).to_matrix(), Vector(xyz)
        vertices, rings, faces = [], [], []
        for j,(rad,z) in enumerate(profile):
            if rad <= 1e-8:
                rings.append([len(vertices)] * n)
                vertices.append(rot @ Vector((0,0,z)) + shift)
                continue
            rings.append(list(range(len(vertices), len(vertices)+n)))
            for i in range(n):
                a = 2*pi*i/n + j*twist
                radius = rad * (1+wave*(.58*sin(7*a+z*19)+.42*sin(11*a-z*31)))
                vertices.append(rot @ Vector((radius*cos(a), radius*sin(a)*ellipse, z)) + shift)
        for a,b in zip(rings,rings[1:]):
            for i in range(n):
                k = (i+1)%n
                face = tuple(dict.fromkeys((a[i],a[k],b[k],b[i])))
                if len(face)>2:
                    faces.append(face)
        self.part(vertices, faces, key, True)

    def cylinder(self, xyz, radius, height, key, n=24, rotation=(0,0,0)):
        chamfer = min(.0018, height*.21, radius*.16)
        self.lathe([(0,-height/2),(radius-chamfer,-height/2),(radius,-height/2+chamfer),
                    (radius,height/2-chamfer),(radius-chamfer,height/2),(0,height/2)],
                   key, xyz, n, rotation=rotation)

    def pipe(self, points, radius, key, n=8, closed=False):
        points = list(map(Vector,points))
        vertices = []
        for j,point in enumerate(points):
            a = points[(j-1)%len(points)] if closed or j else point
            b = points[(j+1)%len(points)] if closed or j<len(points)-1 else point
            tangent = (b-a).normalized()
            ref = Vector((0,0,1)) if abs(tangent.z)<.92 else Vector((0,1,0))
            u = tangent.cross(ref).normalized()
            v = tangent.cross(u)
            vertices.extend(point+radius*(u*cos(i*2*pi/n)+v*sin(i*2*pi/n)) for i in range(n))
        faces = [(j*n+i,j*n+(i+1)%n,(j+1)%len(points)*n+(i+1)%n,(j+1)%len(points)*n+i)
                 for j in range(len(points) if closed else len(points)-1) for i in range(n)]
        if not closed:
            faces.extend([tuple(reversed(range(n))),tuple(range(len(vertices)-n,len(vertices)))])
        self.part(vertices, faces, key, True)

    def ellipse(self, xyz, a, b, radius, key, vertical=False, n=32):
        cx,cy,cz=xyz
        self.pipe([(cx+a*cos(t),cy if vertical else cy+b*sin(t),cz+b*sin(t) if vertical else cz)
                   for t in (i*2*pi/n for i in range(n))],radius,key,closed=True)

    def blob(self, xyz, size, key, seed, detail=2, flat=False):
        rng=Random(seed)
        data=bmesh.new()
        bmesh.ops.create_icosphere(data, subdivisions=detail, radius=1)
        data.verts.index_update()
        coords=[Vector(xyz)+Vector([co*half*rng.uniform(.83,1.12) for co,half in zip(v.co,size)])
                for v in data.verts]
        self.part(coords,[tuple(v.index for v in face.verts) for face in data.faces],key,not flat)
        data.free()

    def label(self, xyz, width, height, paper='paper', ink='text'):
        self.box(xyz,(width,.001,height),paper,.0004)
        for j,fraction in enumerate((.72,.43,.63)):
            self.box((xyz[0]-.05*width,xyz[1]-.00065,xyz[2]+height*(.23-j*.20)),
                     (width*fraction,.0006,height*.062),ink,0)

    def mesh(self, name):
        low=min(v[2] for v in self.vertices)
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata([(v[0],v[1],v[2]-low) for v in self.vertices],[],self.faces)
        for mat in self.slots:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", self.indices)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.validate()
        mesh.update()
        data=bmesh.new()
        data.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(data,faces=list(data.faces))
        data.to_mesh(mesh)
        data.free()
        return mesh


def vessel(p, rad, height, key, *, flare=1.13, base=.79, wall=.005, ellipse=1, n=40, xyz=(0,0,0)):
    rim=rad*flare
    p.lathe([(0,0),(rad*base,0),(rad*base+.002,.003),(rad*.96,height*.26),
             (rim,height-.003),(rim-.001,height),(rim-wall,height),
             (rim-wall,height-.004),(rad*.96-wall,height*.26),(rad*base-wall,max(.004,wall)),(0,max(.004,wall))],
            key,xyz,n,ellipse)


def carton(p,w,d,h,style):
    p.box((0,0,h/2),(w,d,h),'card',.004)
    tape=.044 if w>.2 else .018
    p.box((0,0,h+.001),(tape,d,.002),'tape',.0008)
    p.box((0,-d/2-.0009,h*.88),(tape,.002,h*.26),'tape',.0008)
    p.label((w*.22,-d/2-.001,h*.61),w*.34,h*.30)
    if style=='mail':
        for x in (-.44*w,.44*w):
            p.box((x,0,h+.0005),(.001,d*.98,.001),'edge',0)
    elif style=='archive':
        p.box((0,0,h*.95),(w*1.045,d*1.045,h*.16),'edge',.004)
        p.box((0,-d*.525,h*.91),(w*.21,.003,h*.036),'card',.001)


def slatted(p,w,d,h,key,kind):
    t=min(.021,h*.12)
    if kind=='pallet':
        for y in (-d*.39,0,d*.39):
            p.box((0,y,h*.10),(w,t*4,h*.20),key,.003)
            for x in (-w*.41,0,w*.41):
                p.box((x,y,h*.50),(t*3,t*4,h*.58),'darkwood',.003)
        for x in (-w*.41,0,w*.41):
            p.box((x,0,h*.77),(t*3,d,h*.18),key,.003)
        for i in range(6):
            x=w*(i/5-.5)*.88
            p.box((x,0,h*.91),(w*.12,d,h*.18),key,.004)
            for y in (-d*.43,0,d*.43):
                p.cylinder((x,y,h+.0004),.003,.001,'iron',8)
        return
    p.box((0,0,t*.48),(w,d,t),key,.003)
    for x in (-w/2+t/2,w/2-t/2):
        for y in (-d/2+t/2,d/2-t/2):
            p.box((x,y,h/2),(t*1.35,t*1.35,h),'darkwood',.002)
    for i in range(4):
        z=t+(h-t)*(i+.5)/4
        for y in (-d/2,d/2):
            p.box((0,y,z),(w,t,(h-t)*.204),key,.0025)
            for x in (-w*.43,w*.43):
                p.cylinder((x,y+(.52*t if y>0 else -.52*t),z),.0023,.001,'iron',10,(pi/2,0,0))
        for x in (-w/2,w/2):
            p.box((x,0,z),(t,d-t,(h-t)*.204),key,.0025)
    if kind=='closed':
        for x in (-w*.37,w*.37):
            p.box((x,0,.014),(w*.14,d*.98,.028),"darkwood",.003)
        for j in range(5):
            y=d*(j/4-.5)*.84
            p.box((0,y,h+.006),(w+2*t,d*.207,.014),"darkwood" if j%3==0 else key,.003)
            for x in (-w*.415,w*.415):
                p.cylinder((x,y,h+.013),.0027,.0015,"iron",n=8)
        for y in (-d*.42,d*.42):
            p.box((0,y,h+.018),(w*.97,t*1.5,.013),key,.003)
        for side in (-1,1):
            start=Vector((-w*.445,side*(d*.5+t*.81),h*.21))
            end=Vector((w*.445,start.y,h*.78))
            if side>0:
                start.z,end.z=end.z,start.z
            beam=end-start
            p.box((start+end)*.5,(beam.length,.019,h*.11),key,.004,
                  beam.to_track_quat('X','Z').to_euler())
            for anchor in (start.lerp(end,.10),start.lerp(end,.90)):
                anchor.y+=side*.010
                p.cylinder(anchor,.0037,.002,"iron",n=10,rotation=(pi/2,0,0))
        for x in (-w*.43,w*.43):
            p.box((x,-d*.513,h*.50),(t*1.65,.018,h*.86),key,.003)
            for z in (h*.16,h*.39,h*.66,h*.86):
                p.cylinder((x,-d*.525,z),.004,.0013,"iron",n=8,rotation=(pi/2,0,0))
        p.label((-w*.12,-d*.521,h*.68),w*.24,h*.12)


def tote(p,w,d,h,key,style):
    t=min(.008,d*.045)
    p.box((0,0,t),(w*.9,d*.9,t*2),key,.004)
    if style=='vent':
        for z in (h*.18,h*.41,h*.65,h*.90):
            for y in (-d*.48,d*.48):
                p.box((0,y,z),(w,t,h*.105),key,.002)
            for x in (-w*.48,w*.48):
                p.box((x,0,z),(t,d,h*.105),key,.002)
        for i in range(9):
            for y in (-d*.48,d*.48):
                p.box((w*(i/8-.5)*.94,y,h/2),(t,t,h),key,.002)
        for i in range(6):
            for x in (-w*.48,w*.48):
                p.box((x,d*(i/5-.5)*.94,h/2),(t,t,h),key,.002)
    else:
        for sign in (-1,1):
            p.box((0,sign*d*.477,h/2),(w,t,h),key,.004,(-sign*.065,0,0))
            p.box((sign*w*.477,0,h/2),(t,d,h),key,.004,(0,sign*.065,0))
        for i in range(5):
            for y in (-d*.49,d*.49):
                p.box((w*(i/4-.5)*.78,y,h*.46),(t,t*2,h*.73),key,.003)
    for y in (-d*.49,d*.49):
        p.box((0,y,h*.98),(w*1.045,t*2,t*2.3),key,.003)
    for x in (-w*.49,w*.49):
        p.box((x,0,h*.98),(t*2,d*1.045,t*2.3),key,.003)
    if style=='lid':
        p.box((0,0,h+.007),(w*1.045,d*1.045,.014),'black',.006)
        p.box((0,0,h+.015),(w*.92,d*.90,.008),'iron',.004)
        for x in (-w*.25,w*.25):
            p.box((x,-d*.519,h-.013),(.042,.021,.041),'zinc',.004)
            p.box((x,-d*.551,h-.016),(.029,.014,.017),'black',.003)
            p.cylinder((x,-d*.562,h-.016),.005,.022,'zinc',n=10,rotation=(0,pi/2,0))
            p.cylinder((x,d*.52,h-.002),.006,.052,'black',n=10,rotation=(0,pi/2,0))
        p.label((w*.19,-d*.500,h*.61),w*.196,h*.115)
    elif style=='vent':
        for x in (-w*.465,w*.465):
            for y in (-d*.446,d*.446):
                p.box((x,y,h*.48),(t*2.3,t*2.3,h*.90),key,.003)
                p.box((x,y,t*.55),(t*4.2,t*3.8,t*1.1),"iron",.0025)
        for y in (-d*.480,d*.480):
            for x in (-w*.27,w*.27):
                p.box((x,y,h*.82),(w*.17,t*1.9,h*.12),key,.003)
            p.box((0,y,h*.90),(w*.32,t*2.1,h*.07),key,.003)
            p.box((0,y,h*.74),(w*.31,t*1.8,h*.045),key,.003)
        p.label((-w*.28,-d*.514,h*.824),w*.13,h*.066)


def basket(p,a,b,h,kind):
    k='woven' if kind!='wire' else 'zinc'
    rod=.0042 if kind!='wire' else .0028
    p.lathe([(0,0),(a*.78,0),(a*.79,rod),(0,rod)],k,n=36,ellipse=b/a)
    for j in range(8 if kind!='wire' else 5):
        t=(j+1)/(8 if kind!='wire' else 5)
        p.ellipse((0,0,h*t),a*(.78+.22*t),b*(.78+.22*t),rod,k)
    for i in range(24 if kind!='wire' else 18):
        a0=i*2*pi/(24 if kind!='wire' else 18)
        p.pipe([(a*cos(a0)*(.78+.22*t),b*sin(a0)*(.78+.22*t),h*t)
                for t in (0,.25,.5,.75,1)],rod,k,6)
    for sign in (-1,1):
        p.pipe([(sign*a*.89,b*t,h+(.039 if kind=='wire' else .064)*(1-t*t/.25))
                for t in (-.5,-.375,-.25,0,.25,.375,.5)],rod*1.25,k)
    if kind=='liner':
        vessel(p,a*.81,h*.91,'canvas',flare=1.19,ellipse=b/a)


def crockery(p,r,h,key,kind):
    if kind in {'plate','saucer'}:
        p.lathe([(0,0),(r*.49,0),(r*.52,.003),(r*.66,.004),(r*.91,h*.50),(r,h*.72),
                 (r,h*.92),(r*.97,h),(r*.74,h*.52),(r*.59,h*.30),(0,h*.30)],key,n=48)
        p.ellipse((0,0,h*.925),r*.965,r*.965,.0008,'blue' if key=='porcelain' else 'honey',n=48)
        return
    vessel(p,r,h,key,flare=1.02 if kind in {'mug','pot'} else 1.22,base=.73 if kind=='bowl' else .92,
           wall=.005 if kind!='pot' else .0035)
    if kind=='mug':
        p.ellipse((r*1.00,0,h*.54),r*.54,h*.34,.006,key,vertical=True,n=24)
    if kind=='pot':
        for s in (-1,1):
            p.ellipse((s*r*1.10,0,h*.77),r*.35,.032,.006,'black',n=24)
        p.lathe([(0,h+.004),(r*.96,h+.001),(r*1.04,h+.004),(r*.98,h+.013),(r*.55,h+.028),(0,h+.029)],'steel')
        p.cylinder((0,0,h+.043),.019,.028,'black')
    if kind=='ramekin':
        for j in range(30):
            a=2*pi*j/30
            p.pipe([(cos(a)*r*.78,sin(a)*r*.78,.006),(cos(a)*r*1.155,sin(a)*r*1.155,h*.92)],
                   .0017,key,6)


def bottle(p,r,h,key,kind):
    cap={'oil':'black','soda':'zinc','spice':'orange','mustard':'cream','thermos':'steel',
         'jar':'red','cleaner':'cream','dropper':'black'}[kind]
    neck=r*({'jar':.96,'spice':.91,'thermos':.84}.get(kind,.41))
    p.lathe([(0,0),(r*.89,0),(r,.006),(r,h*.67),(r*.95,h*.73),(neck,h*.86),
             (neck,h*.92),(neck*.79,h*.92),(neck*.77,h*.83),(r*.90,h*.70),(r*.90,.007),(0,.007)],
            key,n=32,ellipse=.8 if kind=='mustard' else 1)
    p.cylinder((0,0,h*.95),neck*1.04,h*.105,cap,24)
    for j in range(18):
        a=j*2*pi/18
        p.pipe([(cos(a)*neck*1.042,sin(a)*neck*1.042,h*t) for t in (.92,.98)],.00045,cap,5)
    if kind in {'oil','soda','spice','mustard','jar','cleaner','dropper'}:
        label_radius=r*1.002
        p.lathe([(label_radius,h*.27),(label_radius,h*.55)],'paper',n=32,ellipse=.8 if kind=='mustard' else 1)
        p.label((0,-label_radius*(.80 if kind=='mustard' else 1)-.0006,h*.41),r*.9,h*.17)
    if kind=='cleaner':
        p.box((0,-r*.27,h*1.02),(r*.8,r*1.5,h*.081),'cream',.004)
        p.box((0,-r*.77,h*.98),(r*.23,r*.56,h*.07),'orange',.003,(-.41,0,0))


def rounded_loop(width,depth,radius,z):
    centers=[(width*.5-radius,depth*.5-radius),(-width*.5+radius,depth*.5-radius),
             (-width*.5+radius,-depth*.5+radius),(width*.5-radius,-depth*.5+radius)]
    return [(cx+radius*cos((corner+step/4)*pi*.5),cy+radius*sin((corner+step/4)*pi*.5),z)
            for corner,(cx,cy) in enumerate(centers) for step in range(5)]


def loft(p,rings,key,smooth=True):
    n=len(rings[0])
    vertices=[point for ring in rings for point in ring]
    faces=[tuple(reversed(range(n)))]
    for row in range(len(rings)-1):
        for i in range(n):
            j=(i+1)%n
            faces.append((row*n+i,row*n+j,(row+1)*n+j,(row+1)*n+i))
    faces.append(tuple(range(len(vertices)-n,len(vertices))))
    p.part(vertices,faces,key,smooth)


def lunch_box(p):
    # One tapered, hollow, rectangular shell with a rolled edge and a seated lid.
    loft(p,[rounded_loop(w,d,r,z) for w,d,r,z in
            ((.209,.144,.019,0),(.218,.153,.023,.004),(.239,.173,.024,.064),
             (.246,.180,.026,.070),(.246,.180,.026,.074),(.231,.167,.022,.073),
             (.213,.148,.020,.010),(.205,.141,.016,.006))],'milk',False)
    loft(p,[rounded_loop(w,d,r,z) for w,d,r,z in
            ((.244,.178,.024,.071),(.249,.183,.026,.076),
             (.249,.183,.026,.083),(.243,.177,.023,.089))],'teal',False)
    p.box((0,0,.089),(.189,.128,.004),'milk',.0014)
    for x in (-.125,.125):
        p.box((x,0,.071),(.016,.050,.020),'olive',.006)
        p.box((x,0,.064),(.019,.042,.005),'teal',.0016)


def footwear(p,boot):
    shell="leather" if boot else "indigo"
    tape="black" if boot else "cream"
    length=.292 if boot else .265
    width=.108 if boot else .097
    midpoint=length*.025
    n=36
    def sole(z,scale):
        points=[]
        for i in range(n):
            a=2*pi*i/n
            fore=-sin(a)
            factor=.82+.14*max(0,fore)
            x=cos(a)*width*.5*scale*factor
            y=sin(a)*length*.5*scale-midpoint
            points.append((x,y,z))
        return points
    loft(p,[sole(0,.94),sole(.005,1.02),sole(.014,1),sole(.018,.97)],'black')
    top=.031 if boot else .027
    loft(p,[sole(.015,.978),sole(.019,.991),sole(top-.002,.953),sole(top,.928)],tape)
    # Envelope stations run from the toe to the heel. Crown height rises under the laces.
    sections=[(-.131,.009,.033),(-.117,.029,.046),(-.090,.044,.058),(-.058,.042,.067),
              (-.018,.037,.079),(.021,.034,.093),(.056,.036,.091),(.087,.034,.083),
              (.112,.027,.065),(.122,.009,.042)]
    rings=[]
    for y,half,crown in sections:
        across=half*(1.11 if boot else 1)
        rise=crown-top
        rings.append([(across*cos(a),y*(1.1 if boot else 1),top+rise*(.52+.48*sin(a)))
                      for a in (2*pi*i/20 for i in range(20))])
    loft(p,rings,shell)
    neck_z=.146 if boot else .096
    collar=[]
    for rx,ry,z in ((.035,.049,.055),(.039,.050,neck_z-.018),(.038,.047,neck_z),
                    (.031,.040,neck_z-.002),(.030,.038,neck_z-.018),(.028,.036,.057)):
        points=[]
        for i in range(36):
            angle=2*pi*i/36
            rear=sin(angle)
            slope=.019 if boot else .013
            points.append((rx*cos(angle),.058+ry*rear,z+slope*rear))
        collar.append(points)
    rings=len(collar)
    p.part([pt for ring in collar for pt in ring],
           [(k*36+i,k*36+(i+1)%36,(k+1)*36+(i+1)%36,(k+1)*36+i)
            for k in range(rings-1) for i in range(36)],shell,True)
    p.pipe(collar[2],.00175,tape,8,closed=True)
    p.pipe(collar[3],.0017,"binding" if boot else "cream",8,closed=True)
    if boot:
        p.pipe([(-.029,.015,.099),(-.029,.000,.087),(-.025,-.022,.077),(-.020,-.046,.067)],
               .0023,"binding",8)
        p.pipe([(.029,.015,.099),(.029,.000,.087),(.025,-.022,.077),(.020,-.046,.067)],
               .0023,"binding",8)
        p.box((0,.010,.116),(.048,.018,.010),"leather",.004,rotation=(-.38,0,0))
        for i in range(9):
            y=.040+i*.0083
            x=.037-.20*max(0,y-.091)
            z=.055+.10*(y-.040)
            p.pipe([(x,y,z),(x,y+.0032,z+.0003)],.0007,"canvas",5)
            p.pipe([(-x,y,z),(-x,y+.0032,z+.0003)],.0007,"canvas",5)
    p.pipe([(-.032,.102,top+.018),(-.025,.117,top+.026),(0,.128,top+.027),
            (.025,.117,top+.026),(.032,.102,top+.018)],.0017,tape,8)
    p.pipe([(-.008,.101,neck_z-.028),(-.008,.107,neck_z+.005),(.006,.106,neck_z+.008),
            (.009,.102,neck_z-.027)],.0026,"darkwood" if boot else "canvas",8)
    for side in (-1,1):
        p.pipe([(side*.034,-.085,top+.012),(side*.039,-.050,top+.017),
                (side*.032,-.012,top+.026),(side*.028,.030,top+.040),
                (side*.030,.070,top+.033),(side*.021,.108,top+.024)],.00155,
               "canvas" if boot else "cream",6)
        for j in range(5):
            y=-.047+j*.015
            z=.066+j*.006
            p.cylinder((side*.024,y,z),.0038,.002,'zinc' if boot else 'black',n=10)
    for i in range(5):
        y=-.047+i*.015
        z=.070+i*.006
        p.pipe([(-.024,y,z),(0,y+.007,z+.003),(.024,y+.004,z)],.0016,'canvas',6)
    if boot:
        for y,width in ((-.102,.051),(-.078,.061),(-.054,.055),(.023,.052),(.049,.056),(.074,.059)):
            for side in (-1,1):
                p.box((side*width*.37,y,.004),(width*.39,.015,.007),"black",.0015,rotation=(0,0,side*.25))
        for side in (-1,1):
            p.pipe([(side*.028,-.085,.052),(side*.038,-.051,.067),(side*.038,-.018,.078),
                    (side*.031,.032,.097)],.001,"darkwood",5)


def cookware(p,kind):
    if kind=='ladle':
        vessel(p,.041,.029,'steel',flare=1.14,wall=.002)
        p.pipe([(0,y,z) for y,z in ((.028,.018),(.064,.035),(.137,.053),(.253,.050))],.004,'steel')
        p.box((0,.216,.051),(.021,.097,.013),'black',.005)
    elif kind=='board':
        p.box((0,0,.011),(.32,.21,.022),'pine',.012,segments=3)
        p.box((0,0,.022),(.304,.192,.002),'darkwood',.004)
        p.box((0,0,.023),(.284,.172,.002),'pine',.006)
        for i in range(14):
            rng=Random(i)
            p.box((rng.uniform(-.09,.09),rng.uniform(-.065,.065),.0241),
                  (rng.uniform(.018,.09),.0007,.00025),'darkwood',0,(0,0,rng.uniform(-.9,.8)))
    elif kind=='whisk':
        p.cylinder((0,-.085,.021),.013,.12,'black',rotation=(pi/2,0,0))
        p.cylinder((0,-.025,.021),.014,.022,'steel',rotation=(pi/2,0,0))
        for j in range(5):
            a=j*pi/5
            arch=[]
            for i in range(25):
                t=i*pi/24
                span=sin(t)*.035
                y=sin(t)*.132-.020
                arch.append((cos(a)*span,y,.023+sin(a)*span))
            p.pipe(arch,.00105,"steel",6)
    else:
        lunch_box(p)


def refuse(p,kind):
    if kind in {'bound','loose'}:
        r,h=(.219,.48) if kind=='bound' else (.24,.33)
        p.lathe([(0,0),(r*.59,0),(r*.89,h*.09),(r,h*.36),(r*.88,h*.65),
                 (r*.71,h*.79),(r*.21,h*.92),(r*.12,h*.97),(r*.27,h*1.02),(0,h*1.035)],
                'refuse',n=36,ellipse=.87,wave=.135,twist=.012)
        p.ellipse((0,0,h*.965),r*.125,r*.117,.005,'black',n=20)
        for side in (-1,1):
            p.pipe([(0,0,h*.982),(side*r*.15,side*.019,h*1.028),
                    (side*r*.19,side*.026,h*1.049),(side*r*.075,side*.030,h*1.044)],
                   .010,"refuse",7)
    elif kind in {'street','galvanized','plant'}:
        r,h=(.278,.72) if kind=='street' else ((.235,.59) if kind=='galvanized' else (.23,.43))
        key={'street':'olive','galvanized':'zinc','plant':'red'}[kind]
        vessel(p,r,h,key,flare=1.019,base=.86,wall=.009,n=36)
        for j in range(24):
            a=2*pi*j/24
            p.pipe([(cos(a)*r*.89,sin(a)*r*.89,h*.08),(cos(a)*r*1.007,sin(a)*r*1.007,h*.89)],
                   .0055,key,7)
        p.ellipse((0,0,h*.95),r*1.04,r*1.04,.012,key)
        if kind!='plant':
            p.lathe([(0,h),(r*1.055,h),(r*1.065,h+.012),(r*1.01,h+.022),
                     (r*.62,h+.047),(0,h+.05)],key)
            p.ellipse((0,0,h+.058),r*.20,.041,.009,'black',vertical=True,n=20)
            for s in (-1,1):
                p.ellipse((s*r,0,h*.70),.034,.042,.007,key,vertical=True,n=20)
    elif kind=='cone':
        p.box((0,0,.018),(.41,.41,.035),'black',.016)
        profile=[(0,.025),(.153,.025),(.162,.041),(.146,.083),(.040,.53),(.032,.542),(.024,.542),
                 (.022,.533),(.132,.082),(.14,.037),(0,.03)]
        p.lathe(profile,'orange',n=36)
        for z,length in ((.20,.061),(.343,.059)):
            r=lambda x:.146-(x-.083)*.106/.447+.001
            p.lathe([(r(z),z),(r(z+length),z+length)],'porcelain',n=36)
    elif kind=='barrier':
        for x in (-.43,.43):
            p.box((x,0,.024),(.13,.42,.048),'black',.015)
            p.box((x,0,.37),(.039,.031,.70),'zinc',.004)
        p.box((0,0,.462),(1.0,.047,.24),'orange',.016)
        for i in range(6):
            p.box((.156*(i-2.5),-.025,.462),(.062,.006,.230),'porcelain',.002,(0,-.32,0))
    elif kind=='wheelie':
        tote(p,.56,.61,.89,'olive','rib')
        p.box((0,0,.927),(.59,.64,.051),'olive',.015)
        p.pipe([(-.24,.29,.88),(-.24,.37,.93),(.24,.37,.93),(.24,.29,.88)],.017,'black')
        for x in (-.245,.245):
            p.cylinder((x,.215,.093),.093,.042,'black',rotation=(0,pi/2,0))
            p.cylinder((x+(.024 if x>0 else -.024),.215,.093),.041,.010,'zinc',rotation=(0,pi/2,0))


def cycle(p):
    rear,front=-.555,.555
    hub_z=.345
    tire_radius=.326
    for x in (rear,front):
        p.ellipse((x,0,hub_z),tire_radius,tire_radius,.019,"black",vertical=True,n=72)
        p.ellipse((x,0,hub_z),.309,.309,.010,"zinc",vertical=True,n=64)
        p.ellipse((x,0,hub_z),.298,.298,.004,"iron",vertical=True,n=60)
        p.cylinder((x,0,hub_z),.025,.125,"steel",rotation=(pi/2,0,0))
        for i in range(32):
            a=2*pi*i/32
            side=-1 if i%2 else 1
            b=a+side*.16
            p.pipe([(x+.017*cos(b),side*.041,hub_z+.017*sin(b)),
                    (x+.298*cos(a),0,hub_z+.298*sin(a))],.00115,"steel",5)
        for side in (-1,1):
            p.cylinder((x,side*.068,hub_z),.012,.012,"zinc",n=8,rotation=(pi/2,0,0))
        where=(-.74,.92) if x==rear else (-.57,.74)
        mudguard=[(x+.347*cos(a),side*.022,hub_z+.347*sin(a))
                  for a in (pi*(where[0]+(where[1]-where[0])*j/28) for j in range(29))
                  for side in (-1,1)]
        # A formed strip with rolled edges and two rod stays.
        mudguard=mudguard[8:46] if x==rear else mudguard[8:48]
        p.part(mudguard,[(i,i+1,i+3,i+2) for i in range(0,len(mudguard)-2,2)],"red",True)
        for j in (0,1):
            p.pipe(mudguard[j::2],.0022,"zinc",6)
            p.pipe([(x,(-1 if j==0 else 1)*.056,hub_z),mudguard[j]],.0028,"steel",6)

    seat=(-.272,0,.805)
    crank=(-.12,0,.335)
    head=(.335,0,.793)
    lower=(.359,0,.687)
    p.pipe([seat,crank],.018,"red",14)
    p.pipe([crank,(.024,0,.406),(.177,0,.516),lower],.023,"red",14)
    p.pipe([(-.195,0,.592),(-.023,0,.575),(.145,0,.629),(.352,0,.729)],.014,"red",12)
    p.pipe([lower,head],.024,"red",14)
    p.pipe([seat,(-.292,0,.908)],.013,"steel",12)
    p.pipe([head,(.305,0,.933),(.267,0,.967)],.014,"steel",12)
    p.pipe([(.221,-.236,.974),(.274,-.161,.952),(.267,0,.967),
            (.274,.161,.952),(.221,.236,.974)],.011,"steel",12)
    p.cylinder(crank,.024,.098,"iron",n=18,rotation=(pi/2,0,0))
    for side in (-1,1):
        p.pipe([(lower[0],side*.022,lower[2]),(.432,side*.043,.557),(.513,side*.051,.448),
                (front,side*.059,hub_z)],.014,"red",12)
        p.pipe([(rear,side*.054,hub_z),(-.381,side*.035,.596),(-.258,side*.018,.758)],.009,"red",10)
        p.pipe([(rear,side*.057,hub_z),(-.298,side*.047,.337),(-.12,side*.027,.335)],.012,"red",10)
        p.pipe([(.244,side*.195,.966),(.207,side*.252,.973)],.017,"black",12)
        p.pipe([(.253,side*.184,.970),(.270,side*.200,.987),(.230,side*.247,.992)],.005,"zinc",8)
        tip=(-.12-.095*side,side*.107,.335-.080*side)
        p.pipe([(crank[0],side*.044,crank[2]),tip],.008,"steel",10)
        p.box(tip,(.100,.088,.021),"black",.004)
        p.box((tip[0]-.047,tip[1],tip[2]),(.006,.062,.012),"orange",.002)
    for x,y,z,r in ((rear,-.047,hub_z,.030),(crank[0],-.057,crank[2],.076)):
        p.ellipse((x,y,z),r,r,.006,"steel",vertical=True,n=36)
        for j in range(24):
            a=2*pi*j/24
            p.cylinder((x+r*cos(a),y,z+r*sin(a)),.004,.006,"iron",n=6,rotation=(pi/2,0,0))
    p.pipe([(rear,-.049,hub_z+.032),(crank[0],-.058,crank[2]+.080),
            (crank[0]+.074,-.058,crank[2]),(crank[0],-.058,crank[2]-.080),
            (rear,-.049,hub_z-.032),(rear-.029,-.049,hub_z)],.004,"iron",8,closed=True)
    p.pipe([(.244,-.169,.967),(.345,-.125,.894),(.391,-.068,.776),(.464,-.035,.590)],.0027,"black",7)
    p.box((.464,0,.583),(.039,.105,.026),"iron",.005)
    p.box((-.322,0,.928),(.221,.147,.043),"black",.020,segments=4)
    p.box((-.246,0,.929),(.137,.082,.034),"black",.016,segments=4)
    p.pipe([(-.247,.012,.342),(-.307,.052,.255),(-.420,.186,.010)],.0064,"iron",10)
    p.box((-.420,.186,.008),(.032,.024,.016),"black",.003)


def industrial(p,kind):
    if kind=='drum':
        r,h=.288,.865
        # Pressed beads, rolled chimes and a separately recessed steel lid.
        profile=[(0,0),(.271,0),(.288,.008),(.291,.018),(.282,.027)]
        for z in (.270,.570):
            profile.extend(((.282,z-.020),(.292,z-.011),(.298,z-.006),
                            (.298,z+.004),(.292,z+.010),(.282,z+.019)))
        profile.extend(((.282,h-.026),(.290,h-.018),(.290,h-.005),(.284,h)))
        p.lathe(profile,"blue",n=56)
        p.lathe([(.284,h),(.274,h-.007),(.267,h-.016),(0,h-.016)],"blue",n=56)
        for x,rim in ((.122,.027),(-.119,.016)):
            p.cylinder((x,.016,h-.011),rim,.011,"zinc",n=22)
            p.cylinder((x,.016,h-.001),rim*.69,.011,"iron",n=10)
        p.pipe([(.282*cos(a),.282*sin(a),z) for a,z in ((-.28,.033),(-.28,.251),
                 (-.28,.289),(-.28,.551),(-.28,.589),(-.28,.836))],.0019,"blue",5)
        p.label((0,-.285,.411),.130,.092)
        return
    if kind=='cylinder':
        r,h=.115,.87
        p.lathe([(0,0),(.079,0),(.106,.012),(.115,.049),(.115,.655),
                 (.108,.724),(.084,.790),(.051,.822),(.040,.855),(0,.855)],"red",n=44)
        p.lathe([(.101,.035),(.106,.020),(.105,.005),(.081,.005),(.080,.017)],
                "iron",n=44)
        p.cylinder((0,0,.862),.023,.024,"gold",n=16)
        p.cylinder((0,0,.884),.013,.032,"gold",n=12)
        p.cylinder((.021,0,.879),.013,.028,"gold",n=12,rotation=(0,pi/2,0))
        p.cylinder((0,0,.908),.043,.015,"iron",n=12)
        for i in range(5):
            a=i*2*pi/5
            p.cylinder((.030*cos(a),.030*sin(a),.916),.009,.004,"zinc",n=8)
        p.label((0,-r-.001,.584),.081,.141)
        return
    if kind in {'keg','pail','tank','cartridge'}:
        r,h,key={'drum':(.289,.87,'blue'),'keg':(.21,.59,'steel'),'pail':(.146,.28,'zinc'),
                 'cylinder':(.123,.79,'red'),'tank':(.163,.49,'olive'),'cartridge':(.043,.215,'steel')}[kind]
        top=.42*r if kind in {'cylinder','tank','cartridge'} else .96*r
        p.lathe([(0,0),(r*.88,0),(r*.97,.018),(r,h*.18),(r,h*.69),(r*.97,h*.81),
                 (r*.86,h*.90),(top,h*.97),(top*.88,h),(0,h)],key,n=40)
        if kind in {'drum','keg','pail'}:
            for f in (.044,.31,.66,.92):
                rad=r*(.994 if .1<f<.9 else .94)
                p.ellipse((0,0,h*f),rad,rad,.011 if kind!='pail' else .006,
                          key if kind=='drum' else 'zinc',n=40)
            p.cylinder((r*.25,0,h+.002),r*.124,.015,'iron',12)
        else:
            p.cylinder((0,0,h+.026),r*.22,.064,'gold',12)
            p.cylinder((0,0,h+.059),r*.37,.018,'iron',12)
            if kind!='cartridge':
                p.ellipse((0,0,.029),r*.92,r*.92,.013,'iron')
                p.cylinder((-.025,0,h+.019),r*.17,.060,'gold',12,(0,pi/2,0))
        p.label((0,-r-.001,h*.48),r*.67,h*.15)
    elif kind in {'case','toolbox','firstaid'}:
        w,d,h={'case':(.51,.35,.155),'toolbox':(.49,.245,.22),'firstaid':(.31,.21,.105)}[kind]
        key={'case':'black','toolbox':'red','firstaid':'porcelain'}[kind]
        p.box((0,0,h*.42),(w,d,h*.84),key,.018,segments=3)
        p.box((0,0,h*.85),(w*1.015,d*1.015,h*.29),'iron' if kind=='case' else key,.016,segments=3)
        p.box((0,0,h*.70),(w*1.02,d*1.02,.009),'black',.0037)
        p.pipe([(-w*.188,0,h*.99),(-w*.16,0,h*1.24),(w*.16,0,h*1.24),(w*.188,0,h*.99)],
               .011,'black')
        for x in (-w*.28,w*.28):
            p.box((x,-d*.515,h*.74),(.054,.018,.054),'zinc',.004)
            p.box((x,-d*.535,h*.76),(.036,.016,.021),'iron',.004)
        if kind=='toolbox':
            # Folded steel shell, hinged lid, and fasteners on the stamped latches.
            for x in (-w*.34,w*.34):
                p.box((x,d*.50,h*.756),(.058,.016,.043),"iron",.003)
                p.cylinder((x,d*.514,h*.774),.005,.053,"zinc",n=12,rotation=(0,pi/2,0))
            for x in (-w*.28,w*.28):
                for z in (h*.65,h*.84):
                    p.cylinder((x,-d*.549,z),.0034,.003,"zinc",n=8,rotation=(pi/2,0,0))
            p.box((0,-d*.504,h*.402),(w*.80,.006,.012),"red",.003)
            for x in (-w*.188,w*.188):
                p.box((x,0,h*.999),(.030,.044,.009),"iron",.003)
        if kind=='case':
            for x in (-w*.36,-w*.20,w*.20,w*.36):
                p.box((x,0,h*1.006),(.024,d*.77,.016),'iron',.007)
            for x in (-w*.34,w*.34):
                p.box((x,d*.502,h*.732),(.058,.022,.049),'iron',.005)
                p.cylinder((x,d*.518,h*.745),.0067,.057,"zinc",n=12,rotation=(0,pi/2,0))
            for x in (-w*.426,w*.426):
                for y in (-d*.421,d*.421):
                    p.box((x,y,.008),(.063,.052,.016),"black",.006)
            p.label((w*.18,-d*.511,h*.44),.091,.040)
        if kind=='firstaid':
            p.box((0,-d*.519,h*.52),(.096,.004,.039),'red',.004)
            p.box((0,-d*.523,h*.52),(.063,.003,.006),'cream',.001)
    elif kind=='spool':
        p.cylinder((0,0,.088),.116,.15,'iron',36)
        for z in (.013,.156):
            p.cylinder((0,0,z),.167,.024,'pine',36)
            p.cylinder((0,0,z+.014),.033,.017,'zinc',14)
        wire=[(.123*cos(a),.123*sin(a),.027+.113*i/360) for i,a in enumerate(j*2*pi/60 for j in range(361))]
        p.pipe(wire,.009,'black',9)
        p.pipe([wire[-1],(.107,-.037,.134),(.063,-.060,.143),(.026,-.074,.159)],.009,'black',9)
        p.box((.014,-.075,.163),(.031,.021,.022),"iron",.005)
        for r in (.099,.144):
            for i in range(8):
                a=i*pi/4
                p.cylinder((r*cos(a),r*sin(a),.169),.0033,.002,"iron",n=8)
        p.cylinder((.112,0,.178),.012,.016,"zinc",n=16)
        p.cylinder((.112,0,.194),.017,.028,"black",n=18)
    elif kind=='wrench':
        p.box((0,-.006,.008),(.028,.200,.014),'steel',.005)
        p.box((0,-.007,.016),(.016,.105,.0017),'zinc',.002)
        p.lathe([(.0165,0),(.024,0),(.028,.0038),(.029,.014),(.024,.019),
                 (.0178,.019),(.0165,.014),(.0165,0)],"steel",(0,.112,0),n=36)
        jaw=[(-.028,-.161),(-.033,-.143),(-.031,-.126),(-.025,-.109),(-.013,-.098),
             (.013,-.098),(.025,-.109),(.031,-.126),(.033,-.143),(.028,-.161),
             (.014,-.158),(.016,-.140),(.011,-.132),(-.011,-.132),(-.016,-.140),(-.014,-.158)]
        loft(p,[[(x*.95,y,z) for x,y in jaw] for z in (.001,.014)],"steel",False)
        for x in (-.009,.009):
            p.box((x,.014,.017),(.002,.014,.001),"iron",.0005)
    elif kind=='oilcan':
        p.lathe([(0,0),(.079,0),(.087,.015),(.088,.095),(.071,.121),(.021,.14),(0,.14)],'red')
        p.pipe([(0,0,.138),(.041,0,.168),(.121,0,.205),(.192,0,.293)],.007,'gold')
        p.ellipse((-.064,0,.110),.047,.056,.006,'iron',vertical=True)


def residential(p,kind):
    if kind.startswith('book') or kind=='ledger':
        w,d,h,cover={'book':(.167,.238,.028,'indigo'),'bookred':(.126,.195,.037,'red'),
                     'bookopen':(.305,.214,.024,'olive'),'ledger':(.20,.291,.05,'darkwood')}[kind]
        p.box((0,0,h/2),(w,d,h*.80),'paper',.003)
        for z in (.0015,h):
            p.box((0,0,z),(w+.005,d+.004,.004),cover,.002)
        p.box((-w*.503,0,h/2),(.009,d+.004,h+.002),cover,.004)
        for z in (h*.26,h*.42,h*.56,h*.69):
            p.box((w*.501,0,z),(.0007,d*.92,.0006),'card',0)
        if kind=='bookopen':
            for x in (-w*.25,w*.25):
                p.box((x,0,h+.003),(w*.485,d*.95,.012),'paper',.005,(0,.07 if x<0 else -.07,0))
                for i in range(9):
                    p.box((x,.018*(i-4),h+.011),(w*.36,.0018,.0008),'text',0)
        else:
            for z in (.352,.45):
                p.box((0,-d*.1,h+.0025),(w*z,d*.022,.001),'gold',.0002)
    elif kind in {'shoe','boot'}:
        footwear(p,kind=='boot')
    elif kind=='umbrella':
        p.lathe([(0,0),(.011,0),(.026,.184),(.043,.392),(.031,.54),(0,.553)],
                'indigo',n=32,wave=.19)
        p.cylinder((0,0,.60),.007,.13,'steel')
        p.pipe([(0,0,.616),(.006,0,.673),(.026,0,.695),(.059,0,.687),(.077,0,.64)],.012,'black')
        p.ellipse((0,0,.353),.043,.043,.006,'black',n=22)
    elif kind=='tray':
        p.box((0,0,.011),(.37,.27,.022),'pine',.012)
        for y in (-.132,.132):
            p.box((0,y,.032),(.37,.017,.041),'darkwood',.006)
        for x in (-.18,.18):
            p.box((x,0,.032),(.016,.27,.041),'darkwood',.006)
            p.ellipse((x,0,.050),.054,.018,.006,'gold',vertical=True)
    elif kind=='clock':
        rot=(pi/2,0,0)
        p.cylinder((0,0,.117),.111,.039,'darkwood',40,rot)
        p.cylinder((0,-.021,.117),.098,.008,'cream',40,rot)
        for j in range(12):
            a=j*pi/6
            p.box((.081*sin(a),-.026,.117+.081*cos(a)),(.003,.0015,.010),'text',.0004,(0,a,0))
        p.pipe([(0,-.028,.117),(.036,-.028,.149)],.0021,'text',5)
        p.pipe([(0,-.029,.117),(-.021,-.029,.174)],.0017,'red',5)
        p.box((0,.007,.009),(.15,.070,.018),'darkwood',.006)
    elif kind=='brush':
        p.box((0,0,.051),(.265,.049,.021),'pine',.009)
        for i in range(9):
            for j in range(4):
                p.pipe([(-.064+i*.012,-.017+j*.010,.047),(-.067+i*.012,-.018+j*.011,.004)],
                       .0028,'woven',5)


def debris(p,kind):
    if kind in {'paper','cup','packet','sack'}:
        if kind=='cup':
            p.lathe([(0,0),(.038,0),(.043,.008),(.043,.091),(.048,.104),(.044,.107),(.039,.097),
                     (.040,.010),(0,.006)],'paper',n=22,wave=.21,twist=.064,rotation=(.95,.31,0))
            p.ellipse((.005,-.061,.063),.027,.018,.0014,'red',vertical=False)
        elif kind=="packet":
            # Torn wrapper with a folded seam and a surviving unbranded printed panel.
            grid=[(-.092,-.033,.004),(-.063,-.047,.013),(-.011,-.048,.007),(.047,-.039,.013),(.089,-.034,.005),
                  (-.087,.001,.015),(-.052,-.006,.022),(.004,.002,.015),(.050,.006,.028),(.084,.010,.009),
                  (-.090,.040,.006),(-.063,.036,.017),(-.012,.039,.011),(.051,.042,.018),(.086,.040,.005)]
            faces=[(row*5+i,row*5+i+1,row*5+i+6,row*5+i+5) for row in range(2) for i in range(4)]
            p.part(grid,faces,'paper')
            p.part([(x,y+.0018,z+.0006) for x,y,z in (grid[i] for i in (1,2,7,6))],
                   [(0,1,2,3)],'teal')
            p.pipe([grid[i] for i in (4,9,14)],.0013,'edge',6)
            a,b,c,d=(Vector(grid[i]) for i in (2,3,7,8))
            for fraction in (.16,.23,.28,.39,.46,.62):
                lhs=a.lerp(b,fraction).lerp(c.lerp(d,fraction),.14)+Vector((0,0,.00072))
                rhs=a.lerp(b,fraction).lerp(c.lerp(d,fraction),.56)+Vector((0,0,.00072))
                p.pipe([lhs,rhs],.00032,'text',4)
        else:
            scale={'paper':(.077,.060,.035),'sack':(.165,.109,.054)}[kind]
            p.blob((0,0,0),scale,'paper' if kind=='paper' else 'card',15,3,True)
            for j in range(3):
                p.pipe([(-scale[0]*.85,j*scale[1]*.20-scale[1]*.4,scale[2]*.55),
                        (-.014,j*scale[1]*.28-scale[1]*.25,scale[2]*.92),
                        (scale[0]*.75,j*scale[1]*.18-scale[1]*.75,scale[2]*.50)],
                       .0012,'edge' if kind!='paper' else 'paper',5)
    elif kind in {'maple','leaves'}:
        for j in range(1 if kind=='maple' else 4):
            angle=.76*j
            a=Euler((0,0,angle)).to_matrix()
            shift=Vector((.054*cos(j*1.8),.044*sin(j*1.8),.002*j))
            outline=[(0,-.052),(-.021,-.035),(-.051,-.017),(-.027,-.012),(-.064,.014),
                     (-.026,.018),(-.032,.047),(-.010,.038),(0,.071),(.016,.041),
                     (.039,.051),(.032,.018),(.060,.008),(.033,-.014),(.040,-.037),(.017,-.040)]
            vs=[a @ Vector((x,y,.004+.007*cos(i*2.2)))+shift for i,(x,y) in enumerate(outline)]
            vs.append(a@Vector((0,-.002,.011))+shift)
            p.part(vs, [(16,i,(i+1)%16) for i in range(16)],'leaf' if j%2 else 'yellowleaf')
            p.pipe([a@Vector((0,y,z))+shift for y,z in ((-.067,.002),(-.018,.012),(.023,.011),(.066,.006))],
                   .00125,'woven',6)
    elif kind in {'can','crushed'}:
        r,h = .033,.122
        wave,rot=(0,(0,0,0)) if kind=='can' else (.24,(pi/2,.30,0))
        profile=[(0,0),(r*.78,0),(r*.89,.006),(r,h*.18),(r,h*.86),(r*.87,h-.004),(r*.84,h),(0,h)]
        if kind=="crushed":
            profile=[(0,0),(r*.78,0),(r*.89,.006),(r,.025),(r*.64,.043),(r*.91,.064),
                     (r*.58,.074),(r*.84,.090),(r*.87,h-.004),(r*.84,h),(0,h)]
        p.lathe(profile,'red',n=30,wave=wave,rotation=rot,twist=.009 if wave else 0)
        mat=Euler(rot).to_matrix()
        for z in (.002,h-.001):
            p.lathe([(0,z),(r*.89,z),(r*.9,z+.003),(r*.82,z+.005),(0,z+.005)],'zinc',n=30,rotation=rot)
        q=mat@Vector((0,.005,h+.006))
        p.pipe([mat@Vector((x,y,h+.006)) for x,y in ((-.009,.007),(0,.014),(.009,.006),
                (.007,-.006),(-.006,-.006),(-.009,.007))],.00145,"steel",6)
        if kind=='can':
            p.ellipse(q,.004,.006,.0013,'iron',n=14)
            p.label((0,-r-.001,h*.54),.035,.049)
    elif kind in {'granite','cobble'}:
        p.blob((0,0,0),(.073,.064,.037) if kind=='granite' else (.121,.085,.060),'stone',15,3,kind=='granite')
        if kind=='granite':
            p.blob((.065,.054,-.014),(.032,.025,.022),'mortar',5,2,True)
            p.blob((-.048,.049,-.012),(.027,.031,.026),'stone',31,2,True)
    elif kind in {'brick','chips'}:
        a=(-.110,-.054,0); b=(-.110,.056,0); c=(.076,.059,.006); d=(.085,-.054,.003)
        e=(-.109,-.055,.071); f=(-.109,.055,.071); g=(.051,.058,.067); h=(.017,-.051,.061)
        cut=(.059,.012,.033)
        points=[a,b,c,d,e,f,g,h,cut]
        p.part(points,[(0,3,2,1),(0,1,5,4),(0,4,7,3),(1,2,6,5),(4,5,6,7)],'brick')
        p.part(points,[(3,7,8),(7,6,8),(6,2,8),(2,3,8)],'mortar')
        if kind=='chips':
            for j in range(5):
                a=j*2*pi/5
                p.blob((.12*cos(a),.091*sin(a),.009),(.026,.025,.016),'brick',j,2,True)
    elif kind=='strapping':
        points=[(.127*cos(t),.092*sin(t),.012+.014*sin(t*1.4)) for t in (i*2*pi/34 for i in range(34))]
        for j,a in enumerate(points):
            b=points[(j+1)%len(points)]
            p.pipe([a,b],.0026,'teal',5)
        p.box((0,-.090,.015),(.030,.022,.006),'zinc',.002)

