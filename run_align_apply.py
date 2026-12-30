#!/usr/bin/env python3
"""
Move the mis-georeferenced sheets onto their own printed grid. Reversible.

    python run_align_apply.py            # apply derived/alignment.json
    python run_align_apply.py --revert   # put every sheet back where it was
    python run_align_apply.py --status

`derived/alignment.json` lists, per ward, the affine the first build used
(`old`) and the corrected one (`new`), with the reason and the evidence. A sheet
is moved by  UTM_old -> page -> UTM_new, so nothing is re-extracted and nothing
is fitted to OSM: the numbers come off the sheet. Set `"apply": false` on a ward
to leave it alone.

Rewrites coordinates in derived/wards/ward_XXX/ (nodes, map_text, and the
swd_drains / map_context shapefiles when present). An `align.json` marker in the
ward folder records what was applied, so running twice does nothing. The same
script then has to be followed by run_rebuild.py (shapefiles are tracked
separately, see shape_state). as_drawn/ changes only
when run_as_drawn.py is run afterwards.
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
WARDS = os.environ.get("WARDS_DIR", f"{ROOT}/derived/wards")
TABLE = f"{ROOT}/derived/alignment.json"
AFFINES = f"{ROOT}/derived/affines.json"      # kept in step with the ward folders


def mapper(src, dst):
    """UTM under affine `src` -> UTM under affine `dst`, via the page."""
    assert src["swap"] == dst["swap"]
    ke, kn = dst["ae"] / src["ae"], dst["an"] / src["an"]
    te, tn = dst["be"] - ke * src["be"], dst["bn"] - kn * src["bn"]
    return lambda e, n: (ke * e + te, kn * n + tn)


def move_json(path, f):
    if not os.path.exists(path):
        return 0
    rows = json.load(open(path))
    for r in rows:
        if r.get("east") is not None:
            e, n = f(r["east"], r["north"])
            r["east"], r["north"] = round(e, 3), round(n, 3)
    json.dump(rows, open(path, "w"), indent=1)
    return len(rows)


def move_shp(path, f):
    if not os.path.exists(path):
        return 0
    from osgeo import ogr
    ogr.UseExceptions()
    ds = ogr.Open(path, 1)
    lyr = ds.GetLayer(0)

    def walk(g):
        for i in range(g.GetGeometryCount()):
            walk(g.GetGeometryRef(i))
        if g.GetGeometryCount() == 0:
            for i in range(g.GetPointCount()):
                e, n = f(g.GetX(i), g.GetY(i))
                g.SetPoint_2D(i, e, n)
    k = 0
    for ft in lyr:
        g = ft.GetGeometryRef()
        if g is None:
            continue
        g = g.Clone()
        walk(g)
        ft.SetGeometry(g)
        lyr.SetFeature(ft)
        k += 1
    ds = None
    return k


def digest(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def shape_state(path, rec):
    """Affine a shapefile is currently in. The shapefiles are not in git: they
    may be copied in from the first extraction at the ORIGINAL positions, after the
    JSON beside them was already corrected. So each carries its own marker, tied
    to its checksum; a freshly unpacked file does not match and counts as old."""
    m = path + ".align.json"
    if os.path.exists(m):
        d = json.load(open(m))
        if d["md5"] == digest(path):
            return d["affine"]
    return rec["old"]


def main():
    table = json.load(open(TABLE))["wards"]
    aff = json.load(open(AFFINES))
    revert, status = "--revert" in sys.argv, "--status" in sys.argv
    for w, rec in sorted(table.items(), key=lambda t: int(t[0])):
        folder = f"{WARDS}/ward_{int(w):03d}"
        mark = f"{folder}/align.json"
        cur = json.load(open(mark))["affine"] if os.path.exists(mark) else rec["old"]
        want = rec["new"] if rec["apply"] and not revert else rec["old"]
        if status:
            print(f"ward {w:>3}: {'corrected' if cur != rec['old'] else 'as first built':15s} "
                  f"dE {rec['dE']:+7.1f}  dN {rec['dN']:+7.1f}  {rec['cause']}")
            continue
        aff[rec["sheet"]].update(want)
        rows = shapes = 0
        if cur != want:
            f = mapper(cur, want)
            rows = move_json(f"{folder}/nodes.json", f) + move_json(f"{folder}/map_text.json", f)
            if want == rec["old"]:
                os.remove(mark)
            else:
                json.dump({"affine": want, "dE": rec["dE"], "dN": rec["dN"],
                           "cause": rec["cause"]}, open(mark, "w"), indent=1)
        for layer in ("swd_drains", "map_context"):
            p = f"{folder}/{layer}.shp"
            if not os.path.exists(p):
                continue
            at = shape_state(p, rec)
            if at != want:
                shapes += move_shp(p, mapper(at, want))
                json.dump({"affine": want, "md5": digest(p)}, open(p + ".align.json", "w"))
        if rows or shapes:
            print(f"ward {w:>3}: {'reverted' if want == rec['old'] else 'corrected'} "
                  f"({rows} rows, {shapes} shapes)")
    if not status:
        json.dump(aff, open(AFFINES, "w"), indent=2)
        print("now run: python run_rebuild.py")


if __name__ == "__main__":
    main()
