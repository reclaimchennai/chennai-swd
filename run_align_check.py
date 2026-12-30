#!/usr/bin/env python3
"""
Per-ward alignment audit, first build vs corrected, against four references.

  osm     as-drawn drains and the sheet's own carriageway edges vs OSM roads
  seam    km of street edge a sheet and its neighbours both draw, coinciding within 2 m
  points  GCC portal complaint points (2021-23), geocoded
  names   a complaint's street name vs the same name lettered on the sheet;
          and OSM street names vs the lettering

None of these is used to compute a correction (that comes off the printed grid,
see run_align_apply.py), so all of them are free to disagree.

    SHEETS_SRC=<first-extraction derived/wards with .shp> POINTS=<swd_links_points.geojson> \\
        python run_align_check.py          # -> derived/alignment_check.json / .csv

Shapefiles in SHEETS_SRC must be the ORIGINAL release ones; the correction is
applied in memory. No complaint text or address is written out, only counts and
distances.
"""
import csv
import difflib
import json
import multiprocessing as mp
import os
import re

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import MultiPoint

from run_align_apply import mapper
from swdlib.align import (TF, Field, NOT_CARRIAGEWAY, densify, osm_roads,
                          sheet_lines, solve_shift)

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("SHEETS_SRC", f"{ROOT}/derived/wards")
POINTS = os.environ.get("POINTS")
OSM = f"{ROOT}/derived/osm/roads.json"
TABLE = json.load(open(f"{ROOT}/derived/alignment.json"))["wards"]
WARDS = sorted(int(d[-3:]) for d in os.listdir(SRC) if d.startswith("ward_"))

ABBR = {"st": "street", "str": "street", "rd": "road", "ave": "avenue", "ngr": "nagar",
        "ist": "1st", "iind": "2nd", "iiird": "3rd", "ii": "2nd", "iii": "3rd", "first": "1st",
        "second": "2nd", "third": "3rd", "ln": "lane", "extn": "extension"}
KIND = {"street", "road", "avenue", "lane", "salai"}


def norm(s):
    t = [ABBR.get(x, x) for x in re.sub(r"[^a-z0-9 ]", " ", s.lower()).split()]
    return " ".join(t) if len(t) >= 2 and t[-1] in KIND else None


def same(a, b):
    # digits must match exactly: "2nd street" is not "3rd street"
    return (re.findall(r"\d+", a) == re.findall(r"\d+", b)
            and difflib.SequenceMatcher(None, a, b).ratio() >= .88)


def shifted(P, w):
    if str(w) not in TABLE or not len(P):
        return P
    f = mapper(TABLE[str(w)]["old"], TABLE[str(w)]["new"])
    return np.c_[f(P[:, 0], P[:, 1])]


def med(x):
    return round(float(np.median(x)), 1) if len(x) else None


def init():
    global R, NAMED, PTS, PNAME
    R = osm_roads(OSM)
    NAMED = {}
    for e in json.load(open(OSM))["elements"]:
        n = norm(e.get("tags", {}).get("name", "")) if "geometry" in e else None
        if n and e["tags"]["highway"] not in NOT_CARRIAGEWAY:
            x, y = TF.transform([p["lon"] for p in e["geometry"]], [p["lat"] for p in e["geometry"]])
            NAMED.setdefault(n, []).append(densify(np.c_[x, y], 5))
    NAMED = {k: np.vstack(v) for k, v in NAMED.items()}
    F = json.load(open(POINTS))["features"]
    PTS = np.array([TF.transform(*f["geometry"]["coordinates"]) for f in F])
    PNAME = [[n for n in map(norm, f["properties"]["LOC"].split(",")) if n] for f in F]


def load(w):
    return w, sheet_lines(w, "map_context", "road", SRC, 4), sheet_lines(w, "swd_drains", "drain", SRC, 4)


def labels(w):
    """Street names as lettered, at first-build positions."""
    p = f"{SRC}/ward_{w:03d}/map_text.json"
    out = [(norm(r["text"]), r["east"], r["north"]) for r in json.load(open(p))
           if r["role"] == "road_name" and r["conf"] >= .5] if os.path.exists(p) else []
    return [r for r in out if r[0]]


