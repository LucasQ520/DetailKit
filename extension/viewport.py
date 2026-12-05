# SPDX-License-Identifier: GPL-3.0-or-later
"""Pointer and ray helpers for DetailKit's viewport generators."""
from bpy_extras import view3d_utils


def position(area,region,event):
    xy=(event.mouse_x-region.x,event.mouse_y-region.y)
    if not (0<=xy[0]<region.width and 0<=xy[1]<region.height):
        return None
    space=area.spaces.active
    for overlay in area.regions:
        shown=((overlay.type=='UI' and space.show_region_ui)
               or (overlay.type=='TOOLS' and space.show_region_toolbar))
        if (shown and overlay.x<=event.mouse_x<overlay.x+overlay.width
                and overlay.y<=event.mouse_y<overlay.y+overlay.height):
            return None
    return xy


def ray(region,view,xy):
    return (view3d_utils.region_2d_to_origin_3d(region,view,xy,clamp=10000.0),
            view3d_utils.region_2d_to_vector_3d(region,view,xy))
