"""Windows UI Automation tree as cheap text context.

Reading button/menu text directly is far cheaper than sending a
screenshot every step, which matters on free API tiers. All Windows-only
imports are guarded so this module imports cleanly anywhere.
"""

from __future__ import annotations

import sys

MAX_ELEMENTS = 120
MAX_CHARS = 6000


def get_uia_context() -> str:
    """Return a compact text list of visible UI elements, or ''."""
    if sys.platform != "win32":
        return ""
    try:
        import uiautomation as auto
    except Exception:
        return ""

    lines = []
    try:
        root = auto.GetForegroundControl()
        if root is None:
            root = auto.GetRootControl()
        # Never describe Moon Dive's own window to the model.
        if "moon dive" in (root.Name or "").lower():
            return ""
        window_name = (root.Name or "").strip()
        if window_name:
            lines.append(f"Foreground window: {window_name}")

        count = [0]

        def walk(control, depth):
            if count[0] >= MAX_ELEMENTS or depth > 6:
                return
            try:
                name = (control.Name or "").strip()
                ctype = control.ControlTypeName or ""
                rect = control.BoundingRectangle
                if name and rect.width() > 0 and rect.height() > 0:
                    cx = rect.left + rect.width() // 2
                    cy = rect.top + rect.height() // 2
                    lines.append(f"- {ctype}: \"{name[:80]}\" at ({cx},{cy})")
                    count[0] += 1
                for child in control.GetChildren():
                    walk(child, depth + 1)
                    if count[0] >= MAX_ELEMENTS:
                        return
            except Exception:
                return

        walk(root, 0)
    except Exception:
        return ""

    text = "\n".join(lines)
    return text[:MAX_CHARS]
