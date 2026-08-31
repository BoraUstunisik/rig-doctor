"""Rig Doctor — the fixes.

Only things that are safe to do without asking a second question. Anything
destructive or judgement-based stays a report line, not a button.
"""
import re

import bpy

from .checks import BAD_NAME_CHARS, MAX_INFLUENCES, DOUBLES_DIST, _armature_of


def _select_only(obj):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


# --------------------------------------------------------------------------

def set_unit_scale(scene, issue):
    scene.unit_settings.scale_length = 1.0
    return "Unit scale set to 1.0"


def apply_transforms(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj:
        return "object not found"
    _select_only(obj)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return f"Applied rotation and scale on {obj.name}"


def recalc_normals(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    _select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return f"Recalculated normals on {obj.name}"


def remove_doubles(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    before = len(obj.data.vertices)
    _select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=DOUBLES_DIST)
    bpy.ops.object.mode_set(mode="OBJECT")
    after = len(obj.data.vertices)
    return f"Merged {before - after} vertices on {obj.name}"


def delete_loose(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    _select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return f"Deleted loose geometry on {obj.name}"


def normalize_weights(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    _select_only(obj)
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return f"Normalised weights on {obj.name}"


def limit_influences(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    _select_only(obj)
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(limit=MAX_INFLUENCES)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return f"Limited to {MAX_INFLUENCES} influences and renormalised on {obj.name}"


def remove_orphan_groups(scene, issue):
    obj = bpy.data.objects.get(issue.object_name)
    if not obj or obj.type != "MESH":
        return "object not found"
    arm = _armature_of(obj)
    if not arm:
        return "no armature modifier"
    bones = {b.name for b in arm.data.bones}
    removed = 0
    for g in [g for g in obj.vertex_groups if g.name not in bones]:
        obj.vertex_groups.remove(g)
        removed += 1
    return f"Removed {removed} orphan vertex group(s) from {obj.name}"


def clean_bone_names(scene, issue):
    arm_name = issue.payload.get("armature") or issue.object_name
    arm = bpy.data.objects.get(arm_name)
    if not arm or arm.type != "ARMATURE":
        return "armature not found"
    renamed = []
    for b in arm.data.bones:
        new = BAD_NAME_CHARS.sub("_", b.name)
        if new != b.name:
            renamed.append((b.name, new))
    # rename via edit_bones so vertex groups follow
    for old, new in renamed:
        bone = arm.data.bones.get(old)
        if bone:
            bone.name = new
    return f"Renamed {len(renamed)} bone(s) on {arm.name}"


FIXES = {
    "set_unit_scale": set_unit_scale,
    "apply_transforms": apply_transforms,
    "recalc_normals": recalc_normals,
    "remove_doubles": remove_doubles,
    "delete_loose": delete_loose,
    "normalize_weights": normalize_weights,
    "limit_influences": limit_influences,
    "remove_orphan_groups": remove_orphan_groups,
    "clean_bone_names": clean_bone_names,
}


def apply_fix(scene, issue):
    fn = FIXES.get(issue.fix_id)
    if not fn:
        return f"no fix registered for {issue.fix_id}"
    mode = getattr(bpy.context.object, "mode", "OBJECT") if bpy.context.object else "OBJECT"
    try:
        if mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    return fn(scene, issue)
