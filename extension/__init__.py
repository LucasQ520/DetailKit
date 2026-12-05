# SPDX-License-Identifier: GPL-3.0-or-later
from . import navigation, operators, ports, settings, ui, workflow
from .placement import model, operators as placement_ops, preview, ui as placement_ui
from .decals import library, model as decal_model, operators as decal_ops, preview as decal_preview, ui as decal_ui
from .architecture import schema as arch_schema, operators as arch_ops, ui as arch_ui

from .assets import catalog as asset_catalog, operators as asset_ops, ui as asset_ui

from .environment import model as env_model, operators as env_ops, overlay as env_overlay, ui as env_ui

MODULES = (navigation, settings, ports, operators, ui, model, preview, placement_ops, placement_ui,
           decal_model, library, decal_preview, decal_ops, decal_ui, arch_schema, arch_ops, arch_ui,
           asset_ops, asset_ui, env_model, env_ops, env_overlay, env_ui, workflow)


def register():
    asset_catalog.user_dir()
    for module in MODULES:
        module.register()


def unregister():
    for module in reversed(MODULES):
        module.unregister()
