# Rig Doctor

**Find what will break your rig in Unity or Unreal — before you export.**

A Blender add-on that scans a rigged character for the twenty or so problems
that actually cause game-engine export to fail, explains what each one will do
downstream, and fixes the safe ones with one click.

Not a mesh cleanup tool. A pre-export checklist that knows what an engine cares
about.

![A scan on a deliberately broken rig: 8 errors, 6 warnings, 3 notes](docs/scan.png)

Every finding says what it will do downstream, not just what it is. The
crosshair selects the object; the wrench applies the fix.

---

## Why

The failures are always the same handful, and you always find them after the
import, not before:

- The character arrives at 1/100th scale, because the scene unit scale was not 1.0
- The mesh renders inside-out, because scale was negative and never applied
- The deformation you approved in Blender is not the one that ships, because
  Unity silently dropped every bone influence past the fourth
- A few vertices stay behind at the origin as spikes, because they carry no weight
- Retargeting quietly fails, because a bone is called `spine 01` with a space in it

Rig Doctor finds all of those in about a second.

---

## What it checks

**Scene**
- Unit scale is not 1.0

**Transforms**
- Object rotation or scale not applied
- Negative scale

**Geometry**
- N-gons
- Loose vertices and wire edges
- Non-manifold edges
- Inconsistent (flipped) normals
- Duplicate vertices
- Zero-area faces

**UV**
- No UV map on a mesh that has faces
- More than one UV map

**Rig**
- Zero-length bones
- Bone names containing spaces or non-ASCII characters
- Default names left in the file

**Skinning**
- Vertex groups but no armature modifier
- Unweighted vertices
- More than 4 influences per vertex
- Weights that do not sum to 1
- Vertex groups with no matching bone
- Deform bones carrying no weight

Each finding is graded:

| | meaning |
|---|---|
| **ERROR** | will break, or already breaks, engine export |
| **WARN** | very likely a problem — your call |
| **INFO** | worth knowing, not necessarily wrong |

---

## What it fixes

One click, and only where the fix is unambiguous:

- Set unit scale to 1.0
- Apply rotation and scale
- Recalculate normals
- Merge duplicate vertices
- Delete loose geometry
- Normalise weights
- Limit influences to 4 and renormalise
- Remove orphan vertex groups
- Rename bones with unsafe characters

![After Fix all: 8 fixes applied, 3 findings left](docs/fixed.png)

Anything requiring judgement — n-gons, non-manifold geometry, missing UVs —
stays a report line. The tool tells you; it does not decide for you. That is
what the three remaining findings above are.

---

## Install

**Blender 4.2 and newer**
Drag `rig-doctor-1.0.0.zip` into the Blender window, or
`Edit ▸ Preferences ▸ Get Extensions ▸ Install from Disk`.

**Blender 3.3–4.1**
`Edit ▸ Preferences ▸ Add-ons ▸ Install…` and pick the zip.

Tested end to end on Blender **3.4.1** (macOS, Apple silicon) and on 5.0 headless.

The panel appears in the 3D viewport sidebar (press **N**) under the
**Rig Doctor** tab.

---

## Use

1. Open your character file
2. Press **N** in the viewport, open the **Rig Doctor** tab
3. Choose **Whole scene** or **Selected only**
4. **Scan**

Every finding shows what it is, which object it belongs to, and what it will do
in engine. The crosshair icon selects the object. The wrench applies the fix.
**Copy report** puts the whole thing on the clipboard as plain text — useful for
sending to whoever else is on the file.

---

## Headless / batch

Rig Doctor runs without the UI, so it can gate an export step or sweep a folder:

```bash
# human-readable report
blender -b character.blend -P cli.py

# machine-readable
blender -b character.blend -P cli.py -- --json

# fix everything safe and save a copy
blender -b character.blend -P cli.py -- --fix --save-as character_clean.blend
```

Exit code is **1** if any ERROR-level finding remains, **0** otherwise — so it
drops straight into a build script:

```bash
for f in characters/*.blend; do
  blender -b "$f" -P cli.py -- --json > "reports/$(basename "$f" .blend).json" || echo "FAILED: $f"
done
```

---

## Tested

```bash
python3 tests/build_broken_scene.py   # builds a deliberately broken rig
python3 tests/run_tests.py            # 33 assertions
```

The test scene contains one of every problem the tool looks for. The suite
asserts each check fires, then applies every fix and asserts the errors are
gone.

To try it by hand inside Blender, run `tests/build_inline.py` from the
Scripting workspace — it builds the same broken rig in the open scene. A scan
reports **8 errors, 6 warnings, 3 notes**; **Fix all** applies 8 fixes and
leaves 2 errors and 1 warning, which are exactly the three findings the tool
refuses to decide for you (n-gons, a missing UV map, a mesh with no armature
modifier).

---

## Adding your own check

`rig_doctor/checks.py`, one decorator:

```python
@check("my_check", "Human label", "Category", ERROR, "MESH")
def my_check(scene, objects):
    return [Issue("my_check", ERROR, "Title", "What it will do downstream",
                  object_name=obj.name, count=n, fix_id="some_fix")]
```

Register a matching entry in `fixes.FIXES` if it is fixable. The UI and the CLI
both pick it up with no further wiring.

---

## Companion

Rig Doctor finds what will break. [Engine Export](https://github.com/BoraUstunisik/engine-export)
then writes the FBX with the settings that engine actually wants.

---

## Licence

GPL-3.0-or-later, as required for Blender add-ons.

Built by [Bora Üstünışık](https://boraustunisik.github.io) — rigging artist.
