# SPDX-License-Identifier: GPL-3.0-or-later
"""Read and write versioned DetailKit packs without using archive extraction helpers."""
from copy import deepcopy
from math import isfinite
from pathlib import Path
from re import fullmatch
import shutil
from stat import S_IFDIR, S_IFMT, S_IFREG
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from . import catalog

PACK_LIMIT=512*1024*1024
MANIFEST_LIMIT=8*1024*1024
FILES_LIMIT=12000
IDENTIFIER=r"[a-z0-9][a-z0-9._-]{0,95}"
IMAGE_EXTS={".png",".jpg",".jpeg",".tga",".tif",".tiff",".exr",".webp",".bmp"}
PACK_EXTS=IMAGE_EXTS|{".blend",".json",".txt",".md"}
SURFACES={"ANY","GROUND","WALL","CEILING"}
LAYOUTS={"GRID","RANDOM","CLUSTER","EDGE","ALTERNATE","STACK"}


def require(condition,message):
    if not condition:
        raise ValueError(message)


def number(value, low, high):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value) and low<=value<=high


def validate_rules(rules):
    require(isinstance(rules,dict) and not (set(rules)-set(catalog.RULE_FIELDS)), "Unknown placement rule.")
    for key,val in rules.items():
        default=catalog.RULE_FIELDS[key]
        valid=True
        if isinstance(default,bool):
            valid=isinstance(val,bool)
        elif key=="rotation_axes":
            valid=isinstance(val,list) and len(val)==3 and all(isinstance(x,bool) for x in val)
        elif key=="modes":
            valid=isinstance(val,list) and all(isinstance(x,str) and x in catalog.MODES for x in val)
        elif key=="surface":
            valid=isinstance(val,str) and val in SURFACES
        elif key in {"scale_min","scale_max"}:
            valid=number(val,.01,20)
        elif key=="contact_offset":
            valid=number(val,-1,1)
        else:
            valid=number(val,0,1000)
        require(valid,f"Invalid placement rule: {key}.")
    require(rules.get("scale_min",1)<=rules.get("scale_max",1),"Minimum scale exceeds maximum scale.")


def safe_file(root,path,suffixes):
    target=catalog.file_at(root,path)
    require(target.suffix.casefold() in suffixes,"Unsupported file type in asset manifest.")
    require(target.is_file(),f"Pack content is missing {target.name}.")
    return target


def valid_text(value,maxlength,empty=False):
    return isinstance(value,str) and len(value)<=maxlength and (empty or bool(value.strip()))


