# Submitting to extensions.blender.org

The real distribution channel for a Blender add-on. Free, and users find it
from **inside Blender** — `Edit ▸ Preferences ▸ Get Extensions`, search, one
click. That is discovery Gumroad cannot give you at any price.

Everything below is done. What is left needs your Blender ID, which only you
can log into.

---

## The files

Two zips per add-on, and they are not interchangeable:

| file | for | structure |
|---|---|---|
| `rig-doctor-1.0.0.zip` | Blender 3.3–4.1, and direct downloads | package **folder** at zip root, `bl_info` present |
| `rig-doctor-1.0.0-extension.zip` | **extensions.blender.org**, Blender 4.2+ | `blender_manifest.toml` at the **zip root**, no folder, `bl_info` stripped |

Same pair for `engine-export`.

**Submit the `-extension.zip`.** Uploading the other one is the most common
rejection: the platform opens the zip, does not find `blender_manifest.toml` at
the top level, and refuses it.

Both were rebuilt and checked by `build_extensions.py`, which validates the
manifest against the platform's rules and then opens the zip to confirm the
layout. It caught two real problems that would have bounced the submission:

- Both taglines were over the **64-character** limit (67 and 69). Shortened.
- `bl_info` had to be stripped from the extension build — the platform ignores
  it, and leaving it in shows the version twice.

Re-run any time with `python3 build_extensions.py`. It exits non-zero if
anything is wrong, so it can gate a release.

---

## Steps

1. **Blender ID** — sign in or register at https://id.blender.org.
   I cannot create accounts or enter passwords; this one is yours.

2. Go to https://extensions.blender.org/submit/ and upload the
   **`-extension.zip`**.

3. The platform reads the manifest and pre-fills name, tagline, version,
   tags and licence. Nothing to type — that is what the manifest is for.

4. **Description** — paste the README body. It already reads like a listing.

5. **Screenshots** — `docs/scan.png` and `docs/fixed.png` in the rig-doctor
   repo. Engine Export has none yet; take one of the sidebar panel with a
   couple of preflight notes showing (`Cmd+Shift+4`, then Space, then click
   the Blender window — that captures just the window, cleanly).

6. **Support URL** — the GitHub repo's Issues page:
   - https://github.com/BoraUstunisik/rig-doctor/issues
   - https://github.com/BoraUstunisik/engine-export/issues

7. Submit for review. A human moderator checks it — usually a few days. They
   mostly look for: GPL-compatible licence (ours is GPL-3.0-or-later, fine),
   no network access without declaring it (we make none), and that it does
   what the tagline says.

---

## If they ask for changes

They usually do, on a first submission, and it is not a rejection. Common ones:

- **"Add a `permissions` section"** — only needed if the add-on touches the
  network, files outside the blend, or the clipboard. Rig Doctor writes to the
  clipboard in *Copy report*, so if they flag it, add to the manifest:
  ```toml
  [permissions]
  clipboard = "Copy the findings report to the clipboard"
  ```
- **"Version bump"** — every resubmission needs a new version. Change it in
  `blender_manifest.toml` **and** in `bl_info` in `__init__.py`, then re-run
  `build_extensions.py`.
- **"Tagline reads like marketing"** — say what it does, not why it is good.
  Both current ones are already phrased that way.

---

## Why this and not Gumroad

Gumroad needs you to bring the traffic. The extensions platform *is* the
traffic — it is the list Blender itself shows. Free listing, real download
counts, real ratings, and a link back to the GitHub repo.

If you later want to charge, the normal pattern is: free on the extensions
platform, and a paid "pro" version elsewhere. Free first, always — a $1 add-on
with no users is worth less than a free one with two hundred, because the free
one is the thing an Upwork client can look up.

---

## What to say on Upwork

Once these are listed, the line in a rigging proposal is not "I can rig". It is:

> I wrote the pre-export checker I use for this — it is on Blender's extension
> platform and the source is on GitHub. If your characters are breaking on
> import, I have probably already automated finding out why.

That is a claim a client can verify in ten seconds, which is the only kind
worth making.
