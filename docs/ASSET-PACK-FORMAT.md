# DetailKit asset pack format v1

A .dkpack is a ZIP with a root manifest.json in UTF-8. A .zip with the same layout also works. Paths are relative to the archive root using forward slashes. Encode assets as self-contained Blender library datablocks, plus licensed PNG thumbnails and allowed texture sidecars. Preserve paths for Blender assets that use sidecars. Pack still images in the Blender file for portability.

## Manifest example

    {
      "version": 1,
      "name": "Market Props",
      "assets": [
        {
          "id": "org.example.market.basket",
          "name": "Market Basket",
          "type": "MESH",
          "description": "Open grocery basket.",
          "category": "Market",
          "tags": ["market", "basket", "storage"],
          "dimensions": [0.35, 0.23, 0.18],
          "author": "Example Artist",
          "source": "Original example model",
          "license": "CC0-1.0",
          "file": "models/market.blend",
          "datablock": "Market Basket",
          "thumbnail": "previews/basket.png",
          "rules": {
            "surface": "GROUND",
            "upright": true,
            "rotation_axes": [false, false, true],
            "stackable": false,
            "spacing": 0.04,
            "weight": 1.0,
            "scale_min": 0.9,
            "scale_max": 1.1
          },
          "variants": [
            {"name": "Blue", "materials": {"0": "Market Blue"}},
            {"name": "Wide", "datablock": "Wide Market Basket"}
          ]
        }
      ],
      "collections": [
        {
          "id": "org.example.market.shelf",
          "name": "Market Shelf",
          "type": "SET",
          "description": "Repeatable shelf sources.",
          "category": "Market",
          "author": "Example Artist",
          "source": "Market Props collection",
          "license": "See referenced assets",
          "members": [{"id": "org.example.market.basket", "weight": 1.0}],
          "defaults": {"layout": "GRID", "spacing": 0.055}
        }
      ]
    }

## Entries

Identifiers contain 1 to 96 lowercase ASCII letters, numerals, dots, underscores, and hyphens, starting with a letter or numeral. Use a namespace you control. Keep IDs stable across pack revisions. DetailKit reserves the detailkit. prefix for its bundled assets. Import rejects duplicate IDs within the archive and against installed entries.

All entries require id, name, type, description, category, author, source, and license. Description can be empty. Keep each tag within 60 characters. Dimensions, when supplied, are XYZ extents in meters.

| Type | Required content |
| --- | --- |
| MESH | file and datablock name. Use a mesh with face geometry, local +Z up, base origin, and baked modifiers and parenting. |
| GROUP | file and datablock name of a Blender collection. Model variations may reference another collection in the same file. |
| MATERIAL | file and datablock name of a Blender material. |
| DECAL | image. Optional maps fields are mask, normal, roughness_map, metallic_map, and emission_map. The Decal module assigns color-space roles. |
| SET | List under collections. Include nonempty members containing mesh or group IDs and optional numeric weights. References may resolve to the same pack or an installed library. |

Use an image for thumbnail when available. Variants have a name and may supply a sibling datablock and/or a map of zero-based material slot indices, as strings, to named materials in the same file. Groups support model variants. A mesh material variant retains the original mesh and overrides its object-linked slots. Generator and preset entries use installed DetailKit code.

### Optional rules

| Key | Units or type |
| --- | --- |
| upright, align, stackable, cluster | Boolean flags |
| rotation_axes | Three Boolean values in XYZ order |
| surface | ANY, GROUND, WALL, or CEILING |
| contact_offset | Signed meters up to magnitude 1 |
| nest, max_height, spacing | Nonnegative meters. A zero stack height uses the tool limit. |
| weight | Relative placement weight from 0 to 1000 |
| scale_min, scale_max | Unitless multipliers from .01 to 20 with min ≤ max |
| modes | Array from SURFACE, PATH, FILL, STACK, BRUSH |

Set defaults may include spacing and a layout of GRID, RANDOM, CLUSTER, EDGE, ALTERNATE, or STACK.

## Import handling

DetailKit validates the manifest version, required fields, referenced paths, content types, identifiers, collection references, and sizes before registering the archive. It extracts each regular file to a fresh staging directory and promotes the directory on successful validation. Absolute paths, traversal, device paths, links, case-conflicting entries, encrypted entries, and executable extensions are rejected. The archive limit is 512 MiB unpacked, with an 8 MiB manifest limit and at most 12,000 records. Allowlisted files are BLEND, JSON, TXT, MD, PNG, JPEG, TGA, TIFF, EXR, WEBP and BMP.

When using a community or user Blender file, DetailKit appends named datablocks with auto-execution off, rejects external Blender library references, and strips animation/drivers and OSL script nodes from newly loaded data before restoring Blender's auto-execution preference. Blender's native format parsers load geometry on demand. Direct use through the native Asset Browser follows Blender's own handling.

For redistribution, state the creator, source, and license for every model, material, thumbnail, and texture. Include attribution sidecars if a license requires them. Verify a pack in a clean library before distributing it.



## Optional Environment presets

DetailKit 0.6 can include a presets array in a version 1 pack manifest. Each item follows [Environment preset format v1](ENVIRONMENT-PRESET-FORMAT.md). A preset-only pack still declares an empty assets array. The importer validates each preset and rejects duplicate preset IDs. Built-in dependencies can be resolved from the installed starter catalog. Other required assets should be included in the pack or installed locally.