def audit(job):
    w, road, drain, others = job
    t = TABLE.get(str(w))
    # "after" for a candidate is what the shift WOULD do; it has not been applied
    r = {"ward": w, "status": "sound" if not t else "corrected" if t["apply"] else "candidate",
         "corrected": bool(t)}
    if r["corrected"]:
        r["dE"], r["dN"] = TABLE[str(w)]["dE"], TABLE[str(w)]["dN"]
    hull = MultiPoint(shifted(drain, w)[::3]).convex_hull.buffer(30)
    lab = labels(w)
    L0 = np.array([l[1:] for l in lab]) if lab else np.zeros((0, 2))
    inside = shapely.contains_xy(hull, PTS)
    for tag, f in (("before", lambda P: P), ("after", lambda P: shifted(P, w))):
        D, C, L = f(drain), f(road), f(L0)
        F = Field(R, np.vstack([D, C]) if len(C) else D)
        d = F(D)
        r[f"osm_drain_med_{tag}"] = med(d)
        r[f"osm_drain_p80_{tag}"] = round(float(np.percentile(d, 80)), 1)
        if len(C):
            r[f"osm_road_med_{tag}"] = med(F(C))
            s = solve_shift(F, C)
            r[f"osm_shift_{tag}"] = [s["dx"], s["dy"]] if s["margin"] > 1.08 else None
        if len(C) and len(others):
            # km of this sheet's street edge that a neighbouring sheet also draws (within 2 m)
            r[f"seam_km_{tag}"] = round(float((cKDTree(others).query(C, distance_upper_bound=2)[0] < 2).sum()) * 4 / 1000, 1)
        P = PTS[inside]
        r["n_points"] = int(inside.sum())
        if len(P):
            dd = cKDTree(D).query(P)[0]
            r[f"pt_to_drain_med_{tag}"], r[f"pt_to_drain_p80_{tag}"] = med(dd), round(float(np.percentile(dd, 80)), 1)
            v2p = cKDTree(P).query(D)[0]
            r[f"drain_to_pt_med_{tag}"], r[f"drain_to_pt_p80_{tag}"] = med(v2p), round(float(np.percentile(v2p, 80)), 1)
            r[f"_pd_{tag}"] = dd.tolist()
        # names: nearest same-name pair within the ward
        nd = []
        for i in np.where(inside)[0]:
            q = [np.hypot(*(L[j] - PTS[i])) for j, l in enumerate(lab) for n in PNAME[i] if same(n, l[0])]
            if q:
                nd.append(min(q))
        r["n_pt_names"] = len(nd); r[f"pt_name_med_{tag}"] = med(nd); r[f"_nd_{tag}"] = [float(x) for x in nd]
        od = []
        for j, l in enumerate(lab):
            if l[0] in NAMED:
                q = np.hypot(*(NAMED[l[0]] - L[j]).T).min()
                if q < 1000:
                    od.append(q)
        r["n_osm_names"] = len(od); r[f"osm_name_med_{tag}"] = med(od)
    # placebo: could the points have seen an error this size on a sound sheet?
    if inside.sum() and not r["corrected"]:
        rng = np.random.default_rng(w); T = cKDTree(drain); P = PTS[inside]; base = np.median(T.query(P)[0])
        r["_placebo"] = {str(m): float(np.mean([np.median(T.query(P - m*np.array([np.cos(a), np.sin(a)]))[0]) > base
                         for a in rng.uniform(0, 2*np.pi, 40)])) for m in (15, 60, 140, 250)}
    return r


def main():
    if not (os.environ.get("SHEETS_SRC") and POINTS):
        raise SystemExit("set SHEETS_SRC (per-ward folders from the first extraction) and POINTS; see the docstring")
    if any(os.path.exists(f"{SRC}/ward_{int(w):03d}/align.json") for w in TABLE):
        raise SystemExit(f"{SRC} is already corrected; the shift would be applied twice")
    init()
    ctx = mp.get_context("fork")
    with ctx.Pool(6) as p:
        S = {w: (a, b) for w, a, b in p.imap_unordered(load, WARDS)}
        roads = {w: shifted(S[w][0], w) for w in WARDS}
        hulls = {w: MultiPoint(roads[w][::5]).convex_hull for w in WARDS if len(roads[w]) > 50}
        jobs = []
        for w in WARDS:
            nb = [v for v in hulls if v != w and w in hulls and hulls[v].intersects(hulls[w])]
            jobs.append((w, *S[w], np.vstack([roads[v] for v in nb]) if nb else []))
        out = sorted(p.map(audit, jobs, chunksize=2), key=lambda r: r["ward"])
    fix = [r for r in out if r["corrected"]]; rest = [r for r in out if not r["corrected"]]
    pool = lambda rs, k: np.concatenate([r[k] for r in rs if r.get(k)])
    big = [r for r in fix if r["status"] == "corrected" and abs(r["dE"]) + abs(r["dN"]) > 5]
    summ = {
        "points_used": int(sum(r["n_points"] for r in out)),
        "pt_to_drain_med": {"sound wards": med(pool(rest, "_pd_after")), "moved, before": med(pool(big, "_pd_before")), "moved, after": med(pool(big, "_pd_after"))},
        "n_points_moved_wards": len(pool(big, "_pd_after")),
        "pt_name_med": {"sound wards": med(pool(rest, "_nd_after")), "moved, before": med(pool(big, "_nd_before")), "moved, after": med(pool(big, "_nd_after")), "n_moved": len(pool(big, "_nd_after")), "n_sound": len(pool(rest, "_nd_after"))},
        "placebo_detect_rate": {m: round(float(np.mean([r["_placebo"][m] for r in rest if r.get("_placebo")])), 2) for m in ("15", "60", "140", "250")},
    }
    for r in out:
        for k in [k for k in r if k.startswith("_")]:
            del r[k]
    json.dump({"summary": summ, "wards": out}, open(f"{ROOT}/derived/alignment_check.json", "w"), indent=1)
    keys = list(dict.fromkeys(k for r in out for k in r))
    with open(f"{ROOT}/derived/alignment_check.csv", "w", newline="") as f:
        c = csv.DictWriter(f, keys); c.writeheader(); c.writerows(out)
    print(json.dumps(summ, indent=1))
    print("ward             dE     dN  | osm drain med  p80      | osm road med | seam km      | pt->drain (n) | pt name (n) | osm name (n)| residual vs OSM")
    g = lambda r, k: f"{r.get(k+'_before')}>{r.get(k+'_after')}"
    for r in out:
        s = r.get("osm_shift_after")
        if r["corrected"] or (s and np.hypot(*s) > 6) or not s:
            print(f"{r['ward']:4d} {r['status']:9s} {r.get('dE',0):6.1f} {r.get('dN',0):6.1f} | {g(r,'osm_drain_med'):11s} {g(r,'osm_drain_p80'):11s} | {g(r,'osm_road_med'):11s} | {g(r,'seam_km'):11s} | {g(r,'pt_to_drain_med')} ({r['n_points']}) | {g(r,'pt_name_med')} ({r['n_pt_names']}) | {g(r,'osm_name_med')} ({r['n_osm_names']}) | {s}")


if __name__ == "__main__":
    main()
