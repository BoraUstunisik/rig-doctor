"""Rig Doctor — the diagnostics.

Every check answers one question a game engine will ask later, and answers it
before the export rather than after. Each returns a list of Issue.
"""
import re
import math

import bpy
import bmesh
from mathutils import Vector

from .core import Issue, check, CHECKS, ERROR, WARN, INFO

EPS = 1e-4
MAX_INFLUENCES = 4          # Unity's default skin weight limit
DOUBLES_DIST = 1e-5
DEFAULT_NAME_RE = re.compile(
    r"^(Cube|Sphere|Cylinder|Cone|Torus|Plane|Circle|Icosphere|Suzanne|"
    r"Armature|Bone|Empty|Material|Mesh)(\.\d+)?$", re.IGNORECASE)
BAD_NAME_CHARS = re.compile(r"[^A-Za-z0-9_.\-]")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _mesh_objects(objects):
    return [o for o in objects if o.type == "MESH"]


def _armatures(objects):
    return [o for o in objects if o.type == "ARMATURE"]


def _eval_bmesh(obj):
    """A bmesh of the object's *unmodified* mesh — cheap and predictable."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    return bm


def _armature_of(obj):
    for m in obj.modifiers:
        if m.type == "ARMATURE" and m.object:
            return m.object
    return None


def _deform_bone_names(arm_obj):
    return {b.name for b in arm_obj.data.bones if b.use_deform}


# --------------------------------------------------------------------------
# scene level
# --------------------------------------------------------------------------

@check("scene_unit_scale", "Scene unit scale is not 1.0", "Scene", ERROR, "SCENE")
def scene_unit_scale(scene, objects):
    s = scene.unit_settings.scale_length
    if abs(s - 1.0) > EPS:
        return [Issue(
            "scene_unit_scale", ERROR,
            "Scene unit scale is not 1.0",
            f"Unit scale is {s:g}. This is the single most common reason a "
            f"character arrives in Unity at the wrong size. Set it to 1.0 and "
            f"scale the objects instead.",
            fix_id="set_unit_scale",
        )]
    return []


# --------------------------------------------------------------------------
# transforms
# --------------------------------------------------------------------------

@check("transforms_not_applied", "Object transform not applied", "Transforms", ERROR)
def transforms_not_applied(scene, objects):
    issues = []
    for o in objects:
        if o.type not in {"MESH", "ARMATURE"}:
            continue
        scale_off = any(abs(v - 1.0) > 1e-3 for v in o.scale)
        rot_off = any(abs(v) > 1e-3 for v in o.rotation_euler)
        if scale_off or rot_off:
            bits = []
            if scale_off:
                bits.append(f"scale {tuple(round(v, 3) for v in o.scale)}")
            if rot_off:
                bits.append("rotation is non-zero")
            issues.append(Issue(
                "transforms_not_applied", ERROR,
                "Transform not applied",
                "; ".join(bits) + ". Unapplied scale and rotation are baked "
                "into the FBX differently by every engine. Apply them.",
                object_name=o.name, fix_id="apply_transforms",
            ))
    return issues


@check("negative_scale", "Negative scale", "Transforms", ERROR)
def negative_scale(scene, objects):
    issues = []
    for o in objects:
        if o.type != "MESH":
            continue
        if any(v < 0 for v in o.scale):
            issues.append(Issue(
                "negative_scale", ERROR,
                "Negative scale",
                f"Scale {tuple(round(v, 3) for v in o.scale)}. Mirrored objects "
                f"export with inverted normals and render inside-out in engine.",
                object_name=o.name, fix_id="apply_transforms",
            ))
    return issues


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

@check("ngons", "N-gons", "Geometry", WARN, "MESH")
def ngons(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        n = sum(1 for p in o.data.polygons if len(p.vertices) > 4)
        if n:
            issues.append(Issue(
                "ngons", WARN, "N-gons",
                f"{n} face(s) with more than 4 vertices. They triangulate "
                f"unpredictably and deform badly around joints.",
                object_name=o.name, count=n,
            ))
    return issues


@check("loose_geometry", "Loose vertices or edges", "Geometry", WARN, "MESH")
def loose_geometry(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        bm = _eval_bmesh(o)
        loose_v = sum(1 for v in bm.verts if not v.link_edges)
        loose_e = sum(1 for e in bm.edges if not e.link_faces)
        bm.free()
        total = loose_v + loose_e
        if total:
            issues.append(Issue(
                "loose_geometry", WARN, "Loose geometry",
                f"{loose_v} stray vertex/vertices and {loose_e} wire edge(s). "
                f"They survive export, carry no weights, and show up as "
                f"artefacts or broken bounds.",
                object_name=o.name, count=total, fix_id="delete_loose",
            ))
    return issues


@check("non_manifold", "Non-manifold geometry", "Geometry", WARN, "MESH")
def non_manifold(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        bm = _eval_bmesh(o)
        n = sum(1 for e in bm.edges if not e.is_manifold)
        bm.free()
        if n:
            issues.append(Issue(
                "non_manifold", WARN, "Non-manifold edges",
                f"{n} edge(s) shared by more or fewer than two faces. "
                f"Breaks normals, shading and anything that needs a closed surface.",
                object_name=o.name, count=n,
            ))
    return issues


@check("flipped_normals", "Inconsistent normals", "Geometry", WARN, "MESH")
def flipped_normals(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        bm = _eval_bmesh(o)
        # An edge between two faces whose winding disagrees is a flip.
        bad = 0
        for e in bm.edges:
            if len(e.link_faces) == 2:
                f1, f2 = e.link_faces
                if f1.normal.dot(f2.normal) < -0.999:
                    bad += 1
        bm.free()
        if bad:
            issues.append(Issue(
                "flipped_normals", WARN, "Possible flipped normals",
                f"{bad} edge pair(s) with opposing face normals. Faces will "
                f"disappear at certain angles in engine.",
                object_name=o.name, count=bad, fix_id="recalc_normals",
            ))
    return issues


@check("doubles", "Duplicate vertices", "Geometry", WARN, "MESH")
def doubles(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        seen = {}
        dupes = 0
        for v in o.data.vertices:
            key = (round(v.co.x, 5), round(v.co.y, 5), round(v.co.z, 5))
            if key in seen:
                dupes += 1
            else:
                seen[key] = True
        if dupes:
            issues.append(Issue(
                "doubles", WARN, "Duplicate vertices",
                f"{dupes} vertex/vertices sit on top of another. They split "
                f"the mesh at deformation time and create visible seams.",
                object_name=o.name, count=dupes, fix_id="remove_doubles",
            ))
    return issues


@check("zero_area_faces", "Zero-area faces", "Geometry", WARN, "MESH")
def zero_area_faces(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        n = sum(1 for p in o.data.polygons if p.area < 1e-9)
        if n:
            issues.append(Issue(
                "zero_area_faces", WARN, "Degenerate faces",
                f"{n} face(s) with effectively no area. Engines drop them and "
                f"some exporters produce NaN normals from them.",
                object_name=o.name, count=n,
            ))
    return issues


# --------------------------------------------------------------------------
# UVs
# --------------------------------------------------------------------------

@check("missing_uv", "No UV map", "UV", ERROR, "MESH")
def missing_uv(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        if len(o.data.polygons) and not len(o.data.uv_layers):
            issues.append(Issue(
                "missing_uv", ERROR, "No UV map",
                "The mesh has faces but no UV layer. It cannot be textured "
                "in engine, and lightmapping will fail.",
                object_name=o.name,
            ))
    return issues


@check("multiple_uv_maps", "More than one UV map", "UV", INFO, "MESH")
def multiple_uv_maps(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        n = len(o.data.uv_layers)
        if n > 1:
            names = ", ".join(l.name for l in o.data.uv_layers)
            issues.append(Issue(
                "multiple_uv_maps", INFO, "Multiple UV maps",
                f"{n} UV layers ({names}). Fine if deliberate — but the engine "
                f"takes the first one, and it is usually not the one you meant.",
                object_name=o.name, count=n,
            ))
    return issues


# --------------------------------------------------------------------------
# armature
# --------------------------------------------------------------------------

@check("zero_length_bones", "Zero-length bones", "Rig", ERROR, "ARMATURE")
def zero_length_bones(scene, objects):
    issues = []
    for a in _armatures(objects):
        bad = [b.name for b in a.data.bones
               if (b.tail_local - b.head_local).length < 1e-5]
        if bad:
            issues.append(Issue(
                "zero_length_bones", ERROR, "Zero-length bones",
                f"{', '.join(bad[:6])}{'…' if len(bad) > 6 else ''}. "
                f"Blender discards these on export and the hierarchy below them "
                f"detaches.",
                object_name=a.name, count=len(bad),
            ))
    return issues


@check("bone_name_invalid", "Bone names with unsafe characters", "Rig", ERROR, "ARMATURE")
def bone_name_invalid(scene, objects):
    issues = []
    for a in _armatures(objects):
        bad = [b.name for b in a.data.bones if BAD_NAME_CHARS.search(b.name)]
        if bad:
            issues.append(Issue(
                "bone_name_invalid", ERROR, "Unsafe bone names",
                f"{', '.join(repr(n) for n in bad[:5])}"
                f"{'…' if len(bad) > 5 else ''}. Spaces and non-ASCII characters "
                f"get mangled by the FBX exporter and silently break retargeting.",
                object_name=a.name, count=len(bad), fix_id="clean_bone_names",
                payload={"armature": a.name},
            ))
    return issues


@check("default_names", "Default object names", "Naming", INFO)
def default_names(scene, objects):
    bad = [o.name for o in objects if DEFAULT_NAME_RE.match(o.name)]
    if bad:
        return [Issue(
            "default_names", INFO, "Default names left in the file",
            f"{', '.join(bad[:8])}{'…' if len(bad) > 8 else ''}. Not an error, "
            f"but whoever opens this next has to guess what everything is.",
            count=len(bad),
        )]
    return []


# --------------------------------------------------------------------------
# skinning
# --------------------------------------------------------------------------

@check("missing_armature_modifier", "Skinned mesh without armature modifier",
       "Skinning", ERROR, "MESH")
def missing_armature_modifier(scene, objects):
    issues = []
    arms = _armatures(objects)
    arm_names = {a.name for a in arms}
    for o in _mesh_objects(objects):
        has_groups = bool(o.vertex_groups)
        mod = _armature_of(o)
        if has_groups and mod is None:
            # only complain if the groups actually look like bone names
            if arms and any(g.name in _deform_bone_names(a)
                            for a in arms for g in o.vertex_groups):
                issues.append(Issue(
                    "missing_armature_modifier", ERROR,
                    "Vertex groups but no armature modifier",
                    "The mesh is weighted but nothing drives it. It will export "
                    "as a static mesh.",
                    object_name=o.name,
                ))
    return issues


@check("unweighted_vertices", "Unweighted vertices", "Skinning", ERROR, "MESH")
def unweighted_vertices(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        arm = _armature_of(o)
        if not arm or not o.vertex_groups:
            continue
        deform = _deform_bone_names(arm)
        idx_ok = {g.index for g in o.vertex_groups if g.name in deform}
        if not idx_ok:
            continue
        bad = 0
        for v in o.data.vertices:
            total = sum(g.weight for g in v.groups if g.group in idx_ok)
            if total <= 1e-6:
                bad += 1
        if bad:
            issues.append(Issue(
                "unweighted_vertices", ERROR, "Unweighted vertices",
                f"{bad} vertex/vertices carry no deform weight. They stay behind "
                f"at the origin when the rig moves — the classic stretched-spike "
                f"artefact.",
                object_name=o.name, count=bad,
            ))
    return issues


@check("too_many_influences", "Too many bone influences", "Skinning", WARN, "MESH")
def too_many_influences(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        arm = _armature_of(o)
        if not arm or not o.vertex_groups:
            continue
        deform = _deform_bone_names(arm)
        idx_ok = {g.index for g in o.vertex_groups if g.name in deform}
        worst = 0
        bad = 0
        for v in o.data.vertices:
            n = sum(1 for g in v.groups if g.group in idx_ok and g.weight > 1e-5)
            if n > MAX_INFLUENCES:
                bad += 1
                worst = max(worst, n)
        if bad:
            issues.append(Issue(
                "too_many_influences", WARN,
                f"More than {MAX_INFLUENCES} influences per vertex",
                f"{bad} vertex/vertices, worst case {worst}. Unity drops the "
                f"extras at import by default, so the deformation you approve in "
                f"Blender is not the one that ships.",
                object_name=o.name, count=bad, fix_id="limit_influences",
            ))
    return issues


@check("unnormalized_weights", "Weights do not sum to 1", "Skinning", WARN, "MESH")
def unnormalized_weights(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        arm = _armature_of(o)
        if not arm or not o.vertex_groups:
            continue
        deform = _deform_bone_names(arm)
        idx_ok = {g.index for g in o.vertex_groups if g.name in deform}
        bad = 0
        for v in o.data.vertices:
            total = sum(g.weight for g in v.groups if g.group in idx_ok)
            if total > 1e-6 and abs(total - 1.0) > 1e-3:
                bad += 1
        if bad:
            issues.append(Issue(
                "unnormalized_weights", WARN, "Weights do not sum to 1",
                f"{bad} vertex/vertices. Engines renormalise silently, which "
                f"means the deformation shifts between Blender and runtime.",
                object_name=o.name, count=bad, fix_id="normalize_weights",
            ))
    return issues


@check("orphan_vertex_groups", "Vertex groups with no matching bone",
       "Skinning", WARN, "MESH")
def orphan_vertex_groups(scene, objects):
    issues = []
    for o in _mesh_objects(objects):
        arm = _armature_of(o)
        if not arm or not o.vertex_groups:
            continue
        bones = {b.name for b in arm.data.bones}
        orphan = [g.name for g in o.vertex_groups if g.name not in bones]
        if orphan:
            issues.append(Issue(
                "orphan_vertex_groups", WARN, "Orphan vertex groups",
                f"{', '.join(orphan[:6])}{'…' if len(orphan) > 6 else ''}. "
                f"Left over from a renamed or deleted bone. They inflate the "
                f"export and confuse retargeting.",
                object_name=o.name, count=len(orphan),
                fix_id="remove_orphan_groups",
            ))
    return issues


@check("unused_deform_bones", "Deform bones with no weights", "Skinning", INFO, "ARMATURE")
def unused_deform_bones(scene, objects):
    issues = []
    for a in _armatures(objects):
        deform = _deform_bone_names(a)
        if not deform:
            continue
        used = set()
        for o in _mesh_objects(objects):
            if _armature_of(o) is not a:
                continue
            idx_to_name = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                for g in v.groups:
                    if g.weight > 1e-5:
                        n = idx_to_name.get(g.group)
                        if n:
                            used.add(n)
        unused = sorted(deform - used)
        if unused:
            issues.append(Issue(
                "unused_deform_bones", INFO, "Deform bones carrying no weight",
                f"{', '.join(unused[:8])}{'…' if len(unused) > 8 else ''}. "
                f"Either they should not be deform bones, or something is not "
                f"skinned yet.",
                object_name=a.name, count=len(unused),
            ))
    return issues


# --------------------------------------------------------------------------
# runner
# --------------------------------------------------------------------------

def run_all(scene=None, objects=None, enabled=None):
    """Run every registered check. `enabled` is an optional set of check ids."""
    scene = scene or bpy.context.scene
    if objects is None:
        objects = list(scene.objects)
    issues = []
    for c in CHECKS:
        if enabled is not None and c["id"] not in enabled:
            continue
        try:
            issues.extend(c["fn"](scene, objects) or [])
        except Exception as exc:                      # never let one check kill the run
            issues.append(Issue(
                c["id"], INFO, f"Check '{c['id']}' could not run",
                f"{type(exc).__name__}: {exc}",
            ))
    return issues
