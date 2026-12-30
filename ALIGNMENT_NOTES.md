# Alignment notes: December 2026

## In short

- The wards the README listed as "12–20 m off as a block" were **50–250 m off**, and
  the cause was **our georeferencing, not the sheets**. Ten sheets were affected, plus one by 0.8 m.
- The corrections come from each sheet's own printed grid. Nothing is fitted to OSM or to
  the new GCC data. OSM streets, neighbouring sheets, street names and the lat/long
  graticule printed on the sheets all confirm them independently.
- `derived/`, `web/data/` and `as_drawn/` are all rebuilt with the corrections. Corrected shapefiles
  are in release v1.1; the v1.0 shapefiles have the old positions.
- The new GCC data did not contribute to the corrections. The complaint points are too
  loosely placed to test alignment, and the street register barely agrees with the schedule
  above chance, so no surveyed value was filled from it.

![Before and after](maps/alignment_before_after.png)

## Why the old figure said 12–20 m

The old check measured the distance from each drain vertex to the *nearest* road. In a dense
street grid some road is always 10–20 m away, so a sheet that is 250 m out still scores about 13 m.
The metric saturates. Sliding each sheet over the streets and looking for the position that
fits shows the real offset.

## What went wrong

| cause | wards |
|---|---|
| The grid finder chose the ladder with the most lines. The schedule table is ruled every ~11.35 pt, so every 25th rule falls one grid interval (283.46 pt) on, and that ladder beat the real grid. Residuals looked fine because the wrong ladder is evenly spaced too. | 95, 103, 108, 112, 140, 132, 110 |
| Same mistake with the table's vertical rules, outside the map frame | 145 |
| The sheet labels every 250 m but rules every 500 m. Labels with no line of their own voted for a line 136 pt away. | 133, 177 |
| **Misprint on the sheet.** Northing labels read ...450 / ...950. The sheet's own graticule (e.g. the 13°05'50"N tick) puts them 50 m low. | 60 |

The first three are fixed in `swdlib/grid.py`. All 107 sheets were re-solved with the fixed
code: the other 96 did not move. Ward 60 is a table entry, because its labels really are wrong.

## Measured before and after

Distances in metres. "Fit" is the shift that best lays the sheet's street edges on OSM.
"Graticule" is the disagreement with the printed lat/long ticks, which nothing in the
pipeline reads (it is modulo ~300 m, so −51 for wards 133 and 177 is the same as +250).

| ward | correction from the grid | OSM fit said | graticule before → after | drain → OSM road, median | p80 | same-name street, median | street edge shared with neighbours, km |
|---|---|---|---|---|---|---|---|
| 60 | +50.0 N | +2 E, +50 N | -50.5 → -0.5 | 19.0 → 8.0 | 42.0 → 40.2 | 18.2 → 12.1 | 1.2 → 8.0 |
| 95 | +137.1 N | +0 E, +138 N | -137.0 → +0.1 | 10.0 → 6.7 | 21.0 → 12.0 | 119.2 → 12.4 | 3.1 → 13.1 |
| 103 | +109.9 N | +3 E, +108 N | -109.8 → +0.1 | 14.1 → 7.0 | 29.1 → 11.7 | 80.5 → 20.1 | 0.7 → 10.2 |
| 108 | +138.2 N | +0 E, +135 N | -137.6 → +0.1 | 11.2 → 5.4 | 20.2 → 10.4 | 150.5 → 38.8 | 1.5 → 6.7 |
| 110 | +0.8 N | – | -0.7 → +0.1 | 5.0 → 5.4 | 9.9 → 9.8 | 14.4 → 14.9 | 10.7 → 12.0 |
| 112 | -113.8 N | +0 E, -113 N | +113.8 → +0.1 | 11.7 → 4.5 | 20.6 → 8.0 | 381.5 → 345.4 | 2.9 → 5.2 |
| 132 | +11.7 N | +3 E, +14 N | -11.6 → +0.1 | 7.0 → 6.0 | 14.6 → 10.0 | 13.5 → 12.5 | 1.8 → 3.7 |
| 133 | -250.0 E | -253 E, +3 N | -51.2 → -0.0 | 13.3 → 5.0 | 23.2 → 9.2 | 200.1 → 10.7 | 2.0 → 6.0 |
| 140 | -63.1 N | +0 E, -62 N | +64.0 → +0.1 | 8.0 → 4.0 | 15.0 → 8.0 | 70.9 → 8.6 | 1.8 → 5.6 |
| 145 | -225.0 E | -225 E, +0 N | -76.2 → -0.1 | 11.0 → 4.0 | 25.2 → 6.7 | 219.5 → 178.8 | 1.4 → 5.1 |
| 177 | -250.0 E | -252 E, +0 N | -51.3 → -0.1 | 10.4 → 5.0 | 18.0 → 7.0 | 181.4 → 18.1 | 4.0 → 4.7 |

`derived/alignment_check.csv` has every ward; `derived/graticule_check.json` has the ticks.

Across all sheets, 106 of 107 agree with their graticule within 3 m (median 0.10 m on each axis);
before, it was 96 of the 106 that could be read. The exception is ward 175: 6.8 m in longitude only,
while OSM puts it within 1.5 m, so it was left alone.

Rebuilding also joined up more of the network, which nothing was tuned for:

| | before | after |
|---|---|---|
| traced conduits crossing a ward boundary | 130 | 149 |
| schedule chords that found a road route | 1,263 | 1,364 |
| schedule chords dropped as implausible | 857 | 765 |
| conduits in `derived/` | 5,513 | 5,611 |

