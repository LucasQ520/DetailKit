# Contributing to DetailKit

## Report a bug or request a feature

Use the appropriate issue template. Include the Blender version, operating system, DetailKit version, and steps to reproduce. For scene-specific issues, attach a minimal Blender file you have permission to share. Describe the artist workflow and expected result for a feature request.

## Build locally

From the repository root, use Blender’s extension CLI:

```sh
blender --offline-mode --factory-startup --command extension build --source-dir extension --output-dir dist
```

On Windows, you can also run `tools/build.ps1 -Blender <path to Blender>`. Install the resulting ZIP in Blender and check the affected workflow in the viewport. Mention which version and platform you tested.

## Code and assets

Keep changes focused and describe how you verified them. The [code license](LICENSE) applies to source contributions. For assets, include the creator, source, license, and any required attribution. Only submit assets that DetailKit can redistribute under their stated terms. See [asset licensing](LICENSING.md) before including models, images, fonts, or textures.
