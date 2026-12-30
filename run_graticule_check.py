#!/usr/bin/env python3
"""
Check every sheet's affine against the lat/long graticule printed on it.

The georeference is solved from the UTM grid labels alone. The same sheets also
carry a geographic graticule: short ticks on the map frame every 10 arc-seconds
(~300 m). Nothing in the pipeline reads those, so they are an independent
witness printed by the surveyor. Each frame tick is converted to lat/long
through the solved affine; if the sheet is right it lands on a multiple of
10 seconds. No OCR is involved: the test is modulo 10", so it catches any error
that is not itself a multiple of ~300 m.

    python run_graticule_check.py            # -> derived/graticule_check.json
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import fitz
import numpy as np
from pyproj import Transformer

ROOT = os.path.dirname(os.path.abspath(__file__))
PDFS = os.environ.get("PDFS_DIR", f"{ROOT}/GeoPDF")
AFF = os.environ.get("AFFINES", f"{ROOT}/derived/affines.json")
OUT = os.environ.get("OUT", f"{ROOT}/derived/graticule_check.json")
STEP = 10.0          # arc-seconds between ticks
M_LAT, M_LON = 30.72, 30.10   # metres per arc-second at 13 N


def work(job):
    fn, a = job
    p = fitz.open(f"{PDFS}/{fn}")[0]
    if p.rotation:
        p.set_rotation(0)
    hz, vt = {}, {}          # tick position -> frame edge it touches
    x0, y0, x1, y1 = a["frame"]
    for dr in p.get_drawings():
        for it in dr["items"]:
            if it[0] != "l":
                continue
            s, e = it[1], it[2]
            if abs(s.y - e.y) < .3 and 8 < abs(s.x - e.x) < 40:
                lo, hi = sorted((s.x, e.x))
                if min(abs(hi - x1), abs(lo - x0)) < 2.5 and y0 < s.y < y1:
                    hz[round(s.y, 1)] = x1 if abs(hi - x1) < 2.5 else x0
            elif abs(s.x - e.x) < .3 and 8 < abs(s.y - e.y) < 40:
                lo, hi = sorted((s.y, e.y))
                if min(abs(hi - y1), abs(lo - y0)) < 2.5 and x0 < s.x < x1:
                    vt[round(s.x, 1)] = y1 if abs(hi - y1) < 2.5 else y0
    tf = Transformer.from_crs(32644, 4326, always_xy=True)

    def geo(u, v):
        E, N = ((a["ae"]*v + a["be"], a["an"]*u + a["bn"]) if a["swap"]
                else (a["ae"]*u + a["be"], a["an"]*v + a["bn"]))
        return tf.transform(E, N)

    def off(vals, m):
        """Offset shared by most ticks, metres, modulo one tick interval.
        Table rules also touch the frame, so take the densest 1.5 m cluster
        rather than an average; `share` is how many ticks are in it."""
        if len(vals) < 3:
            return None, len(vals), 0
        P = STEP * m
        r = np.array([(v*3600) % STEP for v in vals]) * m
        d = (r[None] - r[:, None] + P/2) % P - P/2
        i = int((abs(d) < 1.5).sum(1).argmax())
        k = abs(d[i]) < 1.5
        o = (r[i] + np.median(d[i][k]) + P/2) % P - P/2
        return round(float(o), 1), int(k.sum()), round(float(k.mean()), 2)
    H = [geo(x, y) for y, x in hz.items()]
    V = [geo(x, y) for x, y in vt.items()]
    lat, lon = ((V, H) if a["swap"] else (H, V))
    dn, n1, c1 = off([q[1] for q in lat], M_LAT)
    de, n2, c2 = off([q[0] for q in lon], M_LON)
    # positive = solved position lies east/north of where the graticule puts it
    return dict(ward=a["ward"], sheet=fn, dE=de, dN=dn, n_lon=n2, n_lat=n1,
                share_lon=c2, share_lat=c1)


if __name__ == "__main__":
    A = json.load(open(AFF))
    with ProcessPoolExecutor(5) as ex:
        R = sorted(ex.map(work, A.items(), chunksize=2), key=lambda r: r["ward"])
    json.dump(R, open(OUT, "w"), indent=1)
    good = [r for r in R if min(r["n_lon"], r["n_lat"]) >= 4]
    ok = [r for r in good if max(abs(r["dE"]), abs(r["dN"])) < 3]
    print(f"{len(R)} sheets, {len(good)} with a readable graticule, {len(ok)} agree within 3 m")
    print("agreement on those: median |dE| %.2f m, |dN| %.2f m" % (
        np.median([abs(r["dE"]) for r in ok]), np.median([abs(r["dN"]) for r in ok])))
    for r in R:
        if r not in ok:
            print(f"  ward {r['ward']:3d}  dE {r['dE']}  dN {r['dN']}  ticks {r['n_lon']}/{r['n_lat']}")