## The rest of the old list

- **33, 96, 170, 52, 104** (flagged only against GCC's drain layer): sound. They sit within 5 m of OSM
  and agree with their graticule, so the disagreement most likely lies in the GCC layer, which
  already had offsets of its own. That layer was not on this machine and was not re-tested.
- **118, 135, 136** are a constant 7–9 m off OSM. Here the grid and graticule are right, so this
  is in the drawing. **Shifting them is not recommended**: they match their neighbours as they are, and moving
  them breaks that (ward 118 shares 20.9 km of street edge now, 4.0 km after a shift). They are
  in `alignment.json` with `"apply": false`.
- **78** has no street edges on file, so only its drains (5.0 m median) and graticule were checked.

## What each new source contributed

| source | verdict |
|---|---|
| `swd_links_points.geojson` (1,700 complaint points) | **Alignment reference, very weak.** 1,625 fall on our sheets, median 13 per ward. The median distance to a drain in the ten moved wards goes from 35.9 to 31.3 m: the right direction, but not evidence. Shifting *sound* sheets on purpose, the points notice a 15 m error 50% of the time (a coin toss), 140 m 61%, 250 m 71%. They cannot confirm or reject any ward. Many are sewage complaints located by phone. |
| `eg_asset_swd.csv` (28 with lat/lon) | Unusable. Most coordinates are placeholders such as `131037, 80186`. The rest has no usable ward key. |
| `egw_assetsgis_forestimate_swd.csv` (42) | Not drains: 41 rainwater-harvesting pits and a playground. |
| `ashok_rep_tab8.csv` (street register) | **Cross-check only.** 2,370 sized rows parsed in our wards (525 had unclear units or street names and were skipped). 633 manholes matched by ward + street. Of the 502 with a surveyed section, 52 agree within 10 cm: 10.4%, against 8.3% for streets matched at random. |
| `swd_projects_2021.csv` | 4 manholes matched. The contracts are mostly in wards with no sheet. They are also for new drains, so a different size need not be an error. |
| `portal_tbl_swd`, `portal_tbl_road_ren`, `portal_tbl_roads` | Not joined: wards and streets are internal ids with no lookup table. |
| `swd_works_matches` | Work titles and contract admin, no positions. Not used. |
| `swd_network_map_index.csv` | Index only. |

Results are in `derived/enrichment/section_crosscheck.csv` and in `reg_*` / `proj_*` columns on the nodes.
131 manholes have a register size but no surveyed section. They are marked `register_only` and
**left blank**, since the register is close to chance where it can be tested.

Raw complaint records are not in this repository: they contain home addresses and free text.

## What changed in `as_drawn/`

Corrected with the owner's approval. The survey itself is not altered: the old positions
contradicted the grid printed on the sheets. Compared record by record with the previous export:

- All 10,223 drain fragments and 13,039 labels are still there. Those in the 11 wards moved by the
  corrections above; none in any other ward moved. Wards 108, 110 and 140 also lose a slight
  stretch, so parts of those sheets move a few metres more or less than the figure in the table.
- 25 manholes in neighbouring wards moved by up to 9.9 m. Manholes are snapped to the city-wide drain lines,
  and which sheet's copy of a shared border drain is used changed in places.
- 3,944 conduits, was 3,959: 50 gone, 35 new, all in or beside the moved wards. Some now correctly
  cross a ward boundary, and this export leaves those out.
- 713 blank manhole drain types are now filled (678 `C`, 35 `O`). That is unrelated to alignment: the September
  vector-glyph pass had never been re-exported here. No existing drain type changed.

## Shapefiles and undoing

- Release **v1.1** has the corrected `as_drawn` and `derived` shapefiles, built by `run_release.py`. The PDFs stay in v1.0.
  v1.0's `swd_drains_dissolved` layer is not in v1.1: no script in the repository produces it.
- To undo: `python run_align_apply.py --revert`, then `run_rebuild.py` and `run_as_drawn.py`. For a single
  ward, set `"apply": false` in `derived/alignment.json` first and run without `--revert`.

## Not updated

- The SWMM model and the December 2015 run are still the original network. `swmm_*` columns were carried
  over by manhole id. Dead ends in the moved wards may be artefacts of the old positions.
- The six map PNGs in `maps/` still show the first build.

## Running it

```bash
python run_graticule_check.py      # PDFS_DIR=...     sheets vs their printed lat/long ticks
python run_align_apply.py          # moves the wards in derived/alignment.json
python run_rebuild.py              # network -> connect -> route -> web/data
python run_as_drawn.py             # needs swd_drains.shp and map_context.shp per ward
python run_enrich.py               # GCC_DATA=...     register cross-check
python run_export.py --no-swmm     # GeoPackage + shapefiles, keeps the published .inp
python run_release.py              # MAP_CONTEXT=<v1.0 derived/shp>   the release zips
python run_align_check.py          # SHEETS_SRC=<per-ward folders from the first extraction> POINTS=...
```

`run_rebuild.py` needs `swd_drains.shp` for every ward (written by `run_extract.py`; no release has them) and the ward / microwatershed /
flood layers that `run_network.py` and `run_floodhist.py` point to. Before anything was changed, this chain
was run on the original inputs and reproduced the published network exactly: all 5,941 manholes and
5,513 conduits, same geometry.

macOS Vision's "accurate" OCR currently fails on this Mac (`e5rtError`), so the re-solve read the grid
labels in "fast" mode. That is adequate for grid labels; it has not been tested on the schedules.
