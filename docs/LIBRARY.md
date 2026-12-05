# DetailKit Asset Library

DetailKit v0.5.0 includes 73 original props, one native multi-object group, eight reusable materials, six source collections, nine decals, 41 generator entries, and two generator presets. The add-on works offline immediately after installation. Blender 5.3.0 is the minimum supported version.

## Install and populate a scene

Install dist/detailkit-0.5.0.zip from Blender Preferences → Get Extensions → Install from Disk. Enable DetailKit. In the 3D Viewport, press N and open DetailKit → Library → Browse Assets.

1. Search by name, description, or keyword. Category and Tags accept text. The Type and Show menus filter the grid, and the Page field steps through results.
2. Click the name below a thumbnail. The asset details include size, origin, license, and author. Where available, use the Variant menu.
3. Choose an action and click Apply or press Enter. **Place at 3D Cursor** works in an empty scene. **Place in Scene** starts a live surface preview. Click to place, press Enter to keep the placements, or Esc to leave the viewport operation.
4. To use a collection of assets at once, select an Asset Collection from the type filter. To build a temporary selection, enable Select Multiple and click the individual asset names. Keep Existing Sources adds to the current Library source list.
5. Click the star next to Action to toggle the favorite on Apply. Enable Only Update Favorite to save the favorite independently. Recent Assets updates when you use a library action.

| Workflow | What to do |
| --- | --- |
| Smart Fill | Select a shelf or countertop mesh. Browse, choose a prop or Warehouse Shelves, and apply Add to Smart Fill. Open Clutter → Smart Fill. Capture selected faces for precise limits or use upward faces in Object Mode. Preview or Generate. |
| Smart Stack | Set the 3D Cursor above a clear floor or counter and deselect the support mesh for cursor-based stacking. Browse for Porcelain Dinner Plate or Stoneware Cereal Bowl. Choose Add to Smart Stack. Open Clutter → Smart Stack, set the count and stagger, then Preview or Generate. |
| Clutter Brush | Choose Street Clutter or individual compatible props. Apply Add to Clutter Brush to enter interactive painting. Drag on a floor surface, press Enter to apply, or Esc to discard the stroke. |
| Path Placement | Create and select a Poly or Bézier curve. Choose a compatible prop and Add to Path Placement. Open Placement → Path Placement. Capture the curve if needed, set distance or count, Preview, then Generate. |
| Architectural components | Filter for Generators. Select a component and use Create Component or Place on Surface. Route components also provide Draw Path. Their native editing tools are in Generators. |
| Pipes and cables | Search for Mounted Service Pipe or Hanging Cable Trio. Use Load Preset to fill the generator settings, or Draw Path to pick editable route points. |
| Decals | Search for Oil Runoff or Control Panel 04. Choose Place Decal or Paint Decals. Project over a mesh and commit using the existing Decal workflow. |
| Materials | Select editable meshes and filter for Materials. Apply a material to the current slot. Where a slot exists, the override belongs to the object and keeps the shared mesh. |

**Use Library Placement Rules** in the placement panels reads rules captured on each source when chosen. Turn it off to use the tool's controls. Leaving it on respects compatible tools, orientation, surface bands, contact offsets, weight, scale bands, minimum gap, and stack limits. **Preferred Surface** uses the upward, vertical, or downward contact normal. **Prefer Brush Clusters** weights the asset toward each dab's center. Stack pitch is a minimum lift for identical assets, with evaluated geometry determining available contact. Use the existing layout, collision, spacing, density, and rotation controls to refine results.

## Use your own assets

- **Register Scene Asset** saves a baked snapshot of the active object, selection as a group, or active Outliner collection. DetailKit packs readable still-image textures on the copies and renders a thumbnail. Existing scene geometry and source files retain their authored data.
- **Import Model to Library** accepts Blender, OBJ, GLB and glTF. Supply a Blender object or collection name, or leave it blank when the file has exactly one compatible marked asset. Static snapshots preserve evaluated surfaces and material assignments. If an image is unavailable, Blender shows a missing image slot.
- From Browse Assets, use **Edit Library Entry** to rename a user entry, change its category or placement rules, regenerate its thumbnail, or remove its listing. Changes apply to sources chosen afterward. Saved placement groups retain their own source references.
- Use **Add to a Collection** from Browse Assets to create a weighted set from single or multi-selection. Choose **Save Editable Copy** on a starter collection to use its members as a starting point. Manage membership, spacing, and Smart Fill layout with **Create or Edit Asset Collection**.
- **Export My Assets as a Pack** creates a local .dkpack file. **Import Local Asset Pack** validates and registers one from disk.
- **Clean Unused Library Sources** removes off-scene cache objects with zero users. Removing a listing retains its files for existing projects, native library use, and manual recovery.

User manifests, models, thumbnails, and presets live under the Blender user configuration directory in detailkit/library. The release copies data from the earlier extension-managed location on upgrade when the new library is empty. Set DETAILKIT_LIBRARY_DIR before launching Blender to use a different location. Keep a single writer for shared storage. In the browser, open Asset Information and choose Copy Asset ID to reference a user asset in an Environment recipe.

## Native Blender Asset Browser

Use **Register Native Asset Library** and choose the starter or personal library. Select that library in Blender's Asset Browser. Starter meshes, the packing group, and reusable materials have catalog assignments. Objects and collections with rendered previews retain them. Use Blender's import method picker for Link, Append, or Append (Reuse Data), as appropriate for the asset type. Blender can save the registration through its normal preferences workflow. Registration is optional. [Blender Asset Browser manual](https://docs.blender.org/manual/en/latest/editors/asset_browser.html)

## Demo

See the [Maintenance Workshop recordings](../media/SHOWCASE.md) for browsing, registering, and placing assets. Open its Before scene in [Density Review](../demos/DetailKit-Density-Review.blend) to try the tools.

## Current boundaries

- The Library uses a paged dialog. Placement sets support multi-selection across pages. A single-asset action can use a named variant.
- Static object groups use native collection instances at the cursor. Placement planners use a flattened mesh for contact, shared-data output, and preview. User registration captures evaluated surface geometry.
- Stacking and surface alignment use geometry, normals, and rules. The browser supports static assets and geometric placement. Rigid-body simulation, automatic scene semantics, per-vertex leaf deformation, and standing-book simulation are outside this milestone.
- Duplicate pack IDs are rejected. A pack collection may reference installed starter IDs. Removing a listing retains its native files. Fonts, videos, animated textures, external Blender library dependencies, and third-party generator code are outside the pack workflow.

