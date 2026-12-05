# SPDX-License-Identifier: GPL-3.0-or-later
"""Data-only environment recipe validation and user storage."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
from re import fullmatch
from uuid import uuid4

from . import model
from ..architecture import schema
from ..assets import catalog, packs
from ..decals import signs

BUILTINS=Path(__file__).with_name("presets.json")
KINDS={"PROP","STACK","PART","ROUTE","DECAL","SIGN","ASSEMBLY"}
ASSEMBLIES={"ELECTRICAL","AC","VENTILATION","STORAGE","METER","TOOL_WALL"}
LAYOUTS={"AUTO","GRID","RANDOM","CLUSTER","EDGE"}
OPTIONS={
    "PART": {"width","height","depth","length","thickness","spacing","radius","supports","ceiling",
             "flanges","end_posts","plates","style","detail","blade_count","blade_angle","rail_count","covers"},
    "ROUTE": {"width","height","depth","length","thickness","spacing","radius","supports","ceiling","flanges",
              "end_posts","plates","style","detail","rail_count","covers","diameter","corner_radius",
              "brackets","bracket_spacing","mount_distance","wall_direction","elbows","connectors","sag",
              "count","layout","hardware","variation"},
}
BOOLEAN={"supports","ceiling","flanges","end_posts","plates","brackets","elbows","connectors","hardware"}
ENUMS={
    "style":{"STANDARD","HEAVY","FLUSH"},"detail":{"HIGH","LOW"},"covers":{"GRATE","CONCRETE","OPEN"},
    "layout":{"PARALLEL","BUNDLE"},"wall_direction":{"PX","NX","PY","NY","PZ","NZ"},
}
PRESET_LIMIT=1024*1024
CUSTOM_LIMIT=128
IDENTIFIER=r"[a-z0-9][a-z0-9._-]{0,95}"
DEFAULTS={"density":1.0,"spacing":.035,"cleanliness":.48,"organization":.70,"clustering":.48,"variation":.22,
          "seed":11}


def need(condition,message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    return isinstance(value,str) and bool(fullmatch(IDENTIFIER,value))


def text(value,limit,blank=False):
    return isinstance(value,str) and len(value)<=limit and (blank or bool(value.strip()))


def numeric(value,low,high):
    return packs.number(value,low,high)


def validate_options(options, kind, generator):
    need(isinstance(options,dict) and set(options)<=OPTIONS.get(kind,set()),"Unknown generator setting.")
    if generator in {"PIPE","CABLE"}:
        valid=({"diameter","corner_radius","brackets","bracket_spacing","mount_distance","wall_direction",
                "elbows","connectors"} if generator=="PIPE" else
               {"diameter","sag","count","spacing","layout","hardware","variation"})
        need(set(options)<=valid,"A route setting does not belong to its generator.")
    for key,value in options.items():
        if key in BOOLEAN:
            valid=type(value) is bool
        elif key in ENUMS:
            valid=isinstance(value,str) and value in ENUMS[key]
        elif key in {"count","rail_count","blade_count"}:
            valid=type(value) is int and 1<=value<={"count":32,"rail_count":8,"blade_count":40}[key]
            if key=="blade_count":
                valid=valid and value>=2
        else:
            low=-1.2 if key=="blade_angle" else 0
            if key in {"width","height","depth","length","thickness","bracket_spacing","mount_distance","diameter"}:
                low=.002
            valid=numeric(value,low,1.2 if key=="blade_angle" else 100)
        need(valid,f"Invalid generator setting {key}.")


def validate(doc,*,allow_builtin=False):
    need(isinstance(doc,dict) and type(doc.get("version")) is int and doc["version"]==1,
         "Unsupported Environment preset format. Use version 1.")
    need(set(doc)<={"version","id","name","description","defaults","layers","rules","dependencies","notes"},
         "Unknown fields in Environment preset.")
    ident=doc.get("id")
    need(identifier(ident),"Invalid Environment preset identifier.")
    need(allow_builtin or not ident.startswith("detailkit."),"Choose your own namespace for a custom preset.")
    need(text(doc.get("name"),96) and text(doc.get("description"),1500,True),"A preset needs a name and description.")
    defaults=doc.get("defaults",{})
    need(isinstance(defaults,dict) and set(defaults)<=DEFAULTS.keys(),"Unknown preset default.")
    for key,val in defaults.items():
        high={"density":3,"spacing":4,"seed":2147483647}.get(key,1)
        need(numeric(val,0,high) and (key!="seed" or type(val) is int),f"Invalid default {key}.")
    layers=doc.get("layers",{})
    need(isinstance(layers,dict) and set(layers)<=model.LAYERS.keys(),"Unknown detail layer.")
    for layer in layers.values():
        need(isinstance(layer,dict) and set(layer)<={"enabled","density"} and
             type(layer.get("enabled",True)) is bool and numeric(layer.get("density",1),0,3),
             "Invalid defaults for a detail layer.")
    notes=doc.get("notes",[])
    need(isinstance(notes,list) and len(notes)<=20 and all(text(note,300) for note in notes),"Invalid preset notes.")
    deps=doc.get("dependencies",[])
    need(isinstance(deps,list) and len(deps)<=100 and all(identifier(dep) for dep in deps),"Invalid asset dependencies.")
    rules=doc.get("rules")
    need(isinstance(rules,list) and 0<len(rules)<=96,"A preset needs 1 to 96 rules.")
    seen={}
    allowed={"id","layer","kind","zones","tag","avoid_tags","assets","generator","options","count","spacing","scale",
             "rotation","layout","window","grime","size","height","sign","text","assembly","offset","connect",
             "requires","strict","near","wall_mount","site_limit","services","tier","around","group"}
    for rule in rules:
        need(isinstance(rule,dict) and set(rule)<=allowed and identifier(rule.get("id")),
             "Invalid rule or unknown rule fields.")
        key=rule["id"]
        need(key not in seen,"Duplicate preset rule ID.")
        required=rule.get("requires",[])
        need(isinstance(required,list) and all(identifier(item) and item in seen for item in required),
             "Rule dependencies must name earlier rules.")
        near=rule.get("near")
        need(near is None or identifier(near) and near in seen,"A nearby rule must precede this rule.")
        tier=rule.get("tier",1)
        need(type(tier) is int and 1<=tier<=3,"Detail tier must be 1, 2, or 3.")
        need(all(seen[item]<=tier for item in [*required,*([near] if near else [])]),
             "Companions cannot depend on a higher detail tier.")
        if "around" in rule:
            need(near is not None and numeric(rule["around"],.10,5),"A local radius needs an earlier nearby rule.")
        need(text(rule.get("group",""),64,True),"Invalid arrangement group name.")
        seen[key]=tier
        kind=rule.get("kind")
        need(isinstance(kind,str) and kind in KINDS and rule.get("layer") in model.LAYERS,"Invalid rule type or layer.")
        zones=rule.get("zones")
        need(isinstance(zones,list) and bool(zones) and all(isinstance(z,str) and z in model.ZONE_TYPES and z!="EXCLUDE"
                                                         for z in zones),"Invalid compatible zones.")
        need(text(rule.get("tag",""),32,True),"Invalid zone label.")
        avoid=rule.get("avoid_tags",[])
        need(isinstance(avoid,list) and len(avoid)<=20 and all(text(z,32) for z in avoid),"Invalid excluded zone labels.")
        need(type(rule.get("count",1)) is int and 1<=rule.get("count",1)<=96,"Invalid placement count.")
        need(numeric(rule.get("spacing",.10),0,10),"Invalid spacing.")
        need(numeric(rule.get("rotation",0),0,180),"Rotation is measured in degrees up to 180.")
        need(numeric(rule.get("grime",0),0,1),"Grime must be from 0 to 1.")
        need(numeric(rule.get("offset",0),0,5),"Invalid route or contact offset.")
        need(type(rule.get("site_limit",96)) is int and 1<=rule.get("site_limit",96)<=96,
             "Invalid maximum number of compatible sites.")
        for flag in ("connect","strict","wall_mount","services"):
            need(type(rule.get(flag,False)) is bool,"Invalid rule flag.")
        for field in ("size","height"):
            need(numeric(rule.get(field,1),.015,10),f"Invalid {field}.")
        scale=rule.get("scale",[1,1])
        need(isinstance(scale,list) and len(scale)==2 and all(numeric(x,.05,5) for x in scale)
             and scale[0]<=scale[1],"Invalid scale limits.")
        window=rule.get("window",[0,0,1,1])
        need(isinstance(window,list) and len(window)==4 and all(numeric(x,0,1) for x in window)
             and window[0]<window[2] and window[1]<window[3],"Invalid normalized zone window.")
        layout=rule.get("layout","AUTO")
        need(isinstance(layout,str) and layout in LAYOUTS,"Invalid distribution layout.")
        assets=rule.get("assets",[])
        need(isinstance(assets,list) and len(assets)<=80,"Invalid asset list.")
        for asset in assets:
            need(isinstance(asset,dict) and set(asset)<={"id","weight"} and identifier(asset.get("id"))
                 and numeric(asset.get("weight",1),0,1000),"Invalid asset reference or weight.")
        if kind in {"PROP","STACK","DECAL"} or rule.get("assembly")=="STORAGE":
            need(bool(assets),"The rule needs one or more asset references.")
        generator=rule.get("generator","")
        need(isinstance(generator,str),"Invalid generator reference.")
        if kind=="PART":
            need(generator in schema.COMPONENTS and not schema.COMPONENTS[generator].path,"Unknown surface generator.")
        if kind=="ROUTE":
            need(generator in {"PIPE","CABLE"} or generator in schema.COMPONENTS and schema.COMPONENTS[generator].path,
                 "Unknown route generator.")
        validate_options(rule.get("options",{}),kind,generator)
        if kind=="SIGN":
            need(rule.get("sign","ROOM") in signs.PRESETS and text(rule.get("text",""),80,True),"Invalid sign.")
        if kind=="ASSEMBLY":
            need(rule.get("assembly") in ASSEMBLIES,"Unknown assembly.")
    return doc


@lru_cache(maxsize=1)
def builtin_presets():
    return {entry["id"]:entry for entry in (validate(item,allow_builtin=True) for item in catalog.read_json(BUILTINS))}


def custom_path():
    return catalog.user_dir()/"environment-presets.json"


def custom():
    path=custom_path()
    if not path.is_file():
        return {}
    data=catalog.read_json(path)
    need(isinstance(data,list) and len(data)<=CUSTOM_LIMIT,"Invalid personal Environment preset library.")
    return {item["id"]:validate(item) for item in data}


def packed():
    result={}
    root=catalog.user_dir()
    for folder in catalog.stored_state()["packs"]:
        path=catalog.file_at(root,"packs/"+folder+"/manifest.json")
        if not path.is_file():
            continue
        for item in catalog.read_json(path).get("presets",[]):
            result[item["id"]]=validate(item)
    return result


def available():
    return {**builtin_presets(),**packed(),**custom()}


def get(key):
    recipe=available().get(key)
    if recipe is None:
        raise ValueError("This Environment preset is missing. Choose an installed preset.")
    return recipe


def apply(state,recipe):
    model.initialize(state)
    state.preset=recipe["id"]
    for key,value in {**DEFAULTS,**recipe.get("defaults",{})}.items():
        setattr(state,key,value)
    for layer in state.layers:
        opts=recipe.get("layers",{}).get(layer.key,{})
        layer.enabled,layer.density=opts.get("enabled",True),opts.get("density",1)


def clone(recipe,state,*,blank=False):
    status=deepcopy(recipe)
    status["id"]="user.environment."+uuid4().hex
    status["name"]="New Environment" if blank else status["name"]+" Copy"
    if blank:
        status["description"]="A custom zone-based detailing recipe."
        status["rules"]=[{"id":"table-props","kind":"PROP","layer":"CLUTTER","zones":["TABLE","SHELF"],
                          "assets":[{"id":"detailkit.prop.coffee-mug"}],"count":3,"spacing":.10}]
        status.pop("notes",None)
        status.pop("dependencies",None)
    status["defaults"]={key:getattr(state,key) for key in DEFAULTS}
    status["layers"]={layer.key:{"enabled":layer.enabled,"density":layer.density} for layer in state.layers}
    return status


def save(doc,*,replace=False):
    validate(doc)
    entries=custom()
    key=doc["id"]
    need(key not in packed() and (replace or key not in entries),"A preset with that ID is installed.")
    need(len(entries)<CUSTOM_LIMIT or key in entries,"The personal preset library is full.")
    entries[key]=doc
    catalog.atomic_json(custom_path(),list(entries.values()))
    return doc


def decode(raw):
    need(len(raw.encode("utf-8"))<=PRESET_LIMIT,"Preset JSON exceeds 1 MiB.")
    try:
        return validate(json.loads(raw))
    except (TypeError,RecursionError,OverflowError) as error:
        raise ValueError("Invalid Environment preset data.") from error


def imported(path):
    if path.stat().st_size>PRESET_LIMIT:
        raise ValueError("Preset JSON exceeds 1 MiB.")
    return save(decode(path.read_text(encoding="utf-8-sig")))


def export(path,recipe):
    doc=deepcopy(recipe)
    if doc["id"].startswith("detailkit."):
        suffix=doc["id"].rsplit(".",1)[-1]
        doc["id"]="share.environment."+suffix
    validate(doc)
    catalog.atomic_json(path,doc)

