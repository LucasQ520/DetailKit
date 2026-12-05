# SPDX-License-Identifier: GPL-3.0-or-later
from array import array
from hashlib import sha256
from pathlib import Path

import bpy

MAPS = (
    ("image", "sRGB"), ("mask", "Non-Color"), ("normal", "Non-Color"),
    ("roughness_map", "Non-Color"), ("metallic_map", "Non-Color"), ("emission_map", "sRGB"),
)


def available(image):
    if not image:
        return False
    if image.packed_file or image.source == 'GENERATED' or image.is_dirty:
        return image.size[0] > 0
    if image.source != 'FILE':
        return False
    filepath = bpy.path.abspath(image.filepath, library=image.library)
    return bool(filepath and Path(filepath).is_file() and image.size[0] > 0)


def validate(texture):
    if not available(texture.image):
        raise ValueError("Base color image is missing or unreadable. Relink or replace it in Decal Library.")
    missing = [key.replace('_', ' ') for key, _ in MAPS[1:] if getattr(texture, key) and not available(getattr(texture,key))]
    if missing:
        raise ValueError("Missing decal maps: " + ", ".join(missing) + ". Relink or clear them in Material Maps.")


def role_image(image, space):
    if image is None or image.colorspace_settings.name == space:
        return image
    current = next((item for item in bpy.data.images
                    if item.get("detailkit_color_source") == image.name_full
                    and item.colorspace_settings.name == space and available(item)), None)
    if current:
        return current
    name = f"{image.name} [{space}]"
    if image.source == 'GENERATED' or image.is_dirty:
        width,height=image.size
        pixels=array('f',[0.0])*len(image.pixels)
        image.pixels.foreach_get(pixels)
        other=bpy.data.images.new(name,width=width,height=height,alpha=image.channels==4,float_buffer=image.is_float)
        other.colorspace_settings.name=space
        other.alpha_mode=image.alpha_mode
        other.pixels.foreach_set(pixels)
        other.update()
        other.pack()
    else:
        other=image.copy()
        other.name=name
        other.colorspace_settings.name=space
    other["detailkit_color_source"]=image.name_full
    return other


def _nodes(material):
    material.use_nodes = True
    tree = material.node_tree
    return tree.nodes, tree.links, tree.nodes.get("Principled BSDF")


def solid(color, role):
    key = role + repr(tuple(color))
    found = next((mat for mat in bpy.data.materials if mat.get("detailkit_sign_color") == key), None)
    if found:
        return found
    mat = bpy.data.materials.new("DetailKit Sign · " + role)
    mat["detailkit_sign_color"] = key
    mat.diffuse_color = (*color, 1)
    _, _, shader = _nodes(mat)
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = .66
    return mat


def build(texture):
    validate(texture)
    key_values = [getattr(texture, kind).name_full if getattr(texture, kind) else "" for kind, _ in MAPS]
    key_values.extend((tuple(texture.tint), texture.opacity, texture.roughness, texture.metallic,
                       texture.normal_strength, texture.emission))
    key = sha256(repr(key_values).encode()).hexdigest()
    found = next((mat for mat in bpy.data.materials if mat.get("detailkit_decal_shader") == key), None)
    if found:
        return found
    mat = bpy.data.materials.new("DetailKit Decal · " + texture.image.name)
    mat["detailkit_decal_shader"] = key
    mat.surface_render_method = 'DITHERED'
    mat.diffuse_color = (*texture.tint, texture.opacity)
    nodes, links, shader = _nodes(mat)
    shader.location = (540, 260)
    nodes.get("Material Output").location = (850, 260)
    uv = nodes.new('ShaderNodeTexCoord')
    uv.location = (-950, 300)
    images = {}
    for row, (name, space) in enumerate(MAPS):
        image = getattr(texture, name)
        if not image:
            continue
        node = nodes.new('ShaderNodeTexImage')
        node.image = role_image(image, space)
        node.label = name.replace('_', ' ').title()
        node.location = (-685, 265 - row*275)
        node.extension = 'CLIP'
        links.new(uv.outputs['UV'], node.inputs['Vector'])
        images[name] = node.outputs
    color = nodes.new('ShaderNodeMixRGB')
    color.blend_type = 'MULTIPLY'
    color.location = (-100, 325)
    color.inputs[0].default_value = 1
    color.inputs[2].default_value = (*texture.tint, 1)
    links.new(images['image']['Color'], color.inputs[1])
    links.new(color.outputs[0], shader.inputs['Base Color'])

    def multiply(socket, value, label, y):
        node = nodes.new('ShaderNodeMath')
        node.operation = 'MULTIPLY'
        node.use_clamp = True
        node.label = label
        node.location = (140, y)
        links.new(socket, node.inputs[0])
        if hasattr(value, "is_output"):
            links.new(value, node.inputs[1])
        else:
            node.inputs[1].default_value = value
        return node.outputs[0]

    def luminance(socket, y):
        node = nodes.new('ShaderNodeRGBToBW')
        node.location = (-390, y)
        links.new(socket, node.inputs[0])
        return node.outputs[0]

    alpha = images['image']['Alpha']
    if 'mask' in images:
        alpha = multiply(alpha, luminance(images['mask']['Color'], -45), "Image alpha × mask", 100)
    links.new(multiply(alpha, texture.opacity, "Opacity", -85), shader.inputs['Alpha'])
    shader.inputs['Roughness'].default_value = texture.roughness
    if 'roughness_map' in images:
        roughness = luminance(images['roughness_map']['Color'], -540)
        links.new(multiply(roughness, texture.roughness, "Roughness", -530), shader.inputs['Roughness'])
    shader.inputs['Metallic'].default_value = texture.metallic
    if 'metallic_map' in images:
        links.new(luminance(images['metallic_map']['Color'], -840), shader.inputs['Metallic'])
    if 'normal' in images:
        normal = nodes.new('ShaderNodeNormalMap')
        normal.location = (125, -335)
        normal.uv_map = "Decal UV"
        normal.inputs['Strength'].default_value = texture.normal_strength
        links.new(images['normal']['Color'], normal.inputs['Color'])
        links.new(normal.outputs['Normal'], shader.inputs['Normal'])
    if 'emission_map' in images:
        links.new(images['emission_map']['Color'], shader.inputs['Emission Color'])
    else:
        links.new(color.outputs[0], shader.inputs['Emission Color'])
    shader.inputs['Emission Strength'].default_value = texture.emission
    return mat
