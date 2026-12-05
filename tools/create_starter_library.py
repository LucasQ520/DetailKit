# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the packed original native assets and render their library previews in Blender."""
import json
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from starter_geometry import (Prop, basket, bottle, carton, cookware, crockery, cycle,
                              debris, industrial, palette, refuse, residential, slatted, tote)

# Each row is a distinct model. Colorways are additional slot overrides on the same mesh.
GROUPS = {
"Storage and Packaging": (
 ("shipping-carton","Shipping Carton","Sealed corrugated box with a shipping label.",carton,(.42,.34,.30,'ship'),'box cardboard parcel',{'max_height':1.25}),
 ("mailer","Flat Mailer","Low-profile taped corrugated mailer.",carton,(.29,.22,.067,'mail'),'box cardboard parcel',{}),
 ("archive-box","Archive Box","File-storage carton with a removable-looking lid and pull tab.",carton,(.41,.34,.258,'archive'),'box cardboard office',{}),
 ("produce-crate","Slatted Produce Crate","Open pine crate built from spaced slats and corner posts.",slatted,(.52,.34,.278,'pine','open'),'wooden crate shelf',{'stackable':False}),
 ("freight-crate","Braced Freight Crate","Lidded shipping crate with diagonal bracing.",slatted,(.63,.42,.43,'darkwood','closed'),'wooden crate warehouse',{'max_height':1.42}),
 ("warehouse-pallet","Warehouse Pallet","Six-board timber pallet with fork openings and nail heads.",slatted,(1.2,.8,.144,'pine','pallet'),'wood logistics loading',{'max_height':.7}),
 ("half-pallet","Half Pallet","Compact loading pallet for service rooms and small deliveries.",slatted,(.70,.515,.112,'darkwood','pallet'),'wood logistics loading',{}),
 ("snap-lid-tote","Snap-Lid Tote","Ribbed resin bin with latches and a fitted lid.",tote,(.59,.39,.32,'teal','lid'),'plastic storage bin',{'max_height':1.1},{'Olive':{'teal':'olive'},'Blue':{'teal':'blue'}}),
 ("market-crate","Ventilated Market Crate","Open plastic crate with molded sides and airflow gaps.",tote,(.42,.31,.216,'olive','vent'),'plastic storage bin produce',{'stackable':False},{'Blue':{'olive':'blue'}}),
 ("wire-shelf-basket","Wire Shelf Basket","Open wire basket with rolled rim and hand grips.",basket,(.188,.143,.143,'wire'),'metal storage basket',{'stackable':False}),
 ("small-lidded-bin","Parts Storage Bin","Small latched container for shelves and worktops.",tote,(.258,.179,.137,'blue','lid'),'plastic small parts',{}, {'Rust red':{'blue':'red'}}),
),
"Kitchen and Dining": (
 ("dinner-plate","Porcelain Dinner Plate","Footed ceramic plate with a thin blue rim.",crockery,(.136,.023,'porcelain','plate'),'ceramic crockery dishes',{'nest':.011,'max_height':.18}),
 ("side-saucer","Stoneware Saucer","Small dark saucer with a glazed rim.",crockery,(.079,.017,'dark','saucer'),'ceramic crockery dishes',{'nest':.008,'max_height':.13}),
 ("cereal-bowl","Stoneware Cereal Bowl","Open glazed bowl with a stepped exterior and foot.",crockery,(.065,.061,'cream','bowl'),'ceramic crockery dishes',{'nest':.031,'max_height':.29},{'Honey':{'cream':'honey'},'Charcoal':{'cream':'dark'}}),
 ("ramekin","Fluted Ramekin","Individual baking cup with a fluted exterior.",crockery,(.042,.042,'porcelain','ramekin'),'ceramic baking bowl',{'nest':.017,'max_height':.18}),
 ("coffee-mug","Coffee Mug","Glazed ceramic cup with a loop handle.",crockery,(.041,.083,'dark','mug'),'ceramic cup coffee crockery',{'stackable':False},{'Ivory':{'dark':'cream'},'Honey':{'dark':'honey'}}),
 ("oil-bottle","Olive Oil Bottle","Amber glass bottle with an original paper label and ribbed cap.",bottle,(.039,.238,'amber','oil'),'glass container condiment',{'stackable':False,'align':False}),
 ("mustard-bottle","Mustard Squeeze Bottle","Oval condiment bottle with an original label.",bottle,(.038,.167,'honey','mustard'),'plastic container condiment',{'stackable':False,'align':False}),
 ("spice-jar","Spice Jar","Glass spice container with a ribbed lid.",bottle,(.026,.097,'amber','spice'),'glass container condiment',{'stackable':False,'align':False}),
 ("food-box","Lunch Storage Box","Sealed plastic food-storage container with side catches.",cookware,('food',),'plastic lid food organization',{'max_height':.40}),
 ("stockpot","Stainless Stockpot","Lidded metal cooking pot with insulated side grips.",crockery,(.124,.148,'steel','pot'),'metal cookware pot',{'stackable':False}),
 ("soup-ladle","Soup Ladle","Steel ladle with an insulated handle.",cookware,('ladle',),'metal kitchen utensil tool',{'stackable':False}),
 ("balloon-whisk","Balloon Whisk","Wire whisk with separate ferrule and handle.",cookware,('whisk',),'metal kitchen utensil tool',{'stackable':False}),
 ("cutting-board","Marked Cutting Board","Wood board with a shallow perimeter channel and knife wear.",cookware,('board',),'wood chopping kitchen utensil',{}),
),
"Urban and Street": (
 ("tied-refuse","Tied Refuse Bag","Filled refuse sack with gathered film and tied neck.",refuse,('bound',),'garbage trash plastic waste',{'stackable':False,'scale_min':.89,'scale_max':1.12}),
 ("slumped-refuse","Slumped Refuse Bag","Low, irregular refuse sack for curb piles.",refuse,('loose',),'garbage trash plastic waste',{'stackable':False,'scale_min':.89,'scale_max':1.14,'cluster':True}),
 ("street-litter-bin","Street Litter Bin","Ribbed public litter bin with a domed lid and grips.",refuse,('street',),'trash can garbage public',{'stackable':False}),
 ("galvanized-trash-can","Galvanized Trash Can","Metal trash can with side handles and corrugated body.",refuse,('galvanized',),'trash can garbage metal',{'stackable':False}),
 ("wheelie-bin","Wheelie Bin","Wheeled curbside container with hinged-looking lid and handle.",refuse,('wheelie',),'trash can garbage recycling',{'stackable':False}),
 ("traffic-cone","Traffic Cone","Flexible safety cone with reflective bands and a weighted base.",refuse,('cone',),'road safety marker','',),
 ("roadwork-barrier","Roadwork Barrier","Low portable roadside barricade with reflective strips.",refuse,('barrier',),'road safety construction',{'stackable':False}),
 ("city-bicycle","City Bicycle","Step-over bicycle with spoked wheels, pedals and handlebars.",lambda p:cycle(p),(),'bicycle bike transport',{'stackable':False,'spacing':.18,'modes':['SURFACE','PATH','FILL']}),
 ("street-planter","Ribbed Street Planter","Open terracotta-colored planter for street edges.",refuse,('plant',),'plant pot container pavement',{'stackable':False}),
 ("glass-soda-bottle","Discarded Soda Bottle","Small green bottle with crown cap and plain vintage label.",bottle,(.028,.193,'jade','soda'),'glass litter recyclable',{'stackable':False,'modes':['SURFACE','PATH','BRUSH','FILL']}),
),
"Industrial": (
 ("steel-drum","Painted Steel Drum","Industrial drum with rolled hoops, lid bung and inventory label.",industrial,('drum',),'barrel painted steel warehouse',{'max_height':1.8},{'Oxide red':{'blue':'red'},'Olive':{'blue':'olive'}}),
 ("steel-keg","Stainless Keg","Short steel process container with raised rings and threaded bung.",industrial,('keg',),'barrel stainless metal container',{'max_height':1.2}),
 ("service-pail","Galvanized Service Pail","Lidded service pail with rolled bands.",industrial,('pail',),'bucket metal utility container',{}),
 ("gas-cylinder","Tall Gas Cylinder","Rounded shoulder, brass valve and reinforced foot ring.",industrial,('cylinder',),'pressure metal industrial gas',{'stackable':False,'align':False}),
 ("portable-gas-bottle","Portable Gas Bottle","Compact utility cylinder with valve and foot ring.",industrial,('tank',),'pressure metal industrial gas',{'stackable':False,'align':False}),
 ("workshop-cartridge","Workshop Gas Cartridge","Compact metal pressure cartridge with brass fitting.",industrial,('cartridge',),'pressure metal soldering',{'stackable':False,'align':False}),
 ("red-toolbox","Steel Toolbox","Painted carry box with capped handle and dual catches.",industrial,('toolbox',),'tool storage metal workshop',{'stackable':False},{'Blue':{'red':'blue'}}),
 ("equipment-case","Hard Equipment Case","Ribbed hard-shell case with latches and metal fittings.",industrial,('case',),'tool equipment protective case',{'stackable':False}),
 ("cable-reel","Workshop Cable Reel","Timber reel wrapped in thick black cable.",industrial,('spool',),'tool wire spool workshop',{}),
 ("combination-spanner","Combination Spanner","Forged combination spanner with ring and open jaws.",industrial,('wrench',),'tool wrench metal workshop',{'stackable':False}),
 ("oil-can","Bench Oil Can","Painted workshop oiler with curved brass spout.",industrial,('oilcan',),'tool lubrication workshop',{'stackable':False}),
 ("first-aid-case","First Aid Case","Compact hard case with an original red latch marking.",industrial,('firstaid',),'emergency tool storage case',{'stackable':False}),
),
"Residential": (
 ("cloth-hardback","Clothbound Hardback","Hardcover volume with cloth boards, page block and gilt lines.",residential,('book',),'book shelf paper',{'max_height':.31}, {'Oxblood':{'indigo':'red'}}),
 ("pocket-hardback","Pocket Hardback","Thick pocket volume with contrasting page edges.",residential,('bookred',),'book shelf paper',{'max_height':.31}),
 ("open-notebook","Open Notebook","Open notes with an off-white ruled spread.",residential,('bookopen',),'book desk paper',{'stackable':False}),
 ("large-ledger","Large Ledger","Thick oversized ledger with a dark cover.",residential,('ledger',),'book shelf paper',{'max_height':.35}),
 ("canvas-shoe","Canvas Shoe","Worn-looking fabric shoe with lace loops and raised outsole.",residential,('shoe',),'footwear shoe textiles',{'stackable':False}),
 ("work-boot","Work Boot","Ankle-height leather work boot with a thick sole.",residential,('boot',),'footwear shoe boot',{'stackable':False}),
 ("closed-umbrella","Closed Umbrella","Folded canopy with a keeper and curved handle.",residential,('umbrella',),'rain street folded',{'stackable':False,'align':False}),
 ("reed-basket","Reed Storage Basket","Woven-style basket with paired hand grips and modeled ribs.",basket,(.181,.132,.176,'woven'),'woven household storage',{'stackable':False}),
 ("lined-laundry-basket","Lined Laundry Basket","Tall wicker-style laundry basket with canvas liner.",basket,(.242,.197,.308,'liner'),'woven household storage',{'stackable':False}),
 ("household-jar","Household Jar","Small capped storage jar with an unbranded label.",bottle,(.041,.087,'amber','jar'),'glass household storage',{'stackable':False}),
 ("spray-cleaner","Trigger Spray Cleaner","Polymer cleaning bottle with an angled spray trigger.",bottle,(.049,.226,'teal','cleaner'),'plastic spray household',{'stackable':False,'align':False}),
 ("entryway-tray","Entryway Catchall","Timber tray with separate lips and metal handle loops.",residential,('tray',),'wood desk household',{'stackable':False}),
 ("table-clock","Table Clock","Round analog clock in a timber casing with individually modeled ticks.",residential,('clock',),'wood desk household',{'stackable':False}),
 ("cleaning-brush","Hand Cleaning Brush","Rounded timber handle with grouped bristle tufts.",residential,('brush',),'wood cleaning household',{'stackable':False}),
),
"Small Clutter": (
 ("crumpled-paper","Crumpled Paper","Irregular folded fragment of unprinted paper.",debris,('paper',),'trash paper floor discarded',{'stackable':False,'cluster':True}),
 ("paper-cup","Discarded Paper Cup","Dented thin cup on its side.",debris,('cup',),'trash paper floor discarded',{'stackable':False,'cluster':True}),
 ("folded-wrapper","Folded Food Wrapper","Soft-sided crushed paper wrapper.",debris,('packet',),'trash cardboard floor discarded',{'stackable':False,'cluster':True}),
 ("flattened-sack","Flattened Kraft Sack","Larger folded packaging offcut.",debris,('sack',),'trash cardboard floor discarded',{'stackable':False,'cluster':True}),
 ("maple-leaf","Dry Maple Leaf","Copper-ochre cut leaf with a midrib and curved surface.",debris,('maple',),'foliage pavement ground autumn',{'stackable':False,'cluster':True,'rotation_axes':[False,False,True]}),
 ("leaf-cluster","Fallen Leaf Cluster","Four small dry leaves on a common local ground plane.",debris,('leaves',),'foliage pavement ground autumn',{'stackable':False,'cluster':True}),
 ("soda-can","Aluminum Soda Can","Unbranded red can with top lip, pull ring and visible base.",debris,('can',),'trash metal recyclable',{'stackable':False}),
 ("crushed-can","Crushed Aluminum Can","Distorted sideways can with an enamel body and exposed end rims.",debris,('crushed',),'trash metal recyclable discarded',{'stackable':False,'cluster':True}),
 ("granite-gravel","Granite Gravel","Cluster of irregular granite chips.",debris,('granite',),'stone rock pavement ground',{'stackable':False,'cluster':True}),
 ("loose-cobble","Loose Cobbles","Rounded irregular stone for path edges.",debris,('cobble',),'stone rock pavement ground',{'stackable':False}),
 ("broken-brick","Broken Brick","Clay brick remnant with a rough exposed fracture.",debris,('brick',),'clay masonry demolition rubble',{'stackable':False}),
 ("brick-chips","Brick and Chips","Broken clay remnant with surrounding small rubble.",debris,('chips',),'clay masonry demolition rubble',{'stackable':False,'cluster':True}),
 ("discarded-strapping","Discarded Packing Strap","Twisted blue-green band with a small seal.",debris,('strapping',),'plastic packaging warehouse floor',{'stackable':False}),
),
}

