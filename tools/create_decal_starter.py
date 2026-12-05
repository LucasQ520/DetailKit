# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate original CC0 textures for DetailKit using only the Python standard library."""
from math import cos, exp, hypot, pi, sin, sqrt
from pathlib import Path
from random import Random
import json
import struct
import zlib

OUT=Path(__file__).resolve().parents[1]/"extension"/"decals"/"starter"
RNG=Random(6048)
FONT={
 'A':(14,17,17,31,17,17,17),'B':(30,17,17,30,17,17,30),'C':(14,17,16,16,16,17,14),
 'D':(30,17,17,17,17,17,30),'E':(31,16,16,30,16,16,31),'F':(31,16,16,30,16,16,16),
 'G':(14,17,16,23,17,17,14),'H':(17,17,17,31,17,17,17),'I':(31,4,4,4,4,4,31),
 'J':(7,2,2,2,18,18,12),'K':(17,18,20,24,20,18,17),'L':(16,16,16,16,16,16,31),
 'M':(17,27,21,21,17,17,17),'N':(17,25,21,19,17,17,17),'O':(14,17,17,17,17,17,14),
 'P':(30,17,17,30,16,16,16),'Q':(14,17,17,17,21,18,13),'R':(30,17,17,30,20,18,17),
 'S':(15,16,16,14,1,1,30),'T':(31,4,4,4,4,4,4),'U':(17,17,17,17,17,17,14),
 'V':(17,17,17,17,17,10,4),'W':(17,17,17,21,21,27,17),'X':(17,17,10,4,10,17,17),
 'Y':(17,17,10,4,4,4,4),'Z':(31,1,2,4,8,16,31),
 '0':(14,17,19,21,25,17,14),'1':(4,12,4,4,4,4,14),'2':(14,17,1,2,4,8,31),
 '3':(30,1,1,14,1,1,30),'4':(2,6,10,18,31,2,2),'5':(31,16,16,30,1,1,30),
 '6':(14,16,16,30,17,17,14),'7':(31,1,2,4,8,8,8),'8':(14,17,17,14,17,17,14),
 '9':(14,17,17,15,1,1,14),'-':(0,0,0,31,0,0,0),'/':(1,1,2,4,8,16,16),
 '.':(0,0,0,0,0,0,4),':':(0,4,4,0,4,4,0),
}


def chunk(kind, data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))


class Image:
    def __init__(self,w,h):
        self.w,self.h=w,h
        self.rows=[bytearray(4*w) for _ in range(h)]

    def pixel(self,x,y,rgba):
        if 0<=x<self.w and 0<=y<self.h:
            self.rows[y][x*4:x*4+4]=bytes(rgba)

    def rect(self,x,y,right,bottom,rgba):
        x,right=max(0,int(x)),min(self.w,int(right))
        if right<=x:
            return
        color=bytes(rgba)*(right-x)
        for row in range(max(0,int(y)),min(self.h,int(bottom))):
            self.rows[row][x*4:right*4]=color

    def polygon(self,vertices,rgba):
        for y in range(max(0,int(min(p[1] for p in vertices))),min(self.h,1+int(max(p[1] for p in vertices)))):
            edges=[]
            for (x0,y0),(x1,y1) in zip(vertices,vertices[1:]+vertices[:1]):
                if min(y0,y1)<=y+.5<max(y0,y1):
                    edges.append(x0+(x1-x0)*(y+.5-y0)/(y1-y0))
            edges.sort()
            for a,b in zip(edges[::2],edges[1::2]):
                self.rect(a,y,b+1,y+1,rgba)

    def ellipse(self,cx,cy,rx,ry,color):
        for y in range(max(0,int(cy-ry)),min(self.h,int(cy+ry)+1)):
            width=rx*sqrt(max(0,1-((y-cy)/ry)**2))
            self.rect(cx-width,y,cx+width+1,y+1,color)

    def line(self,points,thickness,color):
        for (x,y),(xx,yy) in zip(points,points[1:]):
            count=max(1,int(hypot(xx-x,yy-y)*1.5))
            for step in range(count+1):
                a=step/count
                self.ellipse(x*(1-a)+xx*a,y*(1-a)+yy*a,thickness,thickness,color)

    def text(self,text,x,y,scale,color,center=False):
        if center:
            x-=(len(text)*6-1)*scale//2
        for char in text.upper():
            for row,bits in enumerate(FONT.get(char,())):
                for col in range(5):
                    if bits & (16>>col):
                        self.rect(x+col*scale,y+row*scale,x+(col+1)*scale,y+(row+1)*scale,color)
            x+=6*scale

    def age(self, strength=.038):
        for y,row in enumerate(self.rows):
            for x in range(self.w):
                i=x*4
                if not row[i+3]:
                    continue
                weather=RNG.gauss(0,4)
                if RNG.random()<strength:
                    row[i+3]=int(row[i+3]*RNG.uniform(.38,.88))
                    weather+=RNG.uniform(15,46)
                for c in range(3):
                    row[i+c]=max(0,min(255,int(row[i+c]+weather)))

    def save(self,filename):
        info=struct.pack(">2I5B",self.w,self.h,8,6,0,0,0)
        data=zlib.compress(b"".join(b"\x00"+row for row in self.rows),9)
        (OUT/filename).write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",info)+chunk(b"IDAT",data)+chunk(b"IEND",b""))


