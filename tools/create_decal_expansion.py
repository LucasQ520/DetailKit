# SPDX-License-Identifier: GPL-3.0-or-later
"""Author original CC0 decal artwork and preserve the original nine catalog entries."""

import json
from math import cos, exp, hypot, pi, sin
from random import Random

from create_decal_starter import Image, OUT

INK=(35,40,42,255)
WHITE=(238,233,218,255)
YELLOW=(231,175,57,255)
RED=(157,48,43,255)
GREEN=(35,95,74,255)
BLUE=(36,80,104,255)
TEAL=(38,111,103,255)


def text(image, value, y, size, color=INK, *, width=None):
    size=max(1,min(size,(width or image.w-32)//max(6,len(value)*6-1)))
    image.text(value,image.w//2,y,size,color,True)


def symbol(image,kind,x,y,r,color):
    if kind=="bolt":
        image.polygon([(x+3,y-r),(x-r*.55,y+2),(x-3,y+2),(x-8,y+r),
                       (x+r*.57,y-5),(x+5,y-5)],color)
    elif kind=="flame":
        image.polygon([(x,y-r),(x-r*.6,y-r*.18),(x-r*.32,y+r*.78),(x+r*.38,y+r*.76),
                       (x+r*.71,y),(x+r*.31,y-r*.42),(x+r*.20,y+r*.06)],color)
    elif kind=="drop":
        image.polygon([(x,y-r),(x-r*.52,y),(x-r*.46,y+r*.43),(x,y+r*.66),
                       (x+r*.53,y+r*.42),(x+r*.55,y)],color)
    elif kind=="hand":
        image.line([(x-r*.65,y+r*.50),(x-r*.20,y+r*.05),(x+r*.50,y+r*.05),
                    (x+r*.57,y-r*.20),(x+r*.06,y-r*.20)],r*.12,color)
        for step in range(3):
            dx=r*(-.42+step*.33)
            image.line([(x+dx,y-r*.48),(x+dx+r*.17,y-r*.8)],r*.06,color)
    elif kind=="fan":
        for i in range(5):
            a=2*pi*i/5
            image.ellipse(x+cos(a)*r*.48,y+sin(a)*r*.48,r*.24,r*.24,color)
        image.ellipse(x,y,r*.16,r*.16,color)
    elif kind=="eye":
        image.line([(x-r*.75,y),(x-r*.3,y-r*.4),(x+r*.3,y-r*.4),
                    (x+r*.75,y),(x+r*.3,y+r*.4),(x-r*.3,y+r*.4),(x-r*.75,y)],r*.05,color)
        image.ellipse(x,y,r*.23,r*.25,color)
    else:
        image.rect(x-r*.11,y-r*.59,x+r*.11,y+r*.20,color)
        image.ellipse(x,y+r*.51,r*.115,r*.115,color)


def artwork_poster(title,subtitle,accent,kind):
    im=Image(432,568)
    im.polygon([(11,12),(417,8),(423,223),(418,540),(402,555),(20,559),(9,534)],WHITE)
    im.rect(27,27,405,106,accent)
    text(im,title,50,7,WHITE)
    for x in range(42,390,13):
        im.rect(x,123,x+5,127,accent)
    if kind=="bridge":
        im.ellipse(214,197,87,57,YELLOW)
        for x in (112,275):
            im.rect(x,174,x+32,347,INK)
        im.line([(53,281),(127,181),(292,181),(377,281)],5,INK)
        im.line([(55,300),(377,300)],9,accent)
        for x in range(74,365,24):
            im.line([(x,272-abs(x-215)*.16),(x,294)],2,INK)
    elif kind=="market":
        for i in range(3):
            x=101+i*110
            im.ellipse(x,256,36,48,(RED,YELLOW,GREEN)[i])
            im.line([(x,215),(x+17,193),(x+33,199)],4,GREEN)
            im.rect(x-32,310,x+32,325,INK)
    elif kind=="show":
        for i in range(5):
            x=86+i*69
            im.line([(x,164),(x+24,243),(x-28,317)],5,accent)
            im.ellipse(x-20,307,16,14,YELLOW)
    elif kind=="notice":
        im.rect(116,156,315,340,BLUE)
        for y in range(177,310,32):
            im.line([(135,y),(292,y)],3,WHITE)
        symbol(im,"eye",218,265,63,YELLOW)
    elif kind=="transit":
        im.rect(84,181,350,320,BLUE)
        for x in (110,183,256):
            im.rect(x,206,x+50,258,WHITE)
        for x in (130,301):
            im.ellipse(x,315,24,24,INK)
        im.line([(71,352),(363,352)],4,accent)
    else:
        im.ellipse(216,227,98,93,accent)
        for angle in range(0,360,40):
            a=angle*pi/180
            im.ellipse(216+cos(a)*52,227+sin(a)*52,13,13,YELLOW)
        im.ellipse(216,227,25,25,INK)
    im.rect(28,380,404,390,accent)
    text(im,subtitle,418,5,INK)
    text(im,"COMMUNITY NOTICE",483,4,accent)
    im.age(.023)
    return im


def sticker(title,subtitle,accent,kind):
    im=Image(320,224)
    if kind in {"fan","eye"}:
        im.ellipse(160,112,148,102,WHITE)
        im.ellipse(160,112,139,93,accent)
    else:
        im.polygon([(12,48),(46,11),(277,11),(308,47),(309,178),(278,211),(38,211),(12,177)],WHITE)
        im.polygon([(22,52),(51,21),(272,21),(298,51),(299,174),(274,201),(43,201),(22,173)],accent)
    symbol(im,kind,160,68,35,WHITE)
    text(im,title,110,5,WHITE)
    text(im,subtitle,152,3,WHITE)
    im.age(.012)
    return im


def warning(title,subtitle,kind,header):
    im=Image(512,244)
    im.rect(10,12,502,232,WHITE)
    im.rect(19,21,493,223,INK)
    im.rect(25,27,487,217,WHITE)
    im.rect(29,31,483,90,header)
    text(im,"WARNING" if header==RED else "CAUTION",50,5,WHITE if header==RED else INK)
    im.polygon([(90,102),(40,196),(140,196)],INK)
    im.polygon([(90,111),(49,190),(131,190)],YELLOW)
    symbol(im,kind,90,157,25,INK)
    im.text(title,156,107,max(2,min(5,306//max(1,len(title)*6))),INK)
    im.text(subtitle,158,152,max(2,min(4,306//max(1,len(subtitle)*6))),INK)
    im.rect(150,195,471,202,header)
    im.age(.014)
    return im


def equipment(title,subtitle,kind,accent):
    im=Image(480,208)
    im.polygon([(8,21),(27,8),(457,8),(471,23),(471,187),(455,200),(26,200),(8,185)],
               (111,118,118,255))
    im.rect(19,19,462,189,(194,198,194,255))
    im.rect(25,26,456,183,INK)
    im.rect(28,30,452,94,accent)
    text(im,title,48,5,WHITE)
    text(im,subtitle,111,5,WHITE)
    symbol(im,kind,53,148,17,WHITE)
    text(im,"SERVICE RECORD",153,2,WHITE)
    for x in (29,450):
        im.ellipse(x,179,5,5,(118,127,128,255))
    im.age(.008)
    return im


def graffiti(title,ink,seed,style):
    im=Image(480,208)
    rng=Random(seed)
    if style==0:
        text(im,title,58,11,ink)
        im.line([(24,148),(138,169),(441,153)],4,ink)
    elif style==1:
        text(im,title,52,9,ink)
        im.line([(44,42),(13,111),(37,154),(104,172),(425,169),(463,126),(448,49),(381,34)],3,ink)
    elif style==2:
        text(im,title,71,8,ink)
        im.line([(49,157),(222,143),(414,163)],7,ink)
        for x in range(61,400,67):
            im.line([(x,142),(x-3,167+rng.randrange(32))],2,ink)
    else:
        text(im,title,63,8,ink)
        for x in range(42,440,46):
            im.line([(x,59),(x+17,44),(x+28,52)],2,ink)
        im.line([(46,148),(414,156),(392,139)],5,ink)
    for _ in range(900):
        x,y=rng.randrange(15,467),rng.randrange(34,176)
        if not im.rows[y][x*4+3] and rng.random()<.3:
            im.pixel(x,y,(*ink[:3],rng.randrange(12,105)))
    im.age(.13)
    return im


def weather(mode,seed):
    im=Image(384,288)
    rng=Random(seed)
    layouts={
        "rust":([(0,-.55,.29,.30),(-.26,-.14,.14,.38),(.17,-.03,.10,.55)],(95,51,30),.87),
        "seep":([(-.16,-.17,.24,.31),(.15,.32,.13,.39)],(65,61,51),.74),
        "runoff":([(-.27,-.36,.105,.48),(0,-.45,.102,.42),(.23,-.52,.082,.42)],(67,74,70),1.04),
        "lime":([(-.22,.12,.29,.28),(.13,-.06,.41,.25),(.38,.23,.24,.16)],(212,213,196),.81),
        "soot":([(0,-.42,.26,.20),(.13,-.05,.17,.43)],(43,42,39),.98),
        "scuff":([(-.23,-.11,.36,.08),(.08,.12,.49,.06),(.31,.32,.29,.045)],(73,77,71),.89),
        "moss":([(-.34,.1,.20,.35),(.04,.14,.33,.19),(.38,.2,.23,.27)],(69,84,47),.81),
    }
    spots,color,intensity=layouts[mode]
    for y in range(im.h):
        v=(y-im.h*.5)/(im.h*.49)
        for x in range(im.w):
            u=(x-im.w*.5)/(im.w*.49)
            rough=.064*sin(u*34+v*17)+.055*cos(v*71-u*31)
            grunge=max(exp(-((u-a+rough)/w)**2-((v-b)/h)**2) for a,b,w,h in spots)
            edge=max(0,1-(abs(u)**5+abs(v)**5))
            grain=rng.uniform(.68,1.23)
            alpha=int(min(226,max(0,(grunge-.07)*edge*grain*intensity*235)))
            if alpha>5:
                shade=rng.randint(-13,13)
                rgb=tuple(max(0,min(255,c+shade)) for c in color)
                im.pixel(x,y,(*rgb,alpha))
    return im


def damage(mode,seed):
    im=Image(432,296)
    rng=Random(seed)
    deep=(48,44,41,206)
    bright=(182,169,151,112)
    if mode=="impact":
        centers=[(94,158),(209,108),(285,156),(358,96)]
        for x,y in centers:
            im.ellipse(x,y,rng.randrange(9,17),rng.randrange(5,13),bright)
            im.ellipse(x-2,y-2,rng.randrange(5,10),rng.randrange(4,8),deep)
            for _ in range(4):
                im.line([(x,y),(x+rng.randrange(-26,25),y+rng.randrange(-21,22))],1,deep)
    elif mode=="spall":
        shape=[(48,126),(87,94),(154,72),(213,83),(249,116),(308,126),(359,175),
               (307,200),(281,235),(206,224),(164,246),(117,217),(71,214)]
        im.polygon(shape,bright)
        im.polygon([(x*.96+8,y*.88+20) for x,y in shape],(107,98,86,180))
        for _ in range(510):
            x,y=rng.randrange(55,350),rng.randrange(78,236)
            if im.rows[y][x*4+3]:
                im.ellipse(x,y,1.1,1.0,deep if rng.random()<.5 else bright)
    else:
        for i in range({"seam":1,"crazing":5,"edge":2,"asphalt":3}[mode]):
            start=(47,77+i*32)
            path=[start]
            for x in range(67,392,26):
                _,last=path[-1]
                y=max(30,min(268,last+rng.randint(-20,21)))
                path.append((x,y))
            im.line([(x,y+2) for x,y in path],2,bright)
            im.line(path,1.25 if mode=="crazing" else 2.1,deep)
            for x,y in path[2::3]:
                sign=rng.choice((-1,1))
                im.line([(x,y),(x+19,y+sign*15),(x+29,y+sign*rng.randrange(22,39))],1,deep)
    im.age(.15)
    return im


def marking(kind):
    im=Image(480,320)
    if kind=="cross":
        for y in range(45,280,53):
            im.polygon([(47,y+4),(430,y),(430,y+21),(45,y+27)],WHITE)
    elif kind=="number":
        im.line([(54,262),(427,262)],7,WHITE)
        text(im,"B 12",68,23,WHITE)
    elif kind=="walk":
        im.line([(50,64),(430,64)],5,YELLOW)
        im.line([(50,263),(430,263)],5,YELLOW)
        text(im,"KEEP CLEAR",123,9,YELLOW)
    elif kind=="tee":
        im.polygon([(46,146),(290,146),(290,87),(430,161),(290,238),(290,179),(46,179)],WHITE)
        im.rect(120,176,155,272,WHITE)
    elif kind=="bay":
        im.line([(69,276),(69,75),(420,75),(420,276)],6,YELLOW)
        text(im,"LOADING",128,8,YELLOW)
    else:
        for x in range(65,406,68):
            im.polygon([(x,190),(x+24,134),(x+54,134),(x+31,190)],YELLOW)
        im.line([(65,216),(417,216)],3,YELLOW)
    im.age(.15)
    return im


def shoe(kind,seed):
    im=Image(208,418)
    rng=Random(seed)
    ink=(94,78,64,195) if kind!="wet" else (73,74,69,145)
    for y in range(30,379,11):
        center=96+13*sin((y-40)/340*2.1)
        width=43 if y<206 else 33 if y>266 else 26
        if kind=="hiking":
            for dx in (-29,-8,13,32):
                if abs(dx)<width and rng.random()>.06:
                    im.polygon([(center+dx-7,y),(center+dx+7,y-3),(center+dx+7,y+7),
                                (center+dx-5,y+10)],ink)
        elif kind=="wet":
            for dx in (-23,0,23):
                im.line([(center+dx-7,y+5),(center+dx,y),(center+dx+7,y+4)],1.9,ink)
        else:
            im.line([(center-width,y),(center,y+4),(center+width,y-1)],2,ink)
    im.age(.22)
    return im


def main():
    catalog_path=OUT/"index.json"
    catalog=[entry for entry in json.loads(catalog_path.read_text(encoding="utf-8")) if not entry.get("refinement")]

    def add(name,category,tags,image):
        filename="detail_"+name.lower().replace(" ","_").replace("-","_")+".png"
        image.save(filename)
        catalog.append({"file":filename,"name":name,"category":category,"tags":tags,
                        "refinement":True,"license":"CC0-1.0"})

    posters=[
        ("Riverside Market","SATURDAY MARKET",RED,"market"),("Evening Tram","PLATFORM GUIDE",BLUE,"transit"),
        ("Canal Bridge Survey","PUBLIC EXHIBITION",TEAL,"bridge"),("Back Room Sessions","LIVE MUSIC",RED,"show"),
        ("District Works Notice","TEMPORARY ACCESS",BLUE,"notice"),("Night Projection","OUTDOOR CINEMA",GREEN,"film"),
    ]
    for name,subtitle,color,motif in posters:
        add(name,"Posters","paper print "+motif,artwork_poster(name,subtitle,color,motif))
    stickers=[
        ("Camera Monitored","PROPERTY OFFICE",BLUE,"eye"),("Cold Chain Verified","KEEP CHILLED",TEAL,"drop"),
        ("Tested Electrical","APPROVED",GREEN,"bolt"),("Workshop Inventory","RETURN TO BAY",RED,"hand"),
        ("Fan Service Club","VENTILATION",BLUE,"fan"),
    ]
    for name,subtitle,color,glyph in stickers:
        add(name,"Stickers","adhesive label "+glyph,sticker(name,subtitle,color,glyph))
    warnings=[
        ("High Voltage","AUTHORIZED ONLY","bolt",RED),("Moving Fan","ISOLATE SUPPLY","fan",YELLOW),
        ("Hot Surface","ALLOW TO COOL","hand",YELLOW),("Flammable Storage","NO IGNITION SOURCES","flame",RED),
        ("Eye Protection","WEAR PROTECTION","eye",YELLOW),("Wet Floor","SLIP HAZARD","drop",YELLOW),
        ("Emergency Shutoff","KEEP ACCESS CLEAR","bang",RED),
    ]
    for name,subtitle,glyph,color in warnings:
        add(name,"Warning Signs","safety caution "+glyph,warning(name,subtitle,glyph,color))
    labels=[
        ("Condenser A3","230 V / 50 HZ","fan",BLUE),("Water Isolation","MAIN VALVE","drop",TEAL),
        ("Distribution DB2","400 V / 3 PH","bolt",BLUE),("Exhaust EF07","GREASE DUCT","fan",GREEN),
        ("Gas Main G1","SHUTOFF BELOW","flame",RED),("Lift Control L2","SERVICE ACCESS","hand",BLUE),
        ("Pump Return P2","CLOSED LOOP","drop",GREEN),
    ]
    for name,subtitle,glyph,color in labels:
        add(name,"Equipment Labels","utility service plate "+glyph,equipment(name,subtitle,glyph,color))
    for i,(name,color) in enumerate((("Side Yard Tag",RED),("No Reply Pasteup",TEAL),
                                     ("Night Run Tag",(224,219,194,235)),("Vault Mark",BLUE))):
        add(name,"Graffiti","urban spray lettering",graffiti(name.split(" Tag")[0],color,728+i,i))
    weather_types=[
        ("Rust Drips","rust"),("Damp Seep","seep"),("Wall Runoff","runoff"),("Lime Bloom","lime"),
        ("Vent Soot","soot"),("Rubber Scuffs","scuff"),("Moss at Base","moss"),
    ]
    for i,(name,kind) in enumerate(weather_types):
        add(name,"Dirt and Stains","surface weathering "+kind,weather(kind,714+i))
    damage_types=[
        ("Impact Pitting","impact"),("Concrete Spall","spall"),("Opened Joint","seam"),
        ("Plaster Crazing","crazing"),("Chipped Edge Fracture","edge"),("Asphalt Branch Crack","asphalt"),
    ]
    for i,(name,kind) in enumerate(damage_types):
        add(name,"Cracks and Damage","surface break "+kind,damage(kind,621+i))
    for name,kind in (("Pedestrian Crossing","cross"),("Parking Bay B12","number"),("Keep Clear Walkway","walk"),
                      ("Two Direction Arrow","tee"),("Loading Bay Outline","bay"),("Hazard Edge Stripes","stripe")):
        add(name,"Road and Floor Markings","traffic ground paint "+kind,marking(kind))
    for i,(name,kind) in enumerate((("Hiking Lug Print","hiking"),("Wet Sole Print","wet"),("Workshop Sole Print","shop"))):
        add(name,"Footprints","floor tread shoe "+kind,shoe(kind,i))
    assert len(catalog)==60
    assert len({entry["file"] for entry in catalog})==len(catalog)
    catalog_path.write_text(json.dumps(catalog,indent=2)+"\n",encoding="utf-8")
    print(f"Wrote {len(catalog)} original starter decal entries.")


if __name__=="__main__":
    main()

