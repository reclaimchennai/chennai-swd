#!/usr/bin/env python3
"""
Rebuild the city-wide network from derived/wards/ in the one correct order.

run_connect.py is not idempotent and later passes write columns straight into
nodes.json, so a plain re-run of run_network.py loses them. This stashes those
columns by manhole, runs the chain, and puts them back:

  drain_type      from the vector-glyph pass (run_drain_type_vector.py)
  swmm_*, agree   from the December 2015 SWMM run. They belong to the network
                  that was simulated, not to the rebuilt one. Diagnostics only.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
NET = f"{ROOT}/derived/network"
KEEP = ("swmm_flood_hr", "swmm_flood_Ml", "agree")


def run(*a):
    print("\n$", *a, flush=True)
    subprocess.run([sys.executable, *a], cwd=ROOT, check=True)


def key(n):
    return f"W{n['ward']}_{n['node_id']}"


def main():
    before = {key(n): n for n in json.load(open(f"{NET}/nodes.json"))}
    run("run_network.py", "--no-clip")
    run("run_floodhist.py")
    run("run_connect.py")

    table = f"{ROOT}/derived/alignment.json"
    moved = {}
    if os.path.exists(table):
        for w in json.load(open(table))["wards"]:
            p = f"{ROOT}/derived/wards/ward_{int(w):03d}/align.json"
            if os.path.exists(p):
                moved[int(w)] = json.load(open(p))
    nodes = json.load(open(f"{NET}/nodes.json"))
    for n in nodes:
        o = before.get(key(n), {})
        if o.get("drain_type") and not n.get("drain_type"):
            n["drain_type"] = o["drain_type"]
        for k in KEEP:
            if k in o:
                n[k] = o[k]
        m = moved.get(n["ward"])
        if m:       # say on the record itself that this sheet was moved
            n["flags"] = ";".join(x for x in (n.get("flags"), "sheet_realigned") if x)
            n["align_dE"], n["align_dN"] = m["dE"], m["dN"]
    by = {key(n): n for n in nodes}
    json.dump(nodes, open(f"{NET}/nodes.json", "w"))
    cs = json.load(open(f"{NET}/conduits.json"))
    for c in cs:
        t = by[c["from_uid"]].get("drain_type") or by[c["to_uid"]].get("drain_type")
        if t and c.get("type") != t and (c.get("type") is None or t == "O"):
            c["type"] = t
        if c["from_ward"] in moved or c["to_ward"] in moved:
            c["flags"] = ";".join(x for x in (c.get("flags"), "sheet_realigned") if x)
    json.dump(cs, open(f"{NET}/conduits.json", "w"))

    # the router always starts from this copy, so it must be the new build
    json.dump(cs, open(f"{NET}/conduits.pre_route.json", "w"))
    run("run_route_chords.py")
    run("run_web_export.py")
    env = dict(os.environ, CONDUITS=f"{NET}/conduits.pre_route.json",
               NET_OUT="network_pre_route.json")
    subprocess.run([sys.executable, "run_web_export.py"], cwd=ROOT, check=True, env=env)


if __name__ == "__main__":
    main()
