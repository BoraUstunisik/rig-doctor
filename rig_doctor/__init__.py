"""Rig Doctor — find what will break your rig in Unity or Unreal, before export."""

bl_info = {
    "name": "Rig Doctor",
    "author": "Bora Üstünışık",
    "version": (1, 0, 0),
    "blender": (3, 3, 0),
    "location": "3D View > Sidebar (N) > Rig Doctor",
    "description": "Scans rigged characters for the problems that break game-engine export.",
    "category": "Rigging",
}

import bpy

from . import core, checks, fixes
from .core import ERROR, WARN, INFO, sort_issues, summarise

# Scan results live here between operator calls.
_RESULTS = []

SEV_ICON = {ERROR: "ERROR", WARN: "INFO", INFO: "DOT"}


# --------------------------------------------------------------------------
# properties
# --------------------------------------------------------------------------

class RIGDOCTOR_Props(bpy.types.PropertyGroup):
    scope: bpy.props.EnumProperty(
        name="Scope",
        items=[
            ("SCENE", "Whole scene", "Check every object in the scene"),
            ("SELECTED", "Selected only", "Check only the selected objects"),
        ],
        default="SCENE",
    )
    show_info: bpy.props.BoolProperty(
        name="Show notes",
        description="Include INFO-level findings, not just errors and warnings",
        default=True,
    )


# --------------------------------------------------------------------------
# operators
# --------------------------------------------------------------------------

class RIGDOCTOR_OT_scan(bpy.types.Operator):
    bl_idname = "rigdoctor.scan"
    bl_label = "Scan"
    bl_description = "Run every diagnostic and list what would break on export"

    def execute(self, context):
        global _RESULTS
        props = context.scene.rig_doctor
        objs = (list(context.selected_objects)
                if props.scope == "SELECTED" else list(context.scene.objects))
        if not objs:
            self.report({"WARNING"}, "Nothing to scan")
            _RESULTS = []
            return {"CANCELLED"}
        _RESULTS = sort_issues(checks.run_all(context.scene, objs))
        s = summarise(_RESULTS)
        if not _RESULTS:
            self.report({"INFO"}, "Clean — nothing found")
        else:
            self.report({"INFO"},
                        f"{s[ERROR]} error, {s[WARN]} warning, {s[INFO]} note")
        return {"FINISHED"}


class RIGDOCTOR_OT_fix(bpy.types.Operator):
    bl_idname = "rigdoctor.fix"
    bl_label = "Fix"
    bl_description = "Apply the safe fix for this finding"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty()

    def execute(self, context):
        if not (0 <= self.index < len(_RESULTS)):
            return {"CANCELLED"}
        issue = _RESULTS[self.index]
        msg = fixes.apply_fix(context.scene, issue)
        self.report({"INFO"}, str(msg))
        bpy.ops.rigdoctor.scan()
        return {"FINISHED"}


class RIGDOCTOR_OT_fix_all(bpy.types.Operator):
    bl_idname = "rigdoctor.fix_all"
    bl_label = "Fix all safe issues"
    bl_description = "Apply every available fix, then rescan"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        done = 0
        # re-scan between fixes because indices shift
        for _ in range(50):
            target = next((i for i in _RESULTS if i.fixable), None)
            if not target:
                break
            fixes.apply_fix(context.scene, target)
            done += 1
            bpy.ops.rigdoctor.scan()
        self.report({"INFO"}, f"Applied {done} fix(es)")
        return {"FINISHED"}


class RIGDOCTOR_OT_select(bpy.types.Operator):
    bl_idname = "rigdoctor.select"
    bl_label = "Select object"
    bl_description = "Select the object this finding belongs to"

    name: bpy.props.StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.name)
        if not obj:
            return {"CANCELLED"}
        for o in context.view_layer.objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


class RIGDOCTOR_OT_copy_report(bpy.types.Operator):
    bl_idname = "rigdoctor.copy_report"
    bl_label = "Copy report"
    bl_description = "Copy the findings to the clipboard as plain text"

    def execute(self, context):
        lines = [f"Rig Doctor — {len(_RESULTS)} finding(s)", ""]
        for i in _RESULTS:
            lines.append(f"[{i.severity}] {i.label()}")
            if i.detail:
                lines.append(f"    {i.detail}")
        context.window_manager.clipboard = "\n".join(lines)
        self.report({"INFO"}, "Report copied")
        return {"FINISHED"}


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------

class RIGDOCTOR_PT_panel(bpy.types.Panel):
    bl_label = "Rig Doctor"
    bl_idname = "RIGDOCTOR_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rig Doctor"

    def draw(self, context):
        layout = self.layout
        props = context.scene.rig_doctor

        row = layout.row()
        row.prop(props, "scope", expand=True)

        row = layout.row(align=True)
        row.scale_y = 1.4
        row.operator("rigdoctor.scan", icon="VIEWZOOM")

        if not _RESULTS:
            layout.label(text="No findings yet — run a scan.", icon="INFO")
            return

        s = summarise(_RESULTS)
        box = layout.box()
        r = box.row(align=True)
        r.label(text=f"{s[ERROR]} error", icon="ERROR")
        r.label(text=f"{s[WARN]} warning", icon="INFO")
        r.label(text=f"{s[INFO]} note", icon="DOT")

        row = layout.row(align=True)
        row.prop(props, "show_info", toggle=True)
        row.operator("rigdoctor.copy_report", text="", icon="COPYDOWN")
        if any(i.fixable for i in _RESULTS):
            row.operator("rigdoctor.fix_all", text="", icon="CHECKMARK")

        for idx, issue in enumerate(_RESULTS):
            if issue.severity == INFO and not props.show_info:
                continue
            box = layout.box()
            head = box.row(align=True)
            head.label(text=issue.label(), icon=SEV_ICON.get(issue.severity, "DOT"))
            if issue.object_name:
                op = head.operator("rigdoctor.select", text="", icon="RESTRICT_SELECT_OFF")
                op.name = issue.object_name
            if issue.fixable:
                op = head.operator("rigdoctor.fix", text="", icon="TOOL_SETTINGS")
                op.index = idx
            if issue.detail:
                col = box.column(align=True)
                col.scale_y = 0.75
                for line in _wrap(issue.detail, 44):
                    col.label(text=line)


def _wrap(text, width):
    words, line, out = text.split(), "", []
    for w in words:
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        out.append(line)
    return out


# --------------------------------------------------------------------------

CLASSES = (
    RIGDOCTOR_Props,
    RIGDOCTOR_OT_scan,
    RIGDOCTOR_OT_fix,
    RIGDOCTOR_OT_fix_all,
    RIGDOCTOR_OT_select,
    RIGDOCTOR_OT_copy_report,
    RIGDOCTOR_PT_panel,
)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.rig_doctor = bpy.props.PointerProperty(type=RIGDOCTOR_Props)


def unregister():
    del bpy.types.Scene.rig_doctor
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
