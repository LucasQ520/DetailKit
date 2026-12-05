# SPDX-License-Identifier: GPL-3.0-or-later
"""Unified metadata and user state. Reading the catalog does not import Blender data."""
from functools import lru_cache
import json
import os
from pathlib import Path
from re import fullmatch
from shutil import copytree
from tempfile import NamedTemporaryFile, TemporaryDirectory

import bpy

from ..architecture import schema
from ..decals import library as decals

STARTER = Path(__file__).with_name("starter")
NATIVE = STARTER / "native"
ARCHIVE_TYPES = {"MESH","GROUP","DECAL","SET","MATERIAL"}
TYPE_NAMES = {"MESH":"Props","GROUP":"Object Groups","GENERATOR":"Generators","PRESET":"Generator Presets",
              "DECAL":"Decals","SET":"Asset Collections","MATERIAL":"Materials"}
MODES = {"SURFACE","PATH","FILL","STACK","BRUSH"}
RULE_FIELDS = {
    "upright": True, "rotation_axes": [False,False,True], "align": True, "surface": "ANY",
    "contact_offset": 0.0, "stackable": True, "nest": 0.0, "max_height": 0.0, "spacing": 0.0,
    "weight": 1.0, "scale_min": 1.0, "scale_max": 1.0, "cluster": False, "modes": sorted(MODES),
}
EMPTY_STATE={"assets":[],"collections":[],"favorites":[],"recent":[],"packs":[]}
PRESETS = {
    "detailkit.preset.service-pipe": ("PIPE","Mounted Service Pipe","Small wall-mounted service run with clamps and unions.",
                                    {"diameter":.064,"corner_radius":.13,"brackets":True,"bracket_spacing":.62,"connectors":True}),
    "detailkit.preset.hanging-cables": ("CABLE","Hanging Cable Trio","Three spaced utility cables with shallow sag.",
                                       {"diameter":.021,"count":3,"spacing":.062,"sag":.17,"hardware":True}),
}


def user_dir(create=False):
    override = os.environ.get("DETAILKIT_LIBRARY_DIR")
    if override:
        folder=Path(override).expanduser().resolve()
        if create:
            folder.mkdir(parents=True,exist_ok=True)
        return folder
    folder=Path(bpy.utils.user_resource("CONFIG"))/"detailkit"/"library"
    if not folder.exists():
        legacy=Path(bpy.utils.extension_path_user(__package__.rsplit(".",1)[0],path="library",create=False))
        if legacy.is_dir():
            folder.parent.mkdir(parents=True,exist_ok=True)
            # Keep the old library intact. Publish the migrated copy only when it is complete.
            with TemporaryDirectory(prefix=".detailkit-",dir=folder.parent) as temporary:
                staged=Path(temporary)/"library"
                copytree(legacy,staged)
                try:
                    staged.rename(folder)
                except FileExistsError:
                    if not folder.is_dir():
                        raise
        if create:
            folder.mkdir(parents=True,exist_ok=True)
    return folder


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def atomic_json(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        with NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name)
            json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
            stream.write("\n")
        os.replace(temporary,path)
    finally:
        if temporary and temporary.is_file():
            temporary.unlink()


def file_at(folder, relative):
    """Resolve strictly within a library root, including when users add junctions or symlinks."""
    if (not isinstance(relative,str) or len(relative)>240 or
            any(not fullmatch(r"[\w][\w .-]*",part) or part.endswith(("."," ")) or
                part.split(".")[0].rstrip().upper() in
                {"CON","PRN","AUX","NUL",*(f"{device}{number}" for device in ("COM","LPT") for number in "123456789¹²³")}
                for part in relative.split("/"))):
        raise ValueError("Invalid relative asset file path.")
    folder=folder.resolve()
    path=(folder/relative).resolve()
    if not path.is_relative_to(folder):
        raise ValueError("An asset path leaves the library folder.")
    return path


def stored_state():
    path=user_dir()/"library.json"
    try:
        stat=path.stat()
    except FileNotFoundError:
        return EMPTY_STATE
    return _cached_state(str(path),stat.st_mtime_ns,stat.st_size)


@lru_cache(maxsize=2)
def _cached_state(filepath,mtime,size):
    return read_json(Path(filepath))


def edit_state(change):
    # Re-read latest state before committing changes made by another Blender session.
    path=user_dir(True)/"library.json"
    document=read_json(path) if path.exists() else {"assets":[],"collections":[],"favorites":[],"recent":[],"packs":[]}
    change(document)
    atomic_json(path,document)
    _cached_state.cache_clear()


def base(identifier,name,kind,category,description,tags=(),**data):
    return dict(id=identifier,name=name,type=kind,category=category,description=description,tags=list(tags),
                source="DetailKit",author="DetailKit contributors",license="GPL-3.0-or-later",dimensions=[0]*3,
                **data)