PAPER=(230,218,171,255)
INK=(27,43,47,255)
RED=(173,60,43,255)
TEAL=(25,105,101,255)
YELLOW=(225,169,48,255)
WHITE=(230,233,213,255)


def poster():
    image=Image(288,384)
    paper=[(9,12),(274,9),(280,96),(276,340),(267,365),(216,373),(16,377),(9,361),(11,155),(6,106)]
    image.polygon(paper,PAPER)
    image.rect(21,23,266,105,TEAL)
    image.text("NORTHLINE",144,39,4,WHITE,True)
    image.text("FILM CLUB",144,73,3,WHITE,True)
    image.ellipse(146,190,81,71,RED)
    image.polygon([(46,226),(111,130),(150,196),(193,157),(241,245),(46,245)],INK)
    image.line([(73,222),(111,169),(139,203)],2,PAPER)
    image.line([(169,214),(193,189),(214,225)],1.5,PAPER)
    image.rect(23,270,263,277,INK)
    image.text("LATE SHOW",144,294,4,INK,True)
    image.text("FRIDAY 19.30",144,337,3,RED,True)
    for x in range(26,259,13):
        image.rect(x,358,x+3,361,TEAL)
    image.age(.06)
    return image


def sticker():
    image=Image(256,192)
    image.ellipse(128,96,113,82,(209,231,213,255))
    image.ellipse(128,96,104,73,TEAL)
    image.ellipse(128,96,93,62,INK)
    image.text("N/07",127,49,7,WHITE,True)
    image.text("CYCLE SHOP",129,111,3,YELLOW,True)
    image.age()
    return image


def warning():
    image=Image(384,240)
    image.polygon([(10,15),(374,15),(383,28),(383,212),(371,227),(11,227),(2,212),(2,29)],INK)
    image.rect(12,27,372,215,YELLOW)
    image.rect(18,34,366,87,INK)
    image.text("CAUTION",192,44,5,YELLOW,True)
    image.polygon([(30,176),(78,101),(127,176)],INK)
    image.polygon([(48,166),(78,118),(110,166)],YELLOW)
    image.rect(75,135,81,152,INK)
    image.rect(75,157,81,163,INK)
    image.text("HOT OIL",142,108,4,INK)
    image.text("KEEP CLEAR",142,158,3,INK)
    image.rect(20,193,365,206,INK)
    for x in range(20,361,18):
        image.polygon([(x,206),(x+5,206),(x+16,193),(x+11,193)],YELLOW)
    image.age(.029)
    return image


def graffiti():
    image=Image(384,192)
    for i in range(840):
        x=RNG.randint(20,365)
        center=86+14*sin(x*.035)
        y=int(RNG.gauss(center,25))
        a=RNG.randint(9,66)
        image.ellipse(x,y,RNG.uniform(.5,3.7),RNG.uniform(.6,2.6),(223,161,57,a))
    image.line([(48,135),(329,148)],2.6,(227,161,49,220))
    image.text("SHIFT",193,53,9,(41,45,42,230),True)
    image.text("SHIFT",188,47,9,(225,164,56,235),True)
    for x,y in ((89,120),(129,116),(238,115),(282,121)):
        image.line([(x,y),(x-2,y+RNG.randint(10,37))],1.2,(223,161,57,135))
    image.age(.17)
    return image


def stain():
    image=Image(256,192)
    pools=[(RNG.uniform(-.44,.44),RNG.uniform(-.27,.27),RNG.uniform(.055,.21),RNG.uniform(.05,.15))
           for _ in range(13)]
    for y in range(image.h):
        for x in range(image.w):
            u,v=(x-128)/123,(y-96)/91
            base=u*u+v*v
            if base>.98:
                continue
            smoke=sum(exp(-((u-a)/r)**2-((v-b)/s)**2)*.24 for a,b,r,s in pools)
            ripple=(sin(37*u+13*v)+cos(23*v+11*u))*.045
            opacity=max(0,min(.86,smoke*(1-base)+max(0,.53-base)*(.46+RNG.random()*.30+ripple)))
            if opacity>.022:
                color=RNG.randint(25,45)
                image.pixel(x,y,(color+15,color+7,color,int(opacity*255)))
    return image