MODEL_VARIANTS={"warehouse-pallet":("Half Footprint","Half Pallet"),
                "tied-refuse":("Slumped","Slumped Refuse Bag"),
                "cloth-hardback":("Pocket Edition","Pocket Hardback")}

SETS = {
 "Warehouse Shelves": ("shipping-carton","mailer","archive-box","snap-lid-tote","freight-crate","small-lidded-bin","wire-shelf-basket"),
 "Kitchen Countertops": ("oil-bottle","mustard-bottle","spice-jar","coffee-mug","stockpot","food-box","cutting-board"),
 "Residential Clutter": ("cloth-hardback","pocket-hardback","household-jar","table-clock","entryway-tray","reed-basket"),
 "Street Clutter": ("crumpled-paper","crushed-can","broken-brick","leaf-cluster","paper-cup","granite-gravel"),
 "Industrial Workshops": ("red-toolbox","equipment-case","steel-drum","oil-can","cable-reel","workshop-cartridge","combination-spanner"),
 "Storage Rooms": ("archive-box","small-lidded-bin","snap-lid-tote","lined-laundry-basket","market-crate","freight-crate"),
}


def make_camera(scene):
    scene.world = bpy.data.worlds.new("Asset studio world")
    scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.30,.39,.48,1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value=.52
    cam=bpy.data.objects.new("Orthographic product camera",bpy.data.cameras.new("Product"))
    scene.collection.objects.link(cam)
    cam.data.type='ORTHO'
    cam.location=(5,-8,5.2)
    cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.camera=cam
    return cam


