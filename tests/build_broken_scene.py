"""Builds a deliberately broken rigged character so every check has something
to find. Run with: python3 tests/build_broken_scene.py
"""
import os
import sys

import bpy
import bmesh
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

OUT = os.path.join(HERE, "broken.blend")


def wipe():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def build():
    wipe()
    scene = bpy.context.scene

    # 1. bad unit scale
    scene.unit_settings.scale_length = 0.01

    # --- armature with problems -------------------------------------------
    arm_data = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", arm_data)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")

    eb = arm_data.edit_bones
    root = eb.new("root")
    root.head, root.tail = Vector((0, 0, 0)), Vector((0, 0, 1))

    spine = eb.new("spine 01")            # 2. space in bone name
    spine.head, spine.tail = Vector((0, 0, 1)), Vector((0, 0, 2))
    spine.parent = root

    arm_l = eb.new("arm_L")
    arm_l.head, arm_l.tail = Vector((0, 0, 2)), Vector((1, 0, 2))
    arm_l.parent = spine

    dead = eb.new("zero_len")             # 3. zero-length bone
    dead.head = Vector((0, 0, 2))
    dead.tail = Vector((0, 0, 2.0000001))
    dead.parent = spine

    unused = eb.new("never_weighted")     # 4. deform bone with no weights
    unused.head, unused.tail = Vector((0, 1, 2)), Vector((0, 1, 3))
    unused.parent = spine

    fifth = eb.new("extra_bone")          # used only to push past 4 influences
    fifth.head, fifth.tail = Vector((0, -1, 2)), Vector((0, -1, 3))
    fifth.parent = spine

    bpy.ops.object.mode_set(mode="OBJECT")

    # 5. unapplied scale on the armature
    arm.scale = (1.0, 1.0, 2.0)

    # --- mesh with problems -----------------------------------------------
    mesh = bpy.data.meshes.new("Cube")    # 6. default name
    obj = bpy.data.objects.new("Cube", mesh)
    scene.collection.objects.link(obj)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)

    # 7. an n-gon: dissolve an edge to make a 5+ sided face
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:2], cuts=1, use_grid_fill=False)

    # 8. loose vertex and wire edge
    v1 = bm.verts.new(Vector((5, 5, 5)))
    v2 = bm.verts.new(Vector((5, 5, 6)))
    v3 = bm.verts.new(Vector((6, 5, 6)))
    bm.edges.new((v2, v3))

    # 9. duplicate vertex sitting exactly on an existing one
    bm.verts.ensure_lookup_table()
    src = bm.verts[0]
    bm.verts.new(src.co.copy())

    bm.to_mesh(mesh)
    bm.free()

    # 10. no UV map at all  (we simply never create one)

    # 11. unapplied non-uniform scale + negative on Z
    obj.scale = (1.0, 2.0, -1.0)

    # --- skinning problems -------------------------------------------------
    for name in ("root", "spine 01", "arm_L", "ghost_bone"):
        obj.vertex_groups.new(name=name)   # 12. 'ghost_bone' is orphan

    vg_root = obj.vertex_groups["root"]
    vg_spine = obj.vertex_groups["spine 01"]
    vg_arm = obj.vertex_groups["arm_L"]

    verts = list(range(len(mesh.vertices)))
    # weight most verts, but leave the last three unweighted  (13)
    for i in verts[:-3]:
        vg_root.add([i], 0.4, "REPLACE")
        vg_spine.add([i], 0.3, "REPLACE")   # 14. sums to 0.7, not 1.0

    # 15. give a handful of verts five influences
    #     ('never_weighted' is deliberately left out so it stays unused)
    extra1 = obj.vertex_groups.new(name="zero_len")
    extra2 = obj.vertex_groups.new(name="extra_bone")
    for i in verts[:4]:
        vg_arm.add([i], 0.1, "REPLACE")
        extra1.add([i], 0.1, "REPLACE")
        extra2.add([i], 0.1, "REPLACE")

    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm

    # a second mesh that is weighted but has no armature modifier  (16)
    m2 = bpy.data.meshes.new("orphan_mesh")
    o2 = bpy.data.objects.new("orphan_mesh", m2)
    scene.collection.objects.link(o2)
    bm2 = bmesh.new()
    bmesh.ops.create_cube(bm2, size=1.0)
    bm2.to_mesh(m2)
    bm2.free()
    g = o2.vertex_groups.new(name="root")
    g.add(list(range(len(m2.vertices))), 1.0, "REPLACE")
    m2.uv_layers.new(name="UVMap")
    m2.uv_layers.new(name="UVMap.001")      # 17. two UV maps

    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    build()
