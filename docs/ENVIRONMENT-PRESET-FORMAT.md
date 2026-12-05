# DetailKit Environment preset format v1

Environment presets are UTF-8 JSON. Store a single definition in a local JSON file. To distribute it with non-starter assets, include the same definition in the optional presets array of a DetailKit v1 .dkpack manifest. The pack can contain assets, source collections, and presets in one archive.

## Example

    {
      "version": 1,
      "id": "org.example.breakroom",
      "name": "Breakroom",
      "description": "Crockery and a marked service cabinet.",
      "defaults": {
        "seed": 51,
        "density": 1.0,
        "spacing": 0.035,
        "cleanliness": 0.8,
        "organization": 0.8,
        "clustering": 0.3,
        "variation": 0.25
      },
      "layers": {
        "CLUTTER": {"enabled": true, "density": 1.1}
      },
      "dependencies": ["detailkit.prop.coffee-mug"],
      "rules": [
        {
          "id": "cups",
          "kind": "PROP",
          "layer": "CLUTTER",
          "zones": ["TABLE", "SHELF"],
          "assets": [{"id": "detailkit.prop.coffee-mug", "weight": 2}],
          "count": 5,
          "layout": "GRID",
          "window": [0.15, 0.10, 0.86, 0.85],
          "spacing": 0.08,
          "scale": [0.95, 1.05],
          "rotation": 12
        },
        {
          "id": "cabinet",
          "kind": "PART",
          "layer": "UTILITY",
          "zones": ["WALL"],
          "generator": "JUNCTION_BOX",
          "options": {"width": 0.24, "height": 0.18},
          "count": 1
        }
      ]
    }

## Preset fields

- **version** is the integer 1. **id** is stable and limited to 96 lowercase ASCII letters, digits, periods, underscores, or hyphens, starting with a letter or digit. The detailkit. namespace belongs to built-in content.
- **name**, **description**, and a nonempty ordered **rules** array are required. Include at most 96 rules. **notes** may list up to 20 artist-facing notes.
- **defaults** may contain density (0 to 3), spacing (0 to 4 meters), seed (0 to 2,147,483,647), and cleanliness, organization, clustering, and variation (0 to 1).
- **layers** maps any of ARCH, LINES, UTILITY, CLUTTER, DECALS, GROUND to an optional enabled Boolean and density (0 to 3). Only the six known layers are allowed.
- **dependencies** contains Library IDs that can be resolved in the target installation. Missing dependencies are reported at preview or generate time. No asset is automatically downloaded.

## Rules

**id**, **kind**, **layer**, and **zones** are required. Zone strings are WALL, GROUND, CEILING, CORNER, EDGE, TABLE, SHELF, UTILITY. Enabled Exclusion zones apply to all recipes. **tag** specifies a zone label. **strict** requires that label even if the zone has none. **avoid_tags** excludes matching labels. **requires** names rules earlier in the array. A rule with an unmet dependency is skipped.

| Kind | Inputs |
| --- | --- |
| PROP | Weighted **assets** referring to Mesh, Object Group, or Asset Collection IDs. Entries must allow Fill. |
| STACK | Weighted stackable Library assets. **count** is the requested stack size. **height** caps a stack in meters. |
| PART | **generator** names an existing non-route architecture component. **options** supplies its native dimension or detail settings. |
| ROUTE | **generator** names PIPE, CABLE, or a route-based architecture component. An open curve or a resolved edge guide supplies the path. **offset** lifts the route. **connect** requires at least one reachable, direction-compatible existing socket. |
| DECAL | Weighted Decal IDs and **size** for width in meters. Projection stays on the one support mesh. |
| SIGN | **sign** selects ROOM, WARNING, EQUIPMENT, DIRECTION, DOOR, or ID. **text** and **size** customize lettering. |
| ASSEMBLY | **assembly** selects ELECTRICAL, AC, VENTILATION, or STORAGE. Ventilation uses the zone's route. Storage takes **assets** and uses the existing shelf zone. |

**count** is the requested quantity per zone before density and cleanliness scaling, with an upper limit of 96 attempts to accept per rule and a global budget. Exclusion and clearance can lower actual yield. **spacing** is the minimum extra clearance in meters. **scale** is a lower and upper multiplier in the range .05 to 5, applied to prop variation. Native asset rules also apply. **rotation** is the maximum random variation in degrees, from 0 to 180. **layout** may be AUTO, GRID, RANDOM, CLUSTER, or EDGE. **window** is the normalized [minU, minV, maxU, maxV] rectangle within the zone, measured in the supporting plane. **grime** from 0 to 1 controls how strongly cleanliness reduces that rule's count.

Generator options are allowlisted in extension/environment/presets.py. Each rule names a generator that DetailKit already implements. Options contain only scalar dimensions, small integer counts, Boolean flags, or defined enum values. Asset IDs, generator IDs, and settings names can be found in the installed starter catalogs and bundled Environment recipes.

The seed is combined with the preset ID, rule ID, and persistent zone ID. The same scene and inputs reproduce the same proposal sequence. A saved scene can retain a draft in a Blender Text datablock. Locally saved recipes live in the same per-user data root as user assets.

Set **site_limit** from 1 to 96 to cap the number of compatible sites a rule successfully fills. Enabled zones with an exact label take precedence over unlabeled fallback sites. Setting **services** to false omits connected services from AC and electrical assemblies. AC keeps its mounting brackets. Ventilation with **connect** enabled requires a guide with perpendicular connections at the hood and wall and overhead supports along longer spans.

Optional **tier** is an integer from 1 to 3. Tiered rules remain active at higher levels, run in tier order, and use their base count multiplied by the layer density. Untiered custom rules retain their previous numeric density scaling. A rule can set **around** from 0.10 to 5 metres together with an earlier **near** rule to restrict companions to nearby candidates on the same support. **group** names a shared editable prop controller for compatible rules on one approved area.

Import validates size, schema version, asset identifiers, metadata, ranges, and known generators. Unknown fields and duplicate preset IDs are rejected. Preview and generation report unresolved assets, zones, or required connections. A pack stores data only and cannot define or execute new generators.

