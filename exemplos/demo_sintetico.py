"""Demo de ponta a ponta numa cena sintética: terreno (MDT) -> altura das edificações (MDS - MDT) -> pavimentos ->
um polígono por pavimento.

    python examples/demo_sintetico.py [--seed 1] [--out docs/figures]

A cena tem pavimentos conhecidos, então o acerto impresso valida o *código*. A acurácia no mundo real (cerca de 70%
exato / 98% com erro de até 1 pavimento no piloto de campo) é menor; veja docs/experimentos.md.
"""
import argparse
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon as MplPolygon

from bfl import (Grid, Params, build_dtm, building_height_stats, floor_level_polygons, floors_from_height,
                 ndsm_building_grid, rasterize_footprints)
from bfl.evaluation import accuracy, confusion, level_iou
from bfl.synthetic import make_scene


def draw(ax, geom, **kw):
    for p in getattr(geom, "geoms", [geom]):
        ax.add_patch(MplPolygon(np.asarray(p.exterior.coords), closed=True, **kw))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "docs", "figures"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    s, p = make_scene(seed=a.seed), Params()
    b = s.bounds
    g = Grid.from_bounds(b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5, p.cell)
    dg = Grid.from_bounds(b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5, p.dtm_cell)
    ground = s.cls == p.ground_class
    dtm = build_dtm(s.x[ground], s.y[ground], s.z[ground], dg)                       # MDT
    ids = np.arange(1, len(s.footprints) + 1)
    ras = rasterize_footprints(s.footprints, ids, g)
    stats = building_height_stats(s.x, s.y, s.z, s.cls, dtm, dg, ras, g)              # MDS - MDT por polígono
    floors = np.array([floors_from_height(stats["h_med"].get(i, np.nan)) for i in ids]).ravel()
    truth = np.array([t["floors"] for t in s.truth])
    ndsm = ndsm_building_grid(s.x, s.y, s.z, s.cls, dtm, dg, g)
    levels = floor_level_polygons(s.footprints, ids, ndsm, ras, g, floors, p)

    acc = accuracy(floors, truth)
    print(f"edificações: {len(ids)} | pavimentos exato {acc['exact']:.1%} | até 1 {acc['within_1']:.1%} | viés {acc['bias']:+.2f}")
    ious = []
    for t in s.truth:
        if t["partial"]:
            rec = [r for r in levels if r["building_id"] == t["building_id"] and r["level"] == t["floors"]]
            ious.append(level_iou(rec[0]["geometry"], t["top_region"]) if rec else 0.0)
    print(f"últimos pavimentos parciais: {len(ious)} | IoU médio com a região verdadeira {np.mean(ious):.2f}")

    # --- figura: cena colorida pelos pavimentos estimados + os níveis de uma edificação + matriz de confusão ---
    fig, axs = plt.subplots(1, 3, figsize=(16, 5.2), gridspec_kw={"width_ratios": [1.5, 1, 1]})
    cmap = {1: "#ffffb2", 2: "#fecc5c", 3: "#fd8d3c", 4: "#e31a1c"}
    ax = axs[0]
    for poly, f in zip(s.footprints, floors):
        draw(ax, poly, facecolor=cmap.get(int(f), "#800026"), edgecolor="k", lw=0.4)
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3]); ax.set_aspect("equal"); ax.set_title("Pavimentos estimados por polígono")
    ax.set_xticks([]); ax.set_yticks([])
    cand = [t for t in s.truth if t["partial"] and floors[t["building_id"] - 1] == t["floors"]]
    t0 = cand[0] if cand else s.truth[0]
    fp = s.footprints[t0["building_id"] - 1]
    ax = axs[1]
    for r in sorted([r for r in levels if r["building_id"] == t0["building_id"]], key=lambda r: r["level"]):
        draw(ax, r["geometry"], facecolor=cmap.get(r["level"], "#800026"), edgecolor="k", lw=1.0, alpha=0.7)
    if t0["top_region"] is not None:
        draw(ax, t0["top_region"], facecolor="none", edgecolor="blue", lw=1.8, ls="--")
    mnx, mny, mxx, mxy = fp.buffer(3).bounds
    ax.set_xlim(mnx, mxx); ax.set_ylim(mny, mxy); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(f"Um polígono por pavimento (edificação {t0['building_id']})\ntracejado azul = região verdadeira do último pavimento")
    ax = axs[2]
    c = confusion(floors, truth)
    ax.imshow(c, cmap="Blues")
    for i in range(4):
        for j in range(4):
            ax.text(j, i, c[i, j], ha="center", va="center", color="white" if c[i, j] > c.max() / 2 else "black")
    ax.set_xticks(range(4)); ax.set_xticklabels(["1", "2", "3", "4+"]); ax.set_yticks(range(4)); ax.set_yticklabels(["1", "2", "3", "4+"])
    ax.set_xlabel("pavimentos estimados"); ax.set_ylabel("pavimentos verdadeiros"); ax.set_title(f"Cena sintética: exato {acc['exact']:.0%}")
    fig.tight_layout()
    path = os.path.join(a.out, "demo_sintetico.png")
    fig.savefig(path, dpi=130)
    print("figura ->", os.path.abspath(path))


if __name__ == "__main__":
    main()