def area(scene,name,point,light_color,power,size,target=(0,0,0)):
    light=bpy.data.lights.new(name,'AREA')
    light.color,light.energy,light.shape,light.size=light_color,power,'DISK',size
    obj=bpy.data.objects.new(name,light)
    scene.collection.objects.link(obj)
    obj.location=point
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


def png_pixels(path):
    image=bpy.data.images.load(str(path),check_existing=False)
    w,h=image.size
    pixels=np.empty(w*h*4,dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(h,w,4)


def save_crop(path,pixels):
    h,w=pixels.shape[:2]
    image=bpy.data.images.new(path.stem,w,h,alpha=True)
    image.pixels.foreach_set(np.ascontiguousarray(pixels).ravel())
    image.filepath_raw=str(path)
    image.file_format='PNG'
    image.save()
    bpy.data.images.remove(image)


def main():
    root=Path(__file__).resolve().parents[1]
    scratch=Path(sys.argv[sys.argv.index("--")+1])
    native=root/"extension"/"assets"/"starter"/"native"
    thumbs=native.parent/"thumbnails"
    native.mkdir(parents=True,exist_ok=True)
    thumbs.mkdir(exist_ok=True)
    scratch.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name="DetailKit Starter Props"
    scene.unit_settings.system='METRIC'
    mats=palette()
    entries=[]
    sections={}
    catalogs=["VERSION 1"]
    for index,(category,rows) in enumerate(GROUPS.items()):
        cat_id=uuid5(NAMESPACE_URL,"detailkit:starter:"+category)
        catalogs.append(f"{cat_id}:DetailKit/{category}:{category}")
        section=bpy.data.collections.new(category)
        scene.collection.children.link(section)
        sections[category]=section
        for slug,name,description,draw,args,tags,rules,*variants in rows:
            rules=dict(rules or {'stackable':False})
            rules.setdefault("surface","GROUND")
            p=Prop(mats)
            draw(p,*args)
            obj=bpy.data.objects.new(name, p.mesh(name))
            section.objects.link(obj)
            obj["detailkit_library_id"]="detailkit.prop."+slug
            obj.asset_mark()
            obj.asset_data.catalog_id=str(cat_id)
            obj.asset_data.description=description
            obj.asset_data.author="DetailKit contributors"
            obj.asset_data.license="CC0-1.0"
            for tag in tags.split():
                obj.asset_data.tags.new(tag)
            dimensions=[round(max(v.co[i] for v in obj.data.vertices)-min(v.co[i] for v in obj.data.vertices),5) for i in range(3)]
            slots=variants[0] if variants else {}
            variant_data=[{"name":label,"materials":{str(p.slots.index(mats[original])):mats[replacement].name
                                for original,replacement in overrides.items()}}
                          for label,overrides in slots.items()]
            if slug in MODEL_VARIANTS:
                label,datablock=MODEL_VARIANTS[slug]
                variant_data.append({"name":label,"datablock":datablock})
            entries.append(dict(id=obj["detailkit_library_id"],name=name,description=description,type="MESH",
                                category=category,tags=tags.split(),dimensions=dimensions,author="DetailKit contributors",
                                source="Original procedural geometry and materials",license="CC0-1.0",
                                file="native/DetailKit-Starter.blend",datablock=name,
                                thumbnail=f"thumbnails/{slug}.png",rules=rules,variants=variant_data))
    # Catalog sheets are rendered in Blender at once per category, then split into matching previews.
    render=bpy.data.scenes.new("Preview studio")
    camera=make_camera(render)
    q=camera.rotation_euler.to_quaternion()
    u,v=q@Vector((1,0,0)),q@Vector((0,1,0))
    camera.data.ortho_scale=9.6
    camera.data.clip_end=60
    area(render,"Large soft key",(2,-8,12),(1,.91,.82),2300,10)
    area(render,"Sky fill",(-8,-2,6),(.67,.82,1),1800,9)
    area(render,"Rim",(4,7,8),(.83,.91,1),2200,8)
    render.render.engine='BLENDER_EEVEE_NEXT' if bpy.app.version < (5,0,0) else 'BLENDER_EEVEE'
    render.eevee.taa_render_samples=20
    render.render.image_settings.file_format='PNG'
    render.render.image_settings.color_mode='RGBA'
    render.render.film_transparent=True
    render.render.resolution_x=1024
    render.render.resolution_y=1024
    render.render.resolution_percentage=100
    render.view_settings.view_transform='AgX'
    by_name={entry["name"]:entry for entry in entries}
    bpy.context.window.scene=render
    for index,category in enumerate(GROUPS):
        copies=[]
        for i,obj in enumerate(sections[category].objects):
            copy=bpy.data.objects.new(obj.name+" preview",obj.data)
            render.collection.objects.link(copy)
            extent=Vector(by_name[obj.name]["dimensions"])
            factor=1.86/max(extent.length,.001)
            copy.scale=(factor,)*3
            center=sum((vertex.co.copy() for vertex in obj.data.vertices),Vector())/len(obj.data.vertices)
            copy.location=u*((i%4-1.5)*2.4)+v*((1.5-i//4)*2.4)-center*factor
            copies.append((copy,obj,i))
        sheet=scratch/f"Starter-{index+1}.png"
        render.render.filepath=str(sheet)
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        pixels=png_pixels(sheet)
        for copy,obj,i in copies:
            x,y=i%4,3-i//4
            path=native.parent/by_name[obj.name]["thumbnail"]
            save_crop(path,pixels[y*256:(y+1)*256,x*256:(x+1)*256])
            with bpy.context.temp_override(id=obj):
                bpy.ops.ed.lib_id_load_custom_preview(filepath=str(path))
            bpy.data.objects.remove(copy,do_unlink=True)
    bpy.context.window.scene=scene
    # Persist standalone objects as native assets plus an assembled multi-object example.
    cleanup=[s for s in bpy.data.scenes if s!=scene]
    for s in cleanup:
        bpy.data.scenes.remove(s)
    collection=bpy.data.collections.new("Packing Bench Set")
    collection.asset_mark()
    collection.asset_data.catalog_id=str(uuid5(NAMESPACE_URL,"detailkit:starter:Storage and Packaging"))
    collection.asset_data.author="DetailKit contributors"
    collection.asset_data.license="CC0-1.0"
    collection.asset_data.description="Grouped carton, closed tote, and mailer on a shared floor origin."
    collection.asset_data.tags.new("warehouse")
    for name,xyz in (("Shipping Carton",(-.30,0,0)),("Snap-Lid Tote",(.29,.035,0)),("Flat Mailer",(.22,-.28,0))):
        copy=bpy.data.objects.new(name+" · Set",bpy.data.objects[name].data)
        collection.objects.link(copy)
        copy.location=xyz
    collection.use_fake_user=True
    thumb=by_name["Shipping Carton"]["thumbnail"]
    with bpy.context.temp_override(id=collection):
        bpy.ops.ed.lib_id_load_custom_preview(filepath=str(native.parent/thumb))
    entries.append(dict(id="detailkit.group.packing-bench",name=collection.name,description=collection.asset_data.description,
                        type="GROUP",category="Storage and Packaging",tags=["warehouse","carton","kit"],dimensions=[1.1,.60,.34],
                        author="DetailKit contributors",source="Original procedural geometry and materials",license="CC0-1.0",
                        file="native/DetailKit-Starter.blend",datablock=collection.name,thumbnail=thumb,
                        rules={"stackable":False,"surface":"GROUND","spacing":.10},variants=[]))
    catalog_id=uuid5(NAMESPACE_URL,"detailkit:starter:Materials")
    catalogs.append(f"{catalog_id}:DetailKit/Materials:Materials")
    for key,mat in mats.items():
        mat.use_fake_user=True
        if key not in {"steel","zinc","card","pine","teal","cream","red","black"}:
            continue
        mat.asset_mark()
        mat.asset_data.author="DetailKit contributors"
        mat.asset_data.license="CC0-1.0"
        mat.asset_data.catalog_id=str(catalog_id)
        clean_name=mat.name.split(" · ")[-1]
        mat.asset_data.description="Original procedural DetailKit material."
        mat.asset_data.tags.new(key)
        entries.append(dict(id="detailkit.material."+key,name=clean_name,type="MATERIAL",category="Materials",
                            tags=[key,"surface"],dimensions=[0,0,0],author="DetailKit contributors",
                            license="CC0-1.0",source="Original procedural material",
                            description=mat.asset_data.description,file="native/DetailKit-Starter.blend",
                            datablock=mat.name))
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(native/"DetailKit-Starter.blend"),compress=True)
    collections=[dict(id="detailkit.collection."+name.lower().replace(" ","-"),name=name,
                      type="SET",category="Asset Collections",tags=name.lower().split(),license="CC0-1.0",
                      author="DetailKit contributors",source="DetailKit Starter Props",dimensions=[0,0,0],
                      description=f"Reusable selection of props for {name.lower()}.",
                      thumbnail=next(e["thumbnail"] for e in entries if e["id"]=="detailkit.prop."+slugs[0]),
                      members=[{"id":"detailkit.prop."+slug,"weight":1.5 if i<2 else 1.0} for i,slug in enumerate(slugs)],
                      defaults={"spacing":.055 if name=="Street Clutter" else .075,
                                "layout":"CLUSTER" if name=="Street Clutter" else "GRID"})
                 for name,slugs in SETS.items()]
    (native/"blender_assets.cats.txt").write_text("\n".join(catalogs)+"\n",encoding="utf-8")
    (native.parent/"index.json").write_text(json.dumps({"version":1,"assets":entries,"collections":collections},
                                                       ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Built {sum(row['type']=='MESH' for row in entries)} props, one grouped model, and {len(collections)} sets.")


if __name__=="__main__":
    main()

