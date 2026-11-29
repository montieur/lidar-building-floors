# lidar-building-floors

[![tests](https://github.com/montieur/lidar-building-floors/actions/workflows/tests.yml/badge.svg)](https://github.com/montieur/lidar-building-floors/actions/workflows/tests.yml)

Building **heights and floor counts** from LiDAR (terrain model MDT, surface model MDS), building footprints and
street-level 360° imagery, plus **one polygon per floor** that follows the shape of each footprint.

*Português (principal): [README.md](README.md). The documents in `docs/` are in Portuguese; code identifiers are in English.*

![Synthetic demo: estimated floors, one polygon per floor and the confusion matrix](docs/figures/demo_sintetico.png)

This started as a pilot for cadastral/property-tax mapping: given footprints already extracted by an AI vendor, how many
storeys does each building have, and what does each storey look like in plan? The repository contains the reusable
pipeline, the QGIS tool used for the human validation, and an honest write-up of what worked and what did not on real
data. No client data is included; a synthetic scene exercises the whole pipeline.

## The models, drawn

Every pipeline stage produces a model; `python exemplos/modelos_digitais.py` draws them all on a synthetic scene
(point cloud, MDT/DTM, MDS/DSM, nDSM, footprint-id raster, height per footprint, per-floor polygons, 3D floor model,
cross-section, 360° panorama projection). See [docs/modelos.md](docs/modelos.md) (Portuguese).

![Chain of models](docs/figures/08_cadeia_de_modelos.png)

## Findings from the field pilot (50 ha, ~2,500 buildings, 475 human counts)

* LiDAR median roof height → floors: **70.5% exact, 97.9% within one floor**. Height alone tops out near 70% because the
  roof heights of different floor counts overlap.
* **Did not help** (cross-validated): re-calibrating the rule, a DSM built from all points, roof-edge heights, a vendor
  DSM height, ImageNet/fine-tuned CNNs on the facade, and zero-shot window/balcony detection.
* **Helped**: *triage by agreement* of two independent heights. Where they agree (64% of buildings) the estimate is right
  78% of the time; elsewhere (36%) only 53%, so human review goes where it is needed.
* Counting floors is fast with the right tool: facade-centred views rendered from the panorama independently of the height
  estimate (unbiased counting), one key per building, and an optional interactive 360° view.

## Quick start

```bash
pip install -e ".[demo]"
python exemplos/demo_sintetico.py
python -m unittest discover -s tests -v
python -m bfl run --laz area.laz --footprints buildings.gpkg --out result.gpkg [--labels counts.csv]
```

`result.gpkg` has the layers `buildings` (height stats, floors, annex flag, confidence: `alta`/`media`/`baixa`) and
`floors` (one polygon per floor) and, when present, `candidates` (LiDAR building patches with no footprint, for human review). Triage labels are `confiavel` (reliable) and `revisar` (review).

| Path | What |
|---|---|
| `src/bfl/` | the package: terrain (MDT), heights (MDS − MDT), floors, per-floor polygons, triage, 360° panorama views and matching, synthetic scene, CLI |
| `exemplos/` | synthetic demo |
| `tests/` | unit tests + end-to-end CLI test |
| `experimentos/` | the experiments (need private labels/crops) |
| `qgis/validation_panel.py` | one-key QGIS panel with an interactive 360° view (Portuguese UI) |
| `docs/` | method, experiments, data notes (Portuguese) |

The synthetic demo validates the code, not real-world accuracy. License: MIT.
