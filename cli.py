"""Rig Doctor — headless runner.

    blender -b character.blend -P cli.py
    blender -b character.blend -P cli.py -- --json
    blender -b character.blend -P cli.py -- --fix --save-as fixed.blend

Exit code 1 if any ERROR-level finding remains, so it can gate a CI step or a
batch export.
"""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig_doctor import checks, fixes                      # noqa: E402
from rig_doctor.core import ERROR, WARN, INFO, sort_issues, summarise  # noqa: E402

BOLD, DIM, RED, YEL, GRN, OFF = "\033[1m", "\033[2m", "\033[31m", "\033[33m", "\033[32m", "\033[0m"
COLOR = {ERROR: RED, WARN: YEL, INFO: DIM}


def argv():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def main():
    args = argv()
    as_json = "--json" in args
    do_fix = "--fix" in args
    save_as = None
    if "--save-as" in args:
        i = args.index("--save-as")
        if i + 1 < len(args):
            save_as = args[i + 1]

    issues = sort_issues(checks.run_all(bpy.context.scene))

    if do_fix:
        for _ in range(80):
            target = next((i for i in issues if i.fixable), None)
            if not target:
                break
            fixes.apply_fix(bpy.context.scene, target)
            issues = sort_issues(checks.run_all(bpy.context.scene))
        if save_as:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(save_as))

    s = summarise(issues)

    if as_json:
        print(json.dumps({
            "file": bpy.data.filepath,
            "summary": {"error": s[ERROR], "warning": s[WARN], "info": s[INFO]},
            "issues": [i.as_dict() for i in issues],
        }, indent=2))
    else:
        name = os.path.basename(bpy.data.filepath) or "(unsaved)"
        print(f"\n{BOLD}Rig Doctor — {name}{OFF}")
        print(f"{RED}{s[ERROR]} error{OFF}  {YEL}{s[WARN]} warning{OFF}  {DIM}{s[INFO]} note{OFF}\n")
        if not issues:
            print(f"{GRN}Clean. Nothing that would break export.{OFF}\n")
        for i in issues:
            c = COLOR.get(i.severity, "")
            fix = f" {DIM}[fixable]{OFF}" if i.fixable else ""
            print(f"{c}{i.severity:<5}{OFF} {i.label()}{fix}")
            if i.detail:
                print(f"      {DIM}{i.detail}{OFF}")
        print()

    sys.exit(1 if s[ERROR] else 0)


if __name__ == "__main__":
    main()
