"""Independent layout comparator shared by diagnostic and native QC callers.

The caller supplies a trusted control mapping; browser output cannot select it.
This validates scoped measurements, not full accessibility or runtime isolation.
"""
import logging
import math
import re

logger=logging.getLogger(__name__)


def layout_controls(spec):
    """Validate the same bounded control identities as the Chromium runner."""
    try:
        if (type(spec) is not dict or type(spec.get("inputs")) is not list
                or not 1<=len(spec["inputs"])<=32
                or type(spec.get("outputs")) is not list or len(spec["outputs"])>32
                or any(type(row) is not dict or "id" not in row for row in spec["inputs"])):
            raise ValueError("Invalid trusted layout mapping")
        interactive=[r["id"] for r in spec["inputs"]]+[spec.get("button")]
        ids=interactive+spec["outputs"]
        if (any(type(i) is not str or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,79}",i)
                for i in ids) or len(set(ids))!=len(ids)):
            raise ValueError("Invalid or duplicate control identity")
        return interactive,ids
    except Exception:
        logger.exception("Layout mapping refused")
        raise


def compare_layout(rows, spec):
    """Recompute scoped layout findings from raw browser observations."""
    try:
        if type(rows) is not list or len(rows)!=2:
            raise ValueError("Both browser layout viewports required")
        interactive,ids=layout_controls(spec)

        def number(value):
            # JSON booleans are not geometry measurements.
            return type(value) in (int,float) and math.isfinite(value)

        for row,(width,mobile) in zip(rows,((360,True),(1280,False))):
            viewport={"width":width,"height":800,"mobile":mobile,"deviceScaleFactor":1}
            if (type(row) is not dict or set(row)!={"viewport","geometry","names",
                    "focus","findings","status"} or row["viewport"]!=viewport):
                raise ValueError("Layout report identity mismatch")
            g=row["geometry"]
            if (type(g) is not dict or set(g)!={"width","innerWidth","scrollWidth",
                    "visualWidth","rows"} or not all(number(g[k]) and g[k]>0
                    for k in ("width","innerWidth","scrollWidth","visualWidth"))
                    or type(g["rows"]) is not list or len(g["rows"])!=len(ids)):
                raise ValueError("Missing or malformed geometry")
            findings=[]
            if (abs(g["innerWidth"]-width)>2 or g["width"]>width+2
                    or g["width"]<width-(2 if mobile else 24)
                    or abs(g["visualWidth"]-g["width"])>2):
                findings.append({"code":"viewport-width-mismatch"})
            if g["scrollWidth"]>g["width"]+1:
                findings.append({"code":"horizontal-overflow"})
            for control,cell in zip(ids,g["rows"]):
                if (type(cell) is not dict or set(cell)!={"id","left","right",
                        "width","height","visible"} or cell["id"]!=control
                        or type(cell["visible"]) is not bool or not all(number(cell[k])
                        for k in ("left","right","width","height"))):
                    raise ValueError("Foreign or malformed control geometry")
                if not cell["visible"] or cell["width"]<=0 or cell["height"]<=0:
                    findings.append({"id":control,"code":"invisible-control"})
                elif cell["left"]< -1 or cell["right"]>g["width"]+1:
                    findings.append({"id":control,"code":"control-outside-width"})
            names,focus=row["names"],row["focus"]
            if (type(names) is not dict or set(names)!=set(interactive)
                    or type(focus) is not list or len(focus)>min(64,len(interactive)*3+6)
                    or any(type(v) is not str for v in focus)):
                raise ValueError("Missing accessibility or keyboard evidence")
            for control in interactive:
                ax=names[control]
                if (type(ax) is not dict or set(ax)!={"name","role"}
                        or type(ax["name"]) is not str or len(ax["name"])>200
                        or type(ax["role"]) is not str or len(ax["role"])>80):
                    raise ValueError("Malformed accessibility evidence")
                if not ax["name"].strip():
                    findings.append({"id":control,"code":"missing-accessible-name"})
                if control not in focus:
                    findings.append({"id":control,"code":"not-keyboard-reached"})
            if row["findings"]!=findings or row["status"]!=("failed" if findings else "passed"):
                raise ValueError("Layout findings or verdict disagree with measurements")
        return {"schema":"penny.browser-layout-comparison/v1","viewports":rows,
                "status":"passed" if all(r["status"]=="passed" for r in rows) else "failed",
                "full_accessibility_verified":False,"product_accepted":False}
    except Exception:
        logger.exception("Independent layout comparison refused")
        raise