def validate(document,root,known):
    require(isinstance(document,dict) and type(document.get("version")) is int and document["version"]==1,
            "Unsupported asset pack format version.")
    require(valid_text(document.get("name"),128),"The pack needs a name.")
    assets, sets = document.get("assets"),document.get("collections",[])
    require(isinstance(assets,list) and isinstance(sets,list) and len(assets)+len(sets)<=10000,
            "Invalid asset or collection list.")
    presets=document.get("presets",[])
    require(isinstance(presets,list) and len(presets)<=128,"Invalid Environment preset list.")
    require(bool(assets or sets or presets),"The pack has no entries.")
    if presets:
        from ..environment import presets as library
        existing=library.available()
        ids=set()
        for preset in presets:
            library.validate(preset)
            require(preset["id"] not in ids and preset["id"] not in existing,
                    "An Environment preset identifier is already installed.")
            ids.add(preset["id"])
    identifiers=set()
    types={key:row["type"] for key,row in known.items()}
    for row in assets+sets:
        require(isinstance(row,dict),"Each entry must be an object.")
        identifier=row.get("id")
        require(isinstance(identifier,str) and fullmatch(IDENTIFIER,identifier),"Invalid asset identifier.")
        require(identifier not in identifiers,"Duplicate asset identifier in pack.")
        require(identifier not in known,"An asset identifier is already installed.")
        identifiers.add(identifier)
        kind=row.get("type")
        require(isinstance(kind,str) and kind in catalog.ARCHIVE_TYPES,"Unsupported content type.")
        types[identifier]=kind
        for key,limit in (("name",128),("description",2048),("category",96),("author",128),("license",256),("source",512)):
            require(valid_text(row.get(key),limit,key=="description"),f"Invalid or missing asset {key}.")
        tags=row.get("tags",[])
        require(isinstance(tags,list) and len(tags)<=48 and all(valid_text(tag,60) for tag in tags),"Invalid asset tags.")
        dims=row.get("dimensions",[0,0,0])
        require(isinstance(dims,list) and len(dims)==3 and all(number(x,0,10000) for x in dims),"Invalid dimensions.")
        if "thumbnail" in row:
            safe_file(root,row["thumbnail"],IMAGE_EXTS)
        validate_rules(row.get("rules",{}))
        variants=row.get("variants",[])
        require(isinstance(variants,list) and len(variants)<=48,"Invalid variants.")
        names=set()
        for variant in variants:
            require(kind in {"GROUP","MESH"} and isinstance(variant,dict) and valid_text(variant.get("name"),80),
                    "Invalid model or material variant.")
            require(variant["name"] not in names|{"Default"},"Duplicate variant name.")
            names.add(variant["name"])
            if "datablock" in variant:
                require(valid_text(variant["datablock"],128),"Invalid model variant reference.")
            material_slots=variant.get("materials",{})
            require(isinstance(material_slots,dict) and len(material_slots)<=64 and
                    all(fullmatch(r"0|[1-9][0-9]{0,2}",slot) and valid_text(mat,128)
                        for slot,mat in material_slots.items()),"Invalid material overrides.")
        if kind in {"GROUP","MESH","MATERIAL"}:
            safe_file(root,row.get("file"),{".blend"})
            require(valid_text(row.get("datablock"),128),"A mesh or group needs a Blender datablock name.")
            if kind=="GROUP":
                require(all(not v.get("materials") for v in variants),"Group variants may choose a different collection.")
        elif kind=="DECAL":
            safe_file(root,row.get("image"),IMAGE_EXTS)
            maps=row.get("maps",{})
            require(isinstance(maps,dict) and not (set(maps)-{"mask","normal","roughness_map","metallic_map","emission_map"}),
                    "Invalid decal texture maps.")
            for path in maps.values():
                safe_file(root,path,IMAGE_EXTS)
    require(all(row["type"]!="SET" for row in assets) and all(row["type"]=="SET" for row in sets),
            "Put collections in the collections list.")
    for row in sets:
        members=row.get("members")
        require(isinstance(members,list) and 0<len(members)<=10000,"An asset collection needs members.")
        seen=set()
        for item in members:
            require(isinstance(item,dict) and isinstance(item.get("id"),str)
                    and types.get(item["id"]) in {"MESH","GROUP"},"A collection references an unavailable model.")
            require(item["id"] not in seen and number(item.get("weight",1),0,1000),"Invalid collection weight or duplicate.")
            seen.add(item["id"])
        defaults=row.get("defaults",{})
        require(isinstance(defaults,dict) and set(defaults)<={"layout","spacing"}
                and isinstance(defaults.get("layout","GRID"),str) and defaults.get("layout","GRID") in LAYOUTS
                and number(defaults.get("spacing",0),0,1000),"Invalid collection defaults.")
    return document


