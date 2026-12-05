# DetailKit

**Stylized Environment Toolkit for Blender**

An open-source Blender toolkit for generating architectural details, connected utilities, stylized props, decals, and contextual environment dressing.

The starter assets are designed primarily for stylized and low-poly environments. DetailKit also supports custom models that match the style of your project.

[![DetailKit cover showing a narrow Japanese service alley with mounted AC units, ducts, and cables](media/portfolio-cover.jpg)](media/SHOWCASE.md)

[**Download DetailKit 1.0.0 for Blender**](https://github.com/LucasQ520/DetailKit/releases/download/v1.0.0/detailkit-1.0.0.zip) · [Release notes and checksums](https://github.com/LucasQ520/DetailKit/releases/tag/v1.0.0)

[Feature gallery and workflow clips](media/SHOWCASE.md) · [Editable demos](demos/README.md)

## Installation

1. Download [`detailkit-1.0.0.zip`](https://github.com/LucasQ520/DetailKit/releases/download/v1.0.0/detailkit-1.0.0.zip).
2. In Blender, go to **Edit → Preferences → Get Extensions**. Open the top-right menu, choose **Install from Disk**, and select the ZIP.
3. Press **N** in the 3D Viewport and open the **DetailKit** tab.

## Quick Start

Open the [density demo](demos/DetailKit-Density-Review.blend) and choose a **Before** scene. Go to **Environment**, choose **Medium**, then use **Preview** and **Generate**. The demo already has approved surfaces and keep-clear zones. Change the density and use **Regenerate** to compare the results.

## Examples

Before → After in each pair. The base scene, camera, and lighting stay the same. Select an image to view it full size.

| Japanese alley | Industrial facility |
| --- | --- |
| [![Japanese alley, before and after DetailKit](media/examples/japanese-alley.webp)](media/examples/japanese-alley.webp) | [![Industrial facility, before and after DetailKit](media/examples/industrial-facility.webp)](media/examples/industrial-facility.webp) |

| Commercial kitchen | Warehouse |
| --- | --- |
| [![Commercial kitchen, before and after DetailKit](media/examples/commercial-kitchen.webp)](media/examples/commercial-kitchen.webp) | [![Warehouse, before and after DetailKit](media/examples/warehouse.webp)](media/examples/warehouse.webp) |

### Blender workflow

Preview approved areas, generate the details, then change density and regenerate.

![DetailKit’s Environment workflow in Blender](media/examples/environment-workflow.gif)

## Tools

| Section | What to try |
| --- | --- |
| **Library** | Browse thumbnails, filter by type or category, and choose **Place on Surface** for a prop. The starter catalog has **191 entries**, including **73 individual 3D prop models** and **60 starter decal designs**, plus generators, presets, materials, groups, and collections. |
| **Generate** | Draw an editable pipe or cable path. Enable port snapping to connect compatible endpoints. Choose an architectural component to place a fixture, duct, drain, or other detail. |
| **Arrange** | Select a support and choose **Fill a Surface**. Use **Cluster** for groups or **Paint Objects** to brush assets into the viewport. Arrange also supports placement, stacking, and repetition along a path. |
| **Decals** | Choose an image, then click a mesh to project it. You can also paint decals or create a text sign. |
| **Environment** | Choose a preset, approve floors, walls, or shelves with **Use Selected**, and mark the spaces to keep clear. Preview and generate at Low, Medium, or High density. |

## Custom assets

In **Library → Manage Library**, register a selected object, a selection, or an Outliner collection. **Import Model to Library** accepts `.blend`, OBJ, GLB, and glTF. You can also bring objects in through Blender’s Asset Browser and register them in DetailKit.

Use **Edit Entry** to set categories, compatible tools, surfaces, orientation, and scale. Save reusable groups or weighted collections for Arrange and Clutter Brush. To use an entry in Environment, select **Copy Asset ID** in its asset information and reference the ID in a [custom preset](docs/ENVIRONMENT-PRESET-FORMAT.md). Use **Export My Assets as a Pack** to back up or move a library.

Personal libraries are stored outside the extension. If you are moving from v0.9.5, upgrade in place or export your library before removing that version.

## Supported Blender versions

| Blender | Verified platform |
| --- | --- |
| **4.5.17 LTS** | Windows x64 |
| **5.3.0** | Windows x64 |

The extension declares Blender 4.5.0 as its minimum version. The versions and platform above were tested. macOS and Linux remain unverified.

## Known limitations

Custom imports are stored as static snapshots. Environment dresses approved areas of an existing scene and needs guides for site-specific utility routes. Crowded or fragmented surfaces can receive fewer details. Custom Environment presets are configured in JSON.

## Licensing

The extension code is [GPL-3.0-or-later](LICENSE). Original starter models, materials, and decal artwork are [CC0-1.0](LICENSING.md). Your imported assets retain their original terms.

## Contributing

See [CONTRIBUTING](CONTRIBUTING.md) for issue reports, local builds, and asset attribution requirements. Changes in this release are listed in the [changelog](CHANGELOG.md).