@lru_cache(maxsize=1)
def builtins():
    doc=read_json(STARTER/"index.json")
    rows=[{**item,"_root":STARTER} for item in doc["assets"]+doc["collections"]]
    def generator_thumb(key):
        return {"_root":STARTER,"thumbnail":"generators/"+key.lower()+".png"}

    for kind in ("PIPE","CABLE"):
        rows.append(base("detailkit.generator."+kind.lower(),{"PIPE":"Pipe Builder","CABLE":"Cable Builder"}[kind],
                         "GENERATOR","Pipes and Cables","Draw an editable utility route in the viewport.",
                         [kind.lower(),"utility"],generator=kind,route=True,**generator_thumb(kind)))
    for key,item in schema.COMPONENTS.items():
        rows.append(base("detailkit.generator."+key.lower(),item.name,"GENERATOR",schema.CATEGORIES[item.category],
                         "Draw an editable route." if item.path else "Generate an editable architectural component.",
                         ["architecture",key.lower().replace("_"," ")],generator=key,route=item.path,
                         dimensions_hint=[item.width,item.height,item.depth],
                         rules={"surface":"WALL"} if key in {"DISTRIBUTION_PANEL","METER_BOX"} else {},
                         **generator_thumb(key)))
    for identifier,(key,name,desc,fields) in PRESETS.items():
        rows.append(base(identifier,name,"PRESET","Pipes and Cables",desc,["utility","preset"],
                         generator=key,route=True,settings=fields,**generator_thumb(key)))
    for item in read_json(decals.MEDIA/"index.json"):
        filename=item["file"]
        rows.append({**base("detailkit.decal."+Path(filename).stem,item["name"],"DECAL",
                    item["category"],"Project original DetailKit artwork onto a mesh.",item["tags"].split()),
                    "license":"CC0-1.0","source":"Original procedural artwork","_root":decals.MEDIA,
                    "thumbnail":filename,"image":filename,"builtin_decal":True})
    return tuple(rows)


def image_identifier(image):
    # Retain across saves, including packs and negative legacy references, without altering source files.
    from uuid import NAMESPACE_URL, uuid5
    return "scene.decal."+uuid5(NAMESPACE_URL,image.filepath_raw+"\n"+image.name).hex


def scene_decals(scene, rows):
    by_file={str(file_at(r["_root"],r["image"])).casefold() for r in rows if r.get("builtin_decal")}
    for entry in scene.detailkit_decal_assets:
        image=entry.texture.image
        if not image or bpy.path.abspath(image.filepath).casefold() in by_file:
            continue
        yield {**base(entry.library_id or image_identifier(image),entry.name,"DECAL",entry.category,"Decal from this Blender scene.",
                      entry.tags.split()),"source":"Current scene","author":"","license":entry.credit or "Unspecified",
               "scene_image":image,"scene_favorite":entry.favorite}


@lru_cache(maxsize=24)
def pack_rows(folder, mtime):
    doc=read_json(folder/"manifest.json")
    return [{**row,"_root":folder} for row in doc["assets"]+doc.get("collections",[])]


def records(scene=None):
    state=stored_state()
    rows=list(builtins())
    folder=user_dir()
    rows.extend({**row,"_root":folder,"_editable":True} for row in state["assets"]+state["collections"])
    for name in state["packs"]:
        try:
            pack=file_at(folder,"packs/"+name)
            rows.extend(pack_rows(pack,(pack/"manifest.json").stat().st_mtime_ns))
        except (ValueError,OSError):
            continue
    if scene is not None and scene.detailkit_decal_assets:
        rows.extend(scene_decals(scene,rows))
    return {row["id"]:row for row in rows}


def visible(rows, query="", category="", tags="", kind="", view="ALL", state=None):
    state=state if state is not None else stored_state()
    query=query.casefold().split()
    tags=tags.casefold().split()
    recent={key:i for i,key in enumerate(state["recent"])}
    favorites=set(state["favorites"])
    filtered=[]
    for row in rows:
        if kind and row["type"]!=kind or category and category.casefold() not in row["category"].casefold():
            continue
        if view=="FAVORITES" and row["id"] not in favorites and not row.get("scene_favorite"):
            continue
        if view=="RECENT" and row["id"] not in recent:
            continue
        tag_text=" ".join(row.get("tags",())).casefold()
        haystack=" ".join((row["name"],row["category"],row.get("description",""),tag_text)).casefold()
        if all(t in haystack for t in query) and all(t in tag_text for t in tags):
            filtered.append(row)
    if view=="RECENT":
        return sorted(filtered,key=lambda r:recent[r["id"]])
    return sorted(filtered,key=lambda r:(list(TYPE_NAMES).index(r["type"]),r["category"],r["name"].casefold()))


def touch(*keys):
    def update(document):
        recent=list(dict.fromkeys([*keys,*document["recent"]]))
        document["recent"]=recent[:64]
    edit_state(update)


def toggle_favorite(key):
    def change(document):
        favorites=document["favorites"]
        if key in favorites:
            favorites.remove(key)
        else:
            favorites.append(key)
    edit_state(change)


def dimensions(entry):
    return entry.get("dimensions_hint") or entry.get("dimensions",(0,0,0))


def rules(entry):
    return {**RULE_FIELDS, **entry.get("rules",{})}


def members(row, index, mode):
    if row["type"]!="SET":
        return [(row,1.0)]
    choices=[]
    for item in row.get("members",[]):
        source=index.get(item["id"])
        if source and source["type"] in {"MESH","GROUP"}:
            if mode in rules(source)["modes"] and (mode!="STACK" or rules(source)["stackable"]):
                choices.append((source,item.get("weight",1.0)))
    if not choices:
        raise ValueError("This collection has no assets compatible with the chosen tool.")
    return choices