def import_pack(path):
    root=catalog.user_dir(True)
    packs=root/"packs"
    packs.mkdir(exist_ok=True)
    folder=catalog.file_at(root,"packs/"+uuid4().hex)
    try:
        with TemporaryDirectory(dir=packs,prefix="incoming-") as temporary:
            stage=Path(temporary)/"pack"
            stage.mkdir()
            with ZipFile(path) as archive:
                seen=set()
                total=0
                records=archive.infolist()
                require(len(records)<=FILES_LIMIT,"The archive contains too many files.")
                for rec in records:
                    require(rec.orig_filename==rec.filename and not rec.flag_bits&1,"Invalid or encrypted archive entry.")
                    rel=rec.filename.rstrip("/") if rec.is_dir() else rec.filename
                    output=catalog.file_at(stage,rel)
                    normalized=rel.casefold()
                    require(normalized not in seen,"Duplicate or case-conflicting archive path.")
                    seen.add(normalized)
                    mode=S_IFMT(rec.external_attr>>16)
                    require(mode in (0,S_IFREG,S_IFDIR) and (mode!=S_IFDIR or rec.is_dir()),
                            "Links and special files are forbidden in asset packs.")
                    if rec.is_dir():
                        output.mkdir(parents=True,exist_ok=True)
                        continue
                    allowed=MANIFEST_LIMIT if rel=="manifest.json" else PACK_LIMIT
                    total+=rec.file_size
                    require(rec.file_size<=allowed and total<=PACK_LIMIT,"The archive exceeds the pack size limit.")
                    require(output.suffix.casefold() in PACK_EXTS,"Unsupported archive file type.")
                    output.parent.mkdir(parents=True,exist_ok=True)
                    with archive.open(rec) as source, output.open("xb") as destination:
                        remaining=rec.file_size
                        for block in iter(lambda:source.read(1024*1024),b""):
                            remaining-=len(block)
                            require(remaining>=0,"Invalid compressed file length.")
                            destination.write(block)
                        require(not remaining,"Incomplete compressed file.")
            manifest=stage/"manifest.json"
            require(manifest.is_file(),"The archive needs manifest.json at its root.")
            document=validate(catalog.read_json(manifest),stage,catalog.records())
            stage.rename(folder)
    except (BadZipFile,OSError,TypeError,OverflowError,RecursionError,RuntimeError) as error:
        raise ValueError(f"Could not import this asset pack: {error}") from error
    try:
        catalog.edit_state(lambda state:state["packs"].append(folder.name))
    except Exception:
        shutil.rmtree(folder)
        raise
    return document


def export_pack(path,rows,index,name="DetailKit Asset Pack",*,environment_presets=()):
    from json import dumps
    require(all(row["type"] in catalog.ARCHIVE_TYPES and "_root" in row for row in rows),
            "Only file-backed models, decals and collections can be exported.")
    requested={row["id"]:row for row in rows}
    for row in rows:
        for member in row.get("members",[]):
            entry=index.get(member["id"])
            require(entry is not None,"A collection has a missing member.")
            if not entry.get("_root")==catalog.STARTER:
                requested[entry["id"]]=entry
    assets,sets=[],[]
    files={}
    roots={}
    for row in requested.values():
        source_root=row["_root"]
        origin=roots.setdefault(source_root,"content/"+str(len(roots)+1))
        exported={key:deepcopy(val) for key,val in row.items()
                  if not key.startswith("_") and key not in {"builtin_decal","scene_image"}}
        for key in ("file","thumbnail","image"):
            if key in exported:
                path_in=exported[key]
                exported[key]=origin+"/"+path_in
                files[exported[key]]=catalog.file_at(source_root,path_in)
        if "maps" in exported:
            for key,rel in list(exported["maps"].items()):
                exported["maps"][key]=origin+"/"+rel
                files[origin+"/"+rel]=catalog.file_at(source_root,rel)
        if row.get("builtin_decal"):
            from ..decals import library
            for item in catalog.read_json(library.MEDIA/"index.json"):
                if item["file"]==row["image"] and item.get("maps"):
                    exported["maps"]={key:origin+"/"+rel for key,rel in item["maps"].items()}
                    files.update({origin+"/"+rel:library.MEDIA/rel for rel in item["maps"].values()})
        if source_root.parent.name=="packs":
            for item in source_root.rglob("*"):
                if item.is_file() and item.suffix.casefold() in IMAGE_EXTS|{".txt",".md"}:
                    rel=item.relative_to(source_root).as_posix()
                    files[origin+"/"+rel]=catalog.file_at(source_root,rel)
        (sets if row["type"]=="SET" else assets).append(exported)
    require(bool(assets or sets or environment_presets),"Choose at least one asset, collection, or preset to export.")
    require(all(source.is_file() for source in files.values()),"A referenced file is missing.")
    document={"version":1,"name":name,"assets":assets,"collections":sets}
    if environment_presets:
        document["presets"]=list(environment_presets)
    temporary=path.with_name(path.name+"."+uuid4().hex+".partial")
    try:
        with ZipFile(temporary,"w",compression=ZIP_DEFLATED,compresslevel=5) as out:
            out.writestr("manifest.json",dumps(document,ensure_ascii=False,indent=2,allow_nan=False))
            for relative,source in sorted(files.items()):
                out.write(source,relative)
        temporary.replace(path)
    finally:
        if temporary.is_file():
            temporary.unlink()
    return document

