#!/usr/bin/env python3
"""
Build the shapefile zips attached to a GitHub release.

    MAP_CONTEXT=<folder with the ORIGINAL v1.0 derived/shp/map_context.*> python run_release.py

Run after run_export.py --no-swmm and run_as_drawn.py. map_context is CAD
linework too big for the repository, so it is taken from the first build and the
wards in derived/alignment.json are shifted here. The input must be the v1.0
copy: a corrected one would be shifted twice, so its checksum is tested.
"""
import hashlib
import json
import os
import shutil
import zipfile

from osgeo import ogr

from run_align_apply import mapper

ogr.UseExceptions()
ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ["MAP_CONTEXT"]
OUT = f"{ROOT}/derived/release"          # git-ignored
V1_MD5 = "6a195a45d1d0945ea46078eec2a301f3"
LAYERS = ("swd_nodes", "swd_conduits", "swd_drains", "swd_subcatchments", "map_text", "map_context")


def main():
    h = hashlib.md5()
    with open(f"{SRC}/map_context.shp", "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    if h.hexdigest() != V1_MD5:
        raise SystemExit("MAP_CONTEXT is not the v1.0 map_context.shp")
    shp = f"{ROOT}/derived/shp"
    for e in ("shp", "shx", "dbf", "prj"):
        shutil.copy(f"{SRC}/map_context.{e}", f"{shp}/map_context.{e}")
    table = json.load(open(f"{ROOT}/derived/alignment.json"))["wards"]
    move = {int(w): mapper(r["old"], r["new"]) for w, r in table.items() if r["apply"]}
    ds = ogr.Open(f"{shp}/map_context.shp", 1)
    lyr = ds.GetLayer(0)
    lyr.SetAttributeFilter("ward IN (%s)" % ",".join(map(str, move)))
    n = 0
    for ft in lyr:
        f, g = move[ft["ward"]], ft.GetGeometryRef().Clone()
        for p in ([g] if not g.GetGeometryCount() else
                  [g.GetGeometryRef(i) for i in range(g.GetGeometryCount())]):
            for i in range(p.GetPointCount()):
                p.SetPoint_2D(i, *f(p.GetX(i), p.GetY(i)))
        ft.SetGeometry(g)
        lyr.SetFeature(ft)
        n += 1
    ds = None
    print(f"map_context: {n} features shifted in {len(move)} wards")

    os.makedirs(OUT, exist_ok=True)
    for zname, folder, names in (
            ("chennai_swd_derived_shapefiles.zip", shp, LAYERS),
            ("chennai_swd_as_drawn_shapefiles.zip", f"{ROOT}/as_drawn/shp",
             [f"{x}_as_drawn" for x in ("swd_nodes", "swd_conduits", "swd_drains", "map_text", "map_context")])):
        with zipfile.ZipFile(f"{OUT}/{zname}", "w", zipfile.ZIP_DEFLATED) as z:
            for name in names:
                for e in ("shp", "shx", "dbf", "prj"):
                    arc = f"{name}.{e}"
                    z.write(f"{folder}/{arc}", f"derived/shp/{arc}" if folder == shp else arc)
        print(f"{zname}: {os.path.getsize(f'{OUT}/{zname}')/1e6:.1f} MB")


if __name__ == "__main__":
    main()
