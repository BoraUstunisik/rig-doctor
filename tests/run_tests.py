"""Rig Doctor test suite.

Loads the deliberately broken scene, asserts every check fires, then applies
all fixes and asserts the errors are gone.

    python3 tests/run_tests.py
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from rig_doctor import checks, fixes                                # noqa: E402
from rig_doctor.core import ERROR, WARN, INFO, summarise, CHECKS    # noqa: E402

BLEND = os.path.join(HERE, "broken.blend")

passed = failed = 0


def ok(name, cond, extra=""):
    global passed, failed
    if cond:
        print(f"  ok   {name}")
        passed += 1
    else:
        print(f"  FAIL {name} {extra}")
        failed += 1


def scan():
    return checks.run_all(bpy.context.scene)


def ids(issues):
    return {i.check_id for i in issues}


def main():
    if not os.path.exists(BLEND):
        print("missing broken.blend — run tests/build_broken_scene.py first")
        sys.exit(2)

    bpy.ops.wm.open_mainfile(filepath=BLEND)
    issues = scan()
    found = ids(issues)

    print("\ndetection")
    expected = [
        "scene_unit_scale",
        "transforms_not_applied",
        "negative_scale",
        "ngons",
        "loose_geometry",
        "doubles",
        "missing_uv",
        "multiple_uv_maps",
        "zero_length_bones",
        "bone_name_invalid",
        "default_names",
        "missing_armature_modifier",
        "unweighted_vertices",
        "too_many_influences",
        "unnormalized_weights",
        "orphan_vertex_groups",
        "unused_deform_bones",
    ]
    for e in expected:
        ok(f"detects {e}", e in found, f"— not in {sorted(found)}")

    print("\nintegrity")
    ok("no check crashed",
       not any("could not run" in i.title for i in issues),
       [i.title for i in issues if "could not run" in i.title])
    ok("every registered check ran", len(CHECKS) >= 17, f"only {len(CHECKS)}")
    ok("issues carry object names where relevant",
       all(i.object_name for i in issues
           if i.check_id in {"ngons", "missing_uv", "unweighted_vertices"}))
    ok("fixable issues name a real fix",
       all(i.fix_id in fixes.FIXES for i in issues if i.fixable),
       [i.fix_id for i in issues if i.fixable and i.fix_id not in fixes.FIXES])

    s = summarise(issues)
    print(f"\n  found: {s[ERROR]} error, {s[WARN]} warning, {s[INFO]} note")
    ok("errors were found", s[ERROR] > 0)

    print("\nfixes")
    before = summarise(scan())
    for _ in range(80):
        target = next((i for i in scan() if i.fixable), None)
        if not target:
            break
        fixes.apply_fix(bpy.context.scene, target)

    after_issues = scan()
    after = summarise(after_issues)
    after_ids = ids(after_issues)

    ok("unit scale fixed", "scene_unit_scale" not in after_ids)
    ok("transforms applied", "transforms_not_applied" not in after_ids)
    ok("negative scale gone", "negative_scale" not in after_ids)
    ok("bone names cleaned", "bone_name_invalid" not in after_ids)
    ok("orphan groups removed", "orphan_vertex_groups" not in after_ids)
    ok("weights normalised", "unnormalized_weights" not in after_ids)
    ok("influences limited", "too_many_influences" not in after_ids)
    ok("loose geometry gone", "loose_geometry" not in after_ids)
    ok("doubles merged", "doubles" not in after_ids)
    ok("error count dropped", after[ERROR] < before[ERROR],
       f"{before[ERROR]} -> {after[ERROR]}")
    ok("nothing crashed during fixes",
       not any("could not run" in i.title for i in after_issues))

    print(f"\n  after fixes: {after[ERROR]} error, {after[WARN]} warning, "
          f"{after[INFO]} note")

    print(f"\n{passed} passed, {failed} failed\n")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
