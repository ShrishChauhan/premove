"""Convert simplified diagram JSON into Excalidraw files.

Usage: `python tools/excalidraw_convert.py <src_dir> <out_dir>`.
"""

import json
import os
import random
import sys
import time

FONT_FAMILY = 1  # Virgil, supported by all Excalidraw versions
LINE_H = 1.25
NOW = int(time.time() * 1000)


def text_size(text, fs):
    """Estimate the width and height of text at font size `fs`."""
    lines = text.split("\n")
    w = max(len(l) for l in lines) * fs * 0.55
    h = len(lines) * fs * LINE_H
    return w, h


def base(e):
    """Return the Excalidraw fields that every element shares."""
    return {
        "id": e["id"],
        "type": e["type"],
        "x": e["x"],
        "y": e["y"],
        "width": e.get("width", 0),
        "height": e.get("height", 0),
        "angle": 0,
        "strokeColor": e.get("strokeColor", "#1e1e1e"),
        "backgroundColor": e.get("backgroundColor", "transparent"),
        "fillStyle": e.get("fillStyle", "solid"),
        "strokeWidth": e.get("strokeWidth", 2),
        "strokeStyle": e.get("strokeStyle", "solid"),
        "roughness": e.get("roughness", 1),
        "opacity": e.get("opacity", 100),
        "groupIds": [],
        "frameId": None,
        "roundness": e.get("roundness"),
        "seed": random.randint(1, 2**31 - 1),
        "version": 1,
        "versionNonce": random.randint(1, 2**31 - 1),
        "isDeleted": False,
        "boundElements": [],
        "updated": NOW,
        "link": None,
        "locked": False,
    }


def text_el(tid, text, fs, x, y, color, container=None, align="left", valign="top"):
    """Return an Excalidraw text element, sized to its text."""
    w, h = text_size(text, fs)
    el = base({"id": tid, "type": "text", "x": x, "y": y, "strokeColor": color})
    el.update(
        {
            "width": w,
            "height": h,
            "text": text,
            "originalText": text,
            "fontSize": fs,
            "fontFamily": FONT_FAMILY,
            "textAlign": align,
            "verticalAlign": valign,
            "containerId": container,
            "autoResize": True,
            "lineHeight": LINE_H,
            "backgroundColor": "transparent",
            "roundness": None,
        }
    )
    return el


def convert(src):
    """Convert a list of simplified elements into an Excalidraw document."""
    out = []
    for e in src:
        t = e["type"]
        if t in ("cameraUpdate", "delete", "restoreCheckpoint"):
            continue
        if t == "text":
            out.append(
                text_el(
                    e["id"],
                    e["text"],
                    e.get("fontSize", 20),
                    e["x"],
                    e["y"],
                    e.get("strokeColor", "#1e1e1e"),
                )
            )
            continue
        el = base(e)
        label = e.get("label")
        if t == "arrow":
            pts = e["points"]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            el.update(
                {
                    "width": max(xs) - min(xs),
                    "height": max(ys) - min(ys),
                    "points": pts,
                    "lastCommittedPoint": None,
                    "startBinding": None,
                    "endBinding": None,
                    "startArrowhead": e.get("startArrowhead"),
                    "endArrowhead": e.get("endArrowhead", "arrow"),
                    "roundness": {"type": 2} if len(pts) == 2 else None,
                    "elbowed": False,
                    "backgroundColor": "transparent",
                }
            )
            out.append(el)
            if label:
                fs = label.get("fontSize", 16)
                # place label at midpoint of the middle segment
                mid = len(pts) // 2
                p0 = pts[mid - 1] if mid > 0 else pts[0]
                p1 = pts[mid]
                mx = e["x"] + (p0[0] + p1[0]) / 2
                my = e["y"] + (p0[1] + p1[1]) / 2
                w, h = text_size(label["text"], fs)
                tid = e["id"] + "_lbl"
                out.append(
                    text_el(
                        tid,
                        label["text"],
                        fs,
                        mx - w / 2,
                        my - h / 2,
                        e.get("strokeColor", "#1e1e1e"),
                        container=e["id"],
                        align="center",
                        valign="middle",
                    )
                )
                el["boundElements"] = [{"type": "text", "id": tid}]
            continue
        # rectangle / ellipse / diamond
        out.append(el)
        if label:
            fs = label.get("fontSize", 20)
            w, h = text_size(label["text"], fs)
            # diamonds and ellipses only fit text in their inner area
            inner = 0.5 if t == "diamond" else (0.7 if t == "ellipse" else 1.0)
            pad = 20
            if h + pad > el["height"] * inner:
                el["height"] = (h + pad) / inner
            if w + pad > el["width"] * inner:
                el["width"] = (w + pad) / inner
            tid = e["id"] + "_lbl"
            tx = el["x"] + (el["width"] - w) / 2
            ty = el["y"] + (el["height"] - h) / 2
            out.append(
                text_el(
                    tid,
                    label["text"],
                    fs,
                    tx,
                    ty,
                    "#1e1e1e",
                    container=e["id"],
                    align="center",
                    valign="middle",
                )
            )
            el["boundElements"] = [{"type": "text", "id": tid}]
    return {
        "type": "excalidraw",
        "version": 2,
        "source": "https://excalidraw.com",
        "elements": out,
        "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
        "files": {},
    }


if __name__ == "__main__":
    random.seed(42)
    src_dir, out_dir = sys.argv[1], sys.argv[2]
    names = {
        "d1": "01-user-journey",
        "d2": "02-daily-session",
        "d3": "03-hidden-plan-loop",
        "d4": "04-system-architecture",
        "d4b": "04b-scaling-capacity-failures",
        "d5": "05-measurement-system",
        "d6": "06-monetization-roadmap",
        "d7": "07-capacity-governor",
    }
    os.makedirs(out_dir, exist_ok=True)
    for key, name in names.items():
        with open(os.path.join(src_dir, key + ".json")) as f:
            src = json.load(f)
        doc = convert(src)
        ids = [el["id"] for el in doc["elements"]]
        assert len(ids) == len(set(ids)), f"duplicate ids in {key}"
        with open(os.path.join(out_dir, name + ".excalidraw"), "w") as f:
            json.dump(doc, f, indent=1)
        print(name, len(doc["elements"]), "elements")
