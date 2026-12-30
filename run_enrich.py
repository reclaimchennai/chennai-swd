#!/usr/bin/env python3
"""
Cross-check the schedule's drain sections against GCC's own registers.

  street register   `ashok_rep_tab8`: per-street SWD_SIZE, with ward + road name
  2021 projects     `swd_projects_2021`: ISWD contracts, wards + street list + sizes

Join key is ward + street name. A manhole's street is the nearest named OSM road
within 15 m; the sheet's own lettering cannot be tied to one road reliably.
The register is per STREET and often lists several sizes, so this is a
plausibility check, not a measurement of the drain at that manhole.

Nothing here overwrites a surveyed value. nodes.json gains reg_* / proj_*
columns, and derived/enrichment/ gets the full comparison:

  status  agree           a register size matches the schedule within 0.10 m
          disagree        schedule and register both exist and do not match
          register_only   schedule has no section, register does (NOT filled in)

    GCC_DATA=<folder with audit/ashok_rep_tab8.csv, swd_projects_2021.csv> python run_enrich.py
"""
import collections
import csv
import json
import os
import re

import numpy as np
from scipy.spatial import cKDTree

from run_align_check import norm, same
from swdlib.align import NOT_CARRIAGEWAY, TF, densify

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ["GCC_DATA"]
NET = f"{ROOT}/derived/network"
OUT = f"{ROOT}/derived/enrichment"
STREET_R, TOL = 15.0, 0.10


def sizes(raw):
    """[(w, d) metres] out of the register's free text. Anything whose unit is
    not clear is dropped, not guessed."""
    s = raw.lower().replace("×", "x").replace("*", "x")
    out = []
    ft = r"(\d+)\s*'\s*-?\s*(?:(\d+)\s*(?:\"|''))?"
    for a, b, c, d in re.findall(ft + r"\s*x\s*" + ft, s):
        out.append(tuple(round((int(p) + int(q or 0) / 12) * .3048, 2) for p, q in ((a, b), (c, d))))
    if out or "'" in s or '"' in s:
        return [p for p in out if all(.2 <= v <= 6 for v in p)]
    num = r"(\d*\.?\d+)\s*(?:mm|m)?"
    for a, b in re.findall(num + r"\s*x\s*" + num, s):
        a, b = float(a), float(b)
        if a >= 100 and b >= 100:
            a, b = a / 1000, b / 1000
        if all(.2 <= v <= 6 for v in (a, b)):
            out.append((round(a, 3), round(b, 3)))
    return out


def near(w, d, pairs):
    """Register order is not consistent, so width x depth may be swapped."""
    return any(max(abs(w - a), abs(d - b)) <= TOL or max(abs(w - b), abs(d - a)) <= TOL for a, b in pairs)


def rows(path):
    return list(csv.DictReader(open(f"{SRC}/{path}", encoding="utf-8-sig")))


def main():
    nodes = json.load(open(f"{NET}/nodes.json"))
    wards = {n["ward"] for n in nodes}

    P, name = [], []
    for e in json.load(open(f"{ROOT}/derived/osm/roads.json"))["elements"]:
        nm = norm(e.get("tags", {}).get("name", "")) if "geometry" in e else None
        if nm and e["tags"]["highway"] not in NOT_CARRIAGEWAY:
            x, y = TF.transform([p["lon"] for p in e["geometry"]], [p["lat"] for p in e["geometry"]])
            q = densify(np.c_[x, y], 3); P.append(q); name += [nm] * len(q)
    dist, idx = cKDTree(np.vstack(P)).query([(n["east"], n["north"]) for n in nodes])

    reg, dropped, used = collections.defaultdict(list), 0, 0
    for r in rows("audit/ashok_rep_tab8.csv"):
        if not (r["WARD"].isdigit() and int(r["WARD"]) in wards and re.search(r"\d", r["SWD_SIZE"])):
            continue
        z, nm = sizes(r["SWD_SIZE"]), norm(r["ROADNAME"])
        if z and nm:
            reg[int(r["WARD"])].append((nm, z, r["GISID"])); used += 1
        else:
            dropped += 1
    proj = collections.defaultdict(list)
    for r in rows("swd_projects_2021.csv"):
        z = sizes(r["swd_SWD_SZE_DRN"])
        if not z:
            continue
        txt = re.sub(r"^.*?\bAT\b", "", r["project_WRK_DSC"], count=1)
        names = {n for n in map(norm, re.split(r",|&|\(|\)|\bAND\b", txt)) if n}
        for w in re.findall(r"\d+", r["project_DIV"]):
            if int(w) in wards:
                proj[int(w)].append((names, z, r["project_ID"]))

    out, cnt, pc = [], collections.Counter(), collections.Counter()
    for n, d, i in zip(nodes, dist, idx):
        for k in ("street_osm", "reg_size", "reg_status", "reg_gisid", "proj_id", "proj_size"):
            n.pop(k, None)
        if d > STREET_R:
            cnt["no named street within 15 m"] += 1; continue
        st = name[i]; n["street_osm"] = st
        w, dp = n.get("width"), n.get("depth")
        hit = [r for r in reg[n["ward"]] if same(st, r[0])]
        pj = [p for p in proj[n["ward"]] if any(same(st, q) for q in p[0])]
        if pj:
            n["proj_id"] = ";".join(sorted({p[2] for p in pj}))
            ps = sorted({z for p in pj for z in p[1]})
            n["proj_size"] = ";".join(f"{a}x{b}" for a, b in ps)
            pc["manholes on a 2021 contract street"] += 1
            if w and dp:
                pc["  section matches a contract size" if near(w, dp, ps) else "  section differs from contract sizes"] += 1
        if not hit:
            cnt["street not in register"] += 1; continue
        zs = sorted({z for r in hit for z in r[1]})
        n["reg_size"] = ";".join(f"{a}x{b}" for a, b in zs)
        n["reg_gisid"] = ";".join(sorted({r[2] for r in hit}))
        s = "register_only" if not (w and dp) else "agree" if near(w, dp, zs) else "disagree"
        n["reg_status"] = s; cnt[s] += 1
        out.append([n["uid"], n["ward"], st, w, dp, n["reg_size"], s, n["reg_gisid"],
                    n.get("proj_id", ""), n.get("proj_size", "")])
    json.dump(nodes, open(f"{NET}/nodes.json", "w"))
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/section_crosscheck.csv", "w", newline="") as f:
        c = csv.writer(f)
        c.writerow("uid ward street_osm sched_width_m sched_depth_m register_sizes_m status register_gisid proj_id proj_sizes_m".split())
        c.writerows(out)
    # chance baseline: what would "agree" be if streets were matched at random?
    rng = np.random.default_rng(0)
    pool = [r[1] for v in reg.values() for r in v]
    both = [n for n in nodes if n.get("reg_status") in ("agree", "disagree")]
    ch = np.mean([near(n["width"], n["depth"], pool[rng.integers(len(pool))]) for n in both for _ in range(20)])
    summ = dict(register_rows_used=used, register_rows_unparsed=dropped, manholes=dict(cnt),
                agree_rate=round(cnt["agree"] / max(1, len(both)), 3), agree_rate_random_street=round(float(ch), 3),
                projects=dict(pc))
    json.dump(summ, open(f"{OUT}/summary.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
