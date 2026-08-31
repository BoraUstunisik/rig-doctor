"""Build and validate Blender extension packages for extensions.blender.org.

Two zips per add-on, because they are not the same thing:

  <name>-<ver>.zip            legacy add-on for Blender 3.3–4.1.
                              Package FOLDER at the zip root, bl_info present.

  <name>-<ver>-extension.zip  extension for Blender 4.2+ and the platform.
                              blender_manifest.toml at the ZIP ROOT, no folder,
                              bl_info stripped (the platform ignores it).

Getting the root wrong is the single most common submission rejection.
"""
import os
import re
import shutil
import sys
import tempfile
import tomllib
import zipfile

# https://developer.blender.org/docs/features/extensions/tags/
ADDON_TAGS = {
    "3D View", "Add Curve", "Add Mesh", "Animation", "Bake", "Camera",
    "Compositing", "Development", "Game Engine", "Geometry Nodes",
    "Grease Pencil", "Import-Export", "Lighting", "Material", "Modeling",
    "Mesh", "Node", "Object", "Paint", "Pipeline", "Physics", "Render",
    "Rigging", "Scene", "Sculpt", "Sequencer", "System", "Text Editor",
    "Tracking", "User Interface", "UV",
}

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
MAINTAINER_RE = re.compile(r"^.+ <[^@\s]+@[^@\s]+\.[^@\s]+>$")

errors = []
warnings = []


def check(cond, msg, warn=False):
    if not cond:
        (warnings if warn else errors).append(msg)


def validate(manifest_path):
    with open(manifest_path, "rb") as f:
        m = tomllib.load(f)

    check(m.get("schema_version") == "1.0.0", "schema_version must be \"1.0.0\"")
    check(ID_RE.match(m.get("id", "")),
          f"id {m.get('id')!r} must be lowercase letters, digits and underscores, "
          "starting with a letter")
    check(SEMVER_RE.match(m.get("version", "")),
          f"version {m.get('version')!r} must be X.Y.Z")
    check(bool(m.get("name")), "name is required")

    tagline = m.get("tagline", "")
    check(bool(tagline), "tagline is required")
    check(len(tagline) <= 64, f"tagline is {len(tagline)} chars, limit is 64")
    check(not tagline.endswith("."), "tagline must not end with a full stop")
    check(tagline[:1].isupper() if tagline else False,
          "tagline should start with a capital")

    check(MAINTAINER_RE.match(m.get("maintainer", "")),
          f"maintainer {m.get('maintainer')!r} must be \"Name <email@host>\"")
    check(m.get("type") == "add-on", "type must be \"add-on\"")

    lic = m.get("license", [])
    check(isinstance(lic, list) and lic, "license must be a non-empty list")
    for l in lic:
        check(l.startswith("SPDX:"), f"license {l!r} must start with SPDX:")
    check(any("GPL" in l for l in lic),
          "Blender add-ons must be GPL-compatible", warn=True)

    tags = m.get("tags", [])
    check(isinstance(tags, list) and tags, "tags must be a non-empty list")
    for t in tags:
        check(t in ADDON_TAGS, f"tag {t!r} is not a valid add-on tag")

    check(SEMVER_RE.match(m.get("blender_version_min", "")),
          "blender_version_min must be X.Y.Z")
    check(m.get("blender_version_min", "0.0.0") >= "4.2.0",
          "blender_version_min must be at least 4.2.0 for the extensions platform")

    return m


def strip_bl_info(src):
    """Remove the bl_info dict — the extensions platform ignores it, and
    leaving it in is the classic 'why does it say version 1.0.0 twice' bug."""
    out, depth, skipping = [], 0, False
    for line in src.splitlines(keepends=True):
        if not skipping and line.lstrip().startswith("bl_info"):
            skipping = True
            depth = line.count("{") - line.count("}")
            if depth <= 0:
                skipping = False
            continue
        if skipping:
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                skipping = False
            continue
        out.append(line)
    return "".join(out).lstrip("\n")


def build(root, package, version):
    pkg_dir = os.path.join(root, package)
    manifest = os.path.join(pkg_dir, "blender_manifest.toml")
    m = validate(manifest)

    files = sorted(f for f in os.listdir(pkg_dir)
                   if f.endswith((".py", ".toml")))

    # --- legacy: folder at zip root, bl_info kept ---
    legacy = os.path.join(root, f"{package.replace('_', '-')}-{version}.zip")
    with zipfile.ZipFile(legacy, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(pkg_dir, f), f"{package}/{f}")

    # --- extension: manifest at zip root, bl_info stripped ---
    ext = os.path.join(root, f"{package.replace('_', '-')}-{version}-extension.zip")
    tmp = tempfile.mkdtemp()
    try:
        for f in files:
            src = os.path.join(pkg_dir, f)
            dst = os.path.join(tmp, f)
            if f == "__init__.py":
                text = open(src).read()
                stripped = strip_bl_info(text)
                check("bl_info" not in stripped, "bl_info survived stripping")
                open(dst, "w").write(stripped)
            else:
                shutil.copy2(src, dst)
        with zipfile.ZipFile(ext, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(os.path.join(tmp, f), f)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # --- verify the thing that actually gets rejected ---
    with zipfile.ZipFile(ext) as z:
        names = z.namelist()
    check("blender_manifest.toml" in names,
          "extension zip: blender_manifest.toml must be at the ROOT of the zip")
    check("__init__.py" in names, "extension zip: __init__.py must be at the root")
    check(not any("/" in n for n in names),
          "extension zip: must contain no folders at the top level")

    with zipfile.ZipFile(legacy) as z:
        names = z.namelist()
    check(f"{package}/blender_manifest.toml" in names,
          "legacy zip: files must live inside the package folder")

    return m, legacy, ext


def main():
    targets = [
        ("/home/claude/rig-doctor", "rig_doctor", "1.0.0"),
        ("/home/claude/engine-export", "engine_export", "1.0.0"),
    ]
    for root, pkg, ver in targets:
        print(f"\n=== {pkg} ===")
        m, legacy, ext = build(root, pkg, ver)
        print(f"  name    {m['name']}")
        print(f"  tagline {m['tagline']!r} ({len(m['tagline'])}/64)")
        print(f"  tags    {', '.join(m['tags'])}")
        print(f"  min     Blender {m['blender_version_min']}")
        print(f"  legacy    {os.path.basename(legacy)} "
              f"({os.path.getsize(legacy):,} bytes)")
        print(f"  extension {os.path.basename(ext)} "
              f"({os.path.getsize(ext):,} bytes)")

    print()
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
