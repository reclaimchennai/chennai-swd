"""
Sheet registration helpers shared by run_align_check.py and run_align_apply.py.

Everything is EPSG:32644 metres. A "reference" is a cloud of points densified
along linework (or bare points); a sheet is tested by sliding its own linework
over the reference and scoring the capped mean distance.
"""
import json
import math
import os

import numpy as np
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt

TF = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)
# ways that are not carriageways: a street edge on a sheet never follows these
NOT_CARRIAGEWAY = {"footway", "path", "steps", "construction", "pedestrian",
                   "cycleway", "proposed", "corridor"}
SEARCH_M = 40      # translations tried: +/- this in both axes
CAP_M = 15.0       # distances saturate here, so far-off roads cannot pull


def densify(P, step):
    """Points every `step` metres along a polyline."""
    P = np.asarray(P, float)[:, :2]
    d = np.hypot(*np.diff(P, axis=0).T)
    L = np.r_[0, np.cumsum(d)]
    if L[-1] <= 0:
        return P[:1]
    t = np.linspace(0, L[-1], max(2, int(L[-1] / step) + 1))
    return np.c_[np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])]


def osm_roads(path, step=1.0):
    out = []
    for w in json.load(open(path))["elements"]:
        if (w.get("type") != "way" or "geometry" not in w
                or w["tags"].get("highway") in NOT_CARRIAGEWAY):
            continue
        x, y = TF.transform([p["lon"] for p in w["geometry"]],
                            [p["lat"] for p in w["geometry"]])
        out.append(densify(np.c_[x, y], step))
    return np.vstack(out)


def sheet_lines(ward, layer, role, src, step=5.0):
    """[(points)] of one role off one sheet's own shapefile (release assets)."""
    from osgeo import ogr
    ogr.UseExceptions()
    p = f"{src}/ward_{int(ward):03d}/{layer}.shp"
    if not os.path.exists(p):
        return np.zeros((0, 2))
    ds = ogr.Open(p)
    out = []
    for f in ds.GetLayer(0):
        if f["role"] != role:
            continue
        g = f.GetGeometryRef()
        n = g.GetGeometryCount()
        for q in ([g] if n == 0 else [g.GetGeometryRef(i) for i in range(n)]):
            if q.GetPointCount() > 1:
                out.append(densify(q.GetPoints(), step))
    return np.vstack(out) if out else np.zeros((0, 2))


class Field:
    """Distance to the nearest reference point, on a 1 m raster over a window.
    A lookup is an array index, so a full translation search is cheap."""

    def __init__(self, ref, pts, pad=SEARCH_M + 60):
        self.x0, self.y0 = pts.min(0) - pad
        nx, ny = (np.ptp(pts, axis=0) + 2 * pad).astype(int) + 1
        ij = np.floor(ref - [self.x0, self.y0]).astype(int)
        ij = ij[(ij >= 0).all(1) & (ij[:, 0] < nx) & (ij[:, 1] < ny)]
        self.n_ref = len(ij)
        g = np.ones((nx, ny), bool)
        g[ij[:, 0], ij[:, 1]] = False
        self.d = (distance_transform_edt(g) if self.n_ref else
                  np.full((nx, ny), 1e3)).astype(np.float32)

    def __call__(self, P, dx=0.0, dy=0.0):
        i = np.clip((P[:, 0] + dx - self.x0).astype(int), 0, self.d.shape[0] - 1)
        j = np.clip((P[:, 1] + dy - self.y0).astype(int), 0, self.d.shape[1] - 1)
        return self.d[i, j]


def solve_shift(field, P, n_max=6000, cap=CAP_M, search=SEARCH_M):
    """Best translation of P onto the field, with how clear-cut it is.

    `margin` is the cost of the best rival more than 8 m away, over the cost of
    the winner. Parallel streets make rivals, so a margin near 1 means the
    answer is ambiguous and must not be used."""
    if len(P) < 80 or field.n_ref < 50:
        return None
    if len(P) > n_max:
        P = P[np.random.default_rng(0).choice(len(P), n_max, False)]
    f = lambda dx, dy: float(np.minimum(field(P, dx, dy), cap).mean())
    grid = [(f(dx, dy), dx, dy) for dx in range(-search, search + 1, 2)
            for dy in range(-search, search + 1, 2)]
    b = min(grid)
    rival = min((c for c, x, y in grid if math.hypot(x - b[1], y - b[2]) > 8))
    for s in (1, 0.5):
        b = min((f(b[1] + i * s, b[2] + j * s), b[1] + i * s, b[2] + j * s)
                for i in (-1, 0, 1) for j in (-1, 0, 1))
    return dict(cost0=f(0, 0), cost=b[0], dx=b[1], dy=b[2],
                shift=math.hypot(b[1], b[2]), margin=rival / max(b[0], .1),
                med0=float(np.median(field(P))),
                med=float(np.median(field(P, b[1], b[2]))), n=len(P))
