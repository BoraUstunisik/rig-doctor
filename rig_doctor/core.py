"""Rig Doctor — shared types and the check registry.

Kept free of UI code so the same checks run inside Blender's UI and from
the headless CLI.
"""

ERROR = "ERROR"    # will break, or already breaks, engine export
WARN = "WARN"      # very likely a problem, judgement call
INFO = "INFO"      # worth knowing, not necessarily wrong

SEVERITY_ORDER = {ERROR: 0, WARN: 1, INFO: 2}

# Populated by @check decorators in checks.py
CHECKS = []


class Issue:
    """One finding, always tied to a specific object where possible."""

    __slots__ = ("check_id", "severity", "title", "detail", "object_name",
                 "count", "fix_id", "payload")

    def __init__(self, check_id, severity, title, detail="", object_name=None,
                 count=None, fix_id=None, payload=None):
        self.check_id = check_id
        self.severity = severity
        self.title = title
        self.detail = detail
        self.object_name = object_name
        self.count = count
        self.fix_id = fix_id
        self.payload = payload or {}

    @property
    def fixable(self):
        return self.fix_id is not None

    def label(self):
        n = f" ({self.count})" if self.count is not None else ""
        where = f" — {self.object_name}" if self.object_name else ""
        return f"{self.title}{n}{where}"

    def as_dict(self):
        return {
            "check": self.check_id,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "object": self.object_name,
            "count": self.count,
            "fixable": self.fixable,
            "fix": self.fix_id,
        }

    def __repr__(self):
        return f"<{self.severity} {self.check_id}: {self.label()}>"


def check(check_id, label, category, severity, target="ALL"):
    """Register a diagnostic.

    target: 'MESH', 'ARMATURE', 'SCENE' or 'ALL' — decides what gets passed in.
    """
    def deco(fn):
        CHECKS.append({
            "id": check_id,
            "label": label,
            "category": category,
            "severity": severity,
            "target": target,
            "fn": fn,
        })
        return fn
    return deco


def sort_issues(issues):
    return sorted(issues, key=lambda i: (SEVERITY_ORDER.get(i.severity, 9),
                                         i.check_id,
                                         i.object_name or ""))


def summarise(issues):
    out = {ERROR: 0, WARN: 0, INFO: 0}
    for i in issues:
        out[i.severity] = out.get(i.severity, 0) + 1
    return out