def crack():
    image=Image(384,240)
    pts=[(20,120),(49,125),(69,111),(88,117),(116,98),(142,99),(162,128),(187,116),
         (211,126),(237,108),(260,119),(276,99),(298,110),(329,88),(361,92)]
    branches=[pts,[(112,101),(99,70),(74,65),(63,35)],[(185,117),(164,153),(167,174),(155,205)],
              [(232,112),(229,83),(248,66),(251,39)],[(294,108),(309,146),(327,151),(352,181)]]
    for i,points in enumerate(branches):
        image.line([(x+2,y+2) for x,y in points],1.7 if not i else 1.1,(163,146,107,109))
        image.line(points,1.35 if not i else .75,(34,30,26,234 if not i else 185))
    image.age(.22)
    return image


def floor():
    image=Image(320,200)
    image.rect(22,92,177,135,YELLOW)
    image.polygon([(142,42),(300,113),(142,177),(160,134),(160,89)],YELLOW)
    image.age(.32)
    return image


def footprint():
    image=Image(176,320)
    sole=[(58,19),(119,21),(141,47),(145,105),(134,170),(113,209),(108,282),(90,304),(43,297),
          (31,278),(35,213),(52,164),(42,128),(32,85),(38,47)]
    image.polygon(sole,(48,39,29,125))
    for y in range(39,284,29):
        yy=y
        image.polygon([(46,yy),(89,yy+10),(126,yy-1),(124,yy+13),(91,yy+24),(44,yy+13)],(70,54,34,213))
    for y in range(54,290,19):
        image.ellipse(87,y,6,4,(224,191,149,26))
    for _ in range(150):
        image.ellipse(RNG.randint(32,145),RNG.randint(45,288),RNG.uniform(.5,3),RNG.uniform(.5,2),(34,27,16,RNG.randint(4,115)))
    image.age(.36)
    return image


def plate():
    image=Image(384,256)
    image.polygon([(15,17),(369,17),(378,26),(378,230),(369,239),(15,239),(6,230),(6,26)],(174,184,182,255))
    image.rect(17,30,366,225,INK)
    image.rect(29,43,355,102,(37,92,95,255))
    image.text("CONTROL",46,53,5,WHITE)
    image.text("PANEL 04",37,126,4,WHITE)
    image.text("208V / 3PH",38,170,3,(179,193,180,255))
    image.ellipse(325,144,12,12,(114,226,145,255))
    image.ellipse(325,182,12,12,(205,89,46,255))
    image.age(.023)
    return image


def plate_maps(base):
    mask,normal,rough,metal,emission=(Image(base.w,base.h) for _ in range(5))
    for y in range(base.h):
        for x in range(base.w):
            border=(x<23 or x>362 or y<35 or y>221)
            dot=hypot(x-325,y-144)<13 or hypot(x-325,y-182)<13
            edge=(x in range(16,22) or x in range(361,368) or y in range(29,36) or y in range(220,226))
            r=105+RNG.randint(-12,12) if border else 150+RNG.randint(-7,7)
            n=140 if edge else 128
            m=206 if border else 34
            cut=(hypot(x-16,y-28)<4 or hypot(x-367,y-227)<4)
            value=0 if cut else 255
            mask.pixel(x,y,(value,value,value,255))
            normal.pixel(x,y,(n,128 if not dot else 145,254,255))
            rough.pixel(x,y,(r,r,r,255))
            metal.pixel(x,y,(m,m,m,255))
            color=(104,246,146,255) if y<160 else (238,94,46,255)
            emission.pixel(x,y,color if dot else (0,0,0,255))
    maps={"mask":mask,"normal":normal,"roughness_map":rough,"metallic_map":metal,"emission_map":emission}
    for slot,image in maps.items():
        image.save("panel_"+slot+".png")
    return {slot:"panel_"+slot+".png" for slot in maps}


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    definitions=[
        ("northline_poster.png","Northline Film Club","Posters","paper urban film event",poster),
        ("cycle_sticker.png","Cycle Shop 07","Stickers","round vinyl shop bicycle",sticker),
        ("hot_oil_warning.png","Hot Oil Warning","Signs","caution industrial barrel",warning),
        ("shift_graffiti.png","SHIFT Stencil","Graffiti","spray paint stencil street",graffiti),
        ("oil_stain.png","Oil Runoff","Dirt and Stains","oil floor damp dirt",stain),
        ("concrete_crack.png","Concrete Crack","Cracks and Damage","concrete fracture floor damage",crack),
        ("service_arrow.png","Service Lane Arrow","Road and Floor Markings","pavement arrow traffic",floor),
        ("work_boot.png","Work Boot Print","Footprints","boot foot dirt floor",footprint),
        ("control_plate.png","Control Panel 04","Signs","PBR normal roughness metallic emission mask",plate),
    ]
    index=[]
    for filename,name,category,tags,function in definitions:
        image=function()
        image.save(filename)
        item={"file":filename,"name":name,"category":category,"tags":tags}
        if function is plate:
            item["maps"]=plate_maps(image)
        index.append(item)
    (OUT/"index.json").write_text(json.dumps(index,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
