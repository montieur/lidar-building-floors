"""Desenha todos os modelos do pipeline numa cena sintética: nuvem de pontos, MDT, MDS, nMDS, raster de ids, altura por
polígono, níveis por pavimento, modelo 3D por pavimento, perfil/corte e projeção do panorama 360°.

    python exemplos/modelos_digitais.py [--seed 4] [--out docs/figures]

Gera as figuras 01 a 08 em docs/figures (veja docs/modelos.md). Tudo é sintético; o objetivo é mostrar o que cada
modelo representa, não a acurácia do método.
"""
import argparse
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import shapely
from matplotlib import cm
from matplotlib.colors import LightSource, ListedColormap, Normalize
from matplotlib.patches import FancyArrowPatch, Polygon as MplPolygon, Rectangle
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from shapely.geometry import LineString, box

from bfl import (Grid, Params, build_dsm, build_dtm, building_height_stats, floor_level_polygons, floors_from_height,
                 ndsm_building_grid, rasterize_footprints)
from bfl.pano360 import equirect_to_perspective, facade_view, wrap180
from bfl.synthetic import make_scene

COR_CLASSE = {6: "#d11fb4", 2: "#1e9bd7", 5: "#2f9e44", 1: "#e0b400"}
NOME_CLASSE = {6: "edificação (6)", 2: "solo (2)", 5: "vegetação alta (5)", 1: "não classificado (1)"}
COR_PAV = {1: "#ffffb2", 2: "#fecc5c", 3: "#fd8d3c", 4: "#e31a1c", 5: "#800026", 6: "#4d004b"}


def poly(ax, geom, **kw):
    for g in getattr(geom, "geoms", [geom]):
        ax.add_patch(MplPolygon(np.asarray(g.exterior.coords), closed=True, **kw))


def sombreado(arr, cmap, vmin=None, vmax=None, exag=3.0):
    ls = LightSource(azdeg=315, altdeg=40)
    norm = Normalize(vmin=np.nanmin(arr) if vmin is None else vmin, vmax=np.nanmax(arr) if vmax is None else vmax)
    rgb = ls.shade(np.nan_to_num(arr, nan=np.nanmin(arr)), cmap=cmap, norm=norm, vert_exag=exag, blend_mode="soft")
    return rgb, cm.ScalarMappable(norm=norm, cmap=cmap)


def formatar(ax, ext, titulo):
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([]); ax.set_title(titulo, fontsize=10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "docs", "figures"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    s, P = make_scene(seed=a.seed, nx=9, ny=6, density=14.0), Params()
    b = s.bounds
    g = Grid.from_bounds(b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4, P.cell)
    dg = Grid.from_bounds(b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4, P.dtm_cell)
    ext = (g.xmin, g.xmin + g.width * g.cell, g.ymax - g.height * g.cell, g.ymax)
    ground = s.cls == P.ground_class
    dtm = build_dtm(s.x[ground], s.y[ground], s.z[ground], dg)                            # MDT (1 m)
    X, Y = g.centers()
    dtm_g = dg.sample(dtm, X, Y)                                                          # MDT reamostrado na grade de 0,5 m
    dsm = build_dsm(s.x, s.y, s.z, g, max_gap=1.5)                                             # MDS (todos os pontos)
    dsm = np.where(np.isnan(dsm), dtm_g, dsm)                                             # células sem ponto (cantos da cena) = terreno
    ndsm_all = np.clip(dsm - dtm_g, 0, None)                                              # nMDS = MDS - MDT
    ndsm_b = ndsm_building_grid(s.x, s.y, s.z, s.cls, dtm, dg, g)                         # nMDS só de edificação
    ids = np.arange(1, len(s.footprints) + 1)
    ras = rasterize_footprints(s.footprints, ids, g)
    stats = building_height_stats(s.x, s.y, s.z, s.cls, dtm, dg, ras, g)
    h_med = np.array([stats["h_med"].get(i, np.nan) for i in ids])
    floors = floors_from_height(h_med)
    levels = floor_level_polygons(s.footprints, ids, ndsm_b, ras, g, floors, P)
    h_map = np.where(ras > 0, h_med[np.clip(ras - 1, 0, None)], np.nan)

    # transecto que atravessa uma fileira de edificações
    j = 2
    cents = [s.footprints[i * 6 + j].centroid for i in range(9)]
    c0, c1 = np.array([cents[0].x, cents[0].y]), np.array([cents[-1].x, cents[-1].y])
    u = (c1 - c0) / np.linalg.norm(c1 - c0)
    nrm = np.array([-u[1], u[0]])
    A, B = c0 - 8 * u, c1 + 8 * u
    L = float(np.linalg.norm(B - A))

    # ---------- 01: nuvem de pontos por classe (planta + perfil lateral) ----------
    rng = np.random.default_rng(0)
    sub = rng.choice(len(s.x), size=min(90000, len(s.x)), replace=False)
    fig, axs = plt.subplots(1, 2, figsize=(15, 5.2), gridspec_kw={"width_ratios": [1, 1.5]})
    ax = axs[0]
    for c in (2, 1, 5, 6):
        m = s.cls[sub] == c
        ax.scatter(s.x[sub][m], s.y[sub][m], s=0.4, c=COR_CLASSE[c], label=NOME_CLASSE[c], rasterized=True)
    ax.plot([A[0], B[0]], [A[1], B[1]], color="k", lw=1.2, ls="--")
    ax.text(A[0], A[1], " perfil", fontsize=8, va="bottom")
    formatar(ax, ext, "Nuvem de pontos classificada (planta)")
    ax.legend(markerscale=12, fontsize=8, loc="lower left")
    ax = axs[1]
    t = (s.x - A[0]) * nrm[0] + (s.y - A[1]) * nrm[1]
    sa = (s.x - A[0]) * u[0] + (s.y - A[1]) * u[1]
    fatia = np.abs(t) < 1.5
    for c in (2, 1, 5, 6):
        m = fatia & (s.cls == c)
        ax.scatter(sa[m], s.z[m], s=1.2, c=COR_CLASSE[c], rasterized=True)
    ax.set_xlabel("distância ao longo do perfil (m)"); ax.set_ylabel("cota (m)")
    ax.set_title("Perfil lateral da nuvem (faixa de 3 m): só há solo onde não há telhado", fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "01_nuvem_de_pontos.png"), dpi=130); plt.close(fig)

    # ---------- 02: MDT, MDS, nMDS ----------
    fig, axs = plt.subplots(1, 3, figsize=(16, 5.2))
    zmin, zmax = float(np.nanmin(dtm_g)), float(np.nanmax(dsm))
    for ax, arr, tit, cmap, lim in ((axs[0], dtm_g, "MDT: terreno (só pontos de solo, interpolado sob os telhados)", plt.cm.terrain, (zmin, zmax)),
                                    (axs[1], dsm, "MDS: superfície (ponto mais alto de qualquer classe)", plt.cm.terrain, (zmin, zmax)),
                                    (axs[2], ndsm_all, "nMDS = MDS − MDT: altura sobre o terreno", plt.cm.magma, (0, 14))):
        rgb, sm = sombreado(arr, cmap, *lim, exag=2.0 if ax is not axs[2] else 6.0)
        ax.imshow(rgb, extent=ext)
        formatar(ax, ext, tit)
        cb = fig.colorbar(sm, ax=ax, fraction=0.04, pad=0.02); cb.set_label("m", fontsize=8)
    cs = axs[0].contour(X, Y, dtm_g, levels=np.arange(np.floor(zmin), zmax, 1.0), colors="k", linewidths=0.4, alpha=0.6)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "02_mdt_mds_nmds.png"), dpi=130); plt.close(fig)

    # ---------- 03: modelos por edificação ----------
    fig, axs = plt.subplots(1, 3, figsize=(16, 5.2))
    im = axs[0].imshow(ndsm_b, extent=ext, cmap="viridis", vmin=0, vmax=14)
    formatar(axs[0], ext, "nMDS só de edificação (classe 6): base dos níveis")
    fig.colorbar(im, ax=axs[0], fraction=0.04, pad=0.02).set_label("m", fontsize=8)
    aleat = np.random.default_rng(3).uniform(0.15, 0.95, (len(ids) + 1, 3)); aleat[0] = 1
    axs[1].imshow(aleat[ras], extent=ext)
    formatar(axs[1], ext, "Raster de ids: qual polígono cobre cada célula")
    im = axs[2].imshow(h_map, extent=ext, cmap="plasma", vmin=2, vmax=13)
    formatar(axs[2], ext, "Altura mediana do telhado por polígono (h_med)")
    fig.colorbar(im, ax=axs[2], fraction=0.04, pad=0.02).set_label("m", fontsize=8)
    for i, fp in enumerate(s.footprints):
        if i % 4 == 0:
            axs[2].text(fp.centroid.x, fp.centroid.y, f"{h_med[i]:.1f}", fontsize=6, ha="center", va="center", color="w")
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "03_modelos_por_edificacao.png"), dpi=130); plt.close(fig)

    # ---------- 04: níveis por pavimento ----------
    fig, axs = plt.subplots(1, 4, figsize=(17, 4.8))
    for k, ax in enumerate(axs, 1):
        for fp in s.footprints:
            poly(ax, fp, facecolor="none", edgecolor="#bbbbbb", lw=0.4)
        rs = [r for r in levels if r["level"] == k]
        for r in rs:
            poly(ax, r["geometry"], facecolor=COR_PAV[k], edgecolor="k", lw=0.5)
        parciais = sum(r["partial"] for r in rs)
        formatar(ax, ext, f"Nível {k}" + (" (térreo)" if k == 1 else "") + f": {len(rs)} polígonos" + (f", {parciais} parciais" if parciais else ""))
    fig.suptitle("Um polígono por pavimento: cada nível está dentro do nível de baixo e segue os lados do polígono", fontsize=11)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "04_niveis_por_pavimento.png"), dpi=130); plt.close(fig)

    # ---------- 05: modelo 3D por pavimento + superfície MDS ----------
    fig = plt.figure(figsize=(16, 7))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    por_pred = {}
    for r in levels:
        por_pred.setdefault(r["building_id"], {})[r["level"]] = r["geometry"]
    gz0 = float(np.nanmin(dtm_g))
    faces, cores = [], []
    for bid, lv in por_pred.items():
        base = float(dg.sample(dtm, [s.footprints[bid - 1].centroid.x], [s.footprints[bid - 1].centroid.y])[0]) - gz0
        for k in sorted(lv):
            geom = lv[k]
            z0, z1 = base + (k - 1) * P.floor_height, base + k * P.floor_height
            for pg in getattr(geom, "geoms", [geom]):
                co = list(pg.exterior.coords)
                for p1, p2 in zip(co[:-1], co[1:]):
                    faces.append([(p1[0], p1[1], z0), (p2[0], p2[1], z0), (p2[0], p2[1], z1), (p1[0], p1[1], z1)])
                    cores.append(COR_PAV[k])
            topo = geom.difference(lv[k + 1]) if (k + 1) in lv else geom
            for pg in getattr(topo, "geoms", [topo]):
                if pg.is_empty or pg.geom_type != "Polygon":
                    continue
                faces.append([(x_, y_, z1) for x_, y_ in pg.exterior.coords])
                cores.append(COR_PAV[k])
    pc = Poly3DCollection(faces, facecolors=cores, edgecolors="k", linewidths=0.25, alpha=0.95)
    ax.add_collection3d(pc)
    ax.plot_surface(X[::6, ::6], Y[::6, ::6], dtm_g[::6, ::6] - gz0, color="#cfd8c8", alpha=0.35, linewidth=0, shade=True)
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_zlim(0, 40)
    ax.set_box_aspect((ext[1] - ext[0], ext[3] - ext[2], 40)); ax.view_init(elev=38, azim=-62)
    ax.set_axis_off(); ax.set_title("Modelo 3D por pavimento (térreo ao topo, 3 m por pavimento, sobre o MDT)", fontsize=10)
    ax2 = fig.add_subplot(1, 2, 2, projection="3d")
    ax2.plot_surface(X[::5, ::5], Y[::5, ::5], dsm[::5, ::5], cmap="terrain", linewidth=0, antialiased=False, rcount=130, ccount=130)
    ax2.set_xlim(ext[0], ext[1]); ax2.set_ylim(ext[2], ext[3]); ax2.set_zlim(zmin, zmin + 40)
    ax2.set_box_aspect((ext[1] - ext[0], ext[3] - ext[2], 40)); ax2.view_init(elev=38, azim=-62)
    ax2.set_axis_off(); ax2.set_title("MDS em 3D (telhados, árvores e terreno)", fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "05_modelo_3d.png"), dpi=120); plt.close(fig)

    # ---------- 06: perfil/corte: MDT, MDS e pavimentos ----------
    ss = np.linspace(0, L, 600)
    px, py = A[0] + ss * u[0], A[1] + ss * u[1]
    zt, zs = dg.sample(dtm, px, py), g.sample(dsm, px, py)
    fig, ax = plt.subplots(figsize=(15, 5.6))
    ax.fill_between(ss, zt.min() - 3, zt, color="#b08968", alpha=0.7, label="MDT (terreno)")
    ax.plot(ss, zs, color="#222222", lw=1.2, label="MDS (superfície)")
    linha = LineString([tuple(A), tuple(B)])
    for i, fp in enumerate(s.footprints):
        inter = fp.intersection(linha)
        if inter.is_empty or inter.length < 3:
            continue
        x0, x1 = sorted(((np.array(c) - A) @ u) for c in inter.coords)[0::len(inter.coords) - 1] if inter.geom_type == "LineString" else (0, 0)
        base = float(np.mean(dg.sample(dtm, [fp.centroid.x], [fp.centroid.y])))
        n = int(floors[i])
        for k in range(1, n + 1):
            ax.add_patch(Rectangle((x0, base + (k - 1) * P.floor_height), x1 - x0, P.floor_height, facecolor=COR_PAV[k], edgecolor="k", lw=0.6, alpha=0.75))
        ax.text((x0 + x1) / 2, base + n * P.floor_height + 0.4, f"{n} pav.\nh={h_med[i]:.1f} m", ha="center", fontsize=7)
    ax.set_xlim(0, L); ax.set_ylim(zt.min() - 3, zt.max() + 17)
    ax.set_xlabel("distância ao longo do perfil (m)"); ax.set_ylabel("cota (m)")
    ax.set_title("Corte: terreno (MDT), superfície (MDS) e pavimentos estimados (blocos de 3 m)", fontsize=10)
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "06_perfil_corte.png"), dpi=130); plt.close(fig)

    # ---------- 07: panorama 360° equirretangular -> vista da fachada ----------
    W, H = 1440, 720
    pano = np.zeros((H, W, 3), dtype=np.float32)
    yy = np.linspace(90, -90, H)
    ceu = np.array([0.55, 0.75, 0.95])[None, :] * (0.75 + 0.25 * yy[:, None] / 90)       # (H, 3)
    chao = np.broadcast_to(np.array([0.46, 0.46, 0.48]), (H, 3))
    pano[:] = np.where((yy > 0)[:, None], ceu, chao)[:, None, :]
    cam = 2.3
    alvos = [(box(-9, 13, -1, 21), 2), (box(3, 10, 11, 17), 4), (box(15, -4, 24, 5), 1), (box(-22, -3, -14, 8), 3)]
    for fp, n in alvos:
        pts = np.asarray(shapely.segmentize(fp.exterior, 0.5).coords)
        d = np.hypot(pts[:, 0], pts[:, 1]); bear = np.degrees(np.arctan2(pts[:, 0], pts[:, 1])) % 360
        perto = d <= d.min() + max(3.0, 0.35 * (d.max() - d.min()))
        rel = wrap180(bear[perto])
        r0 = rel[np.argmin(d[perto])]
        off = wrap180(rel - r0); l0, l1 = r0 + off.min(), r0 + off.max()
        dmin = d.min()
        top = math.degrees(math.atan2(n * 3.0 + 0.6 - cam, dmin)); bot = math.degrees(math.atan2(-cam, dmin))
        xa, xb = int((l0 / 360 + 0.5) * W), int((l1 / 360 + 0.5) * W)
        ya, yb = int((0.5 - top / 180) * H), int((0.5 - bot / 180) * H)
        pano[ya:yb, xa:xb] = np.array([0.86, 0.80, 0.68]) if n % 2 else np.array([0.78, 0.84, 0.86])
        for k in range(n):
            wa = math.degrees(math.atan2(k * 3.0 + 0.9 - cam, dmin)); wb = math.degrees(math.atan2(k * 3.0 + 2.3 - cam, dmin))
            wy0, wy1 = int((0.5 - wb / 180) * H), int((0.5 - wa / 180) * H)
            nj = max(int((xb - xa) / 60), 1)
            for q in range(nj):
                cx0 = xa + int((q + 0.25) * (xb - xa) / nj); cx1 = xa + int((q + 0.7) * (xb - xa) / nj)
                pano[wy0:wy1, cx0:cx1] = np.array([0.22, 0.30, 0.38])
    alvo, n_alvo = alvos[1]
    v = facade_view((0.0, 0.0), 0.0, alvo)
    vista = equirect_to_perspective(pano, v["yaw"], v["pitch"], v["hfov"], 480, 640)
    fig, axs = plt.subplots(1, 2, figsize=(16, 5.4), gridspec_kw={"width_ratios": [2.4, 1]})
    axs[0].imshow(np.clip(pano, 0, 1), extent=(-180, 180, -90, 90))
    axs[0].add_patch(Rectangle((v["yaw"] - v["hfov"] / 2, v["pitch"] - v["hfov"] * 640 / 480 / 2), v["hfov"], v["hfov"] * 640 / 480,
                               fill=False, edgecolor="red", lw=2))
    axs[0].axvline(0, color="w", ls=":", lw=0.8)
    axs[0].text(1, 80, "frente do veículo", color="w", fontsize=8)
    axs[0].set_xlabel("yaw (graus à direita da frente do veículo)"); axs[0].set_ylabel("pitch (graus)")
    axs[0].set_title("Panorama equirretangular sintético (4 edificações); retângulo vermelho = vista calculada", fontsize=10)
    axs[1].imshow(np.clip(vista, 0, 1)); axs[1].set_xticks([]); axs[1].set_yticks([])
    axs[1].set_title(f"Vista da fachada (yaw {v['yaw']:.0f}°, pitch {v['pitch']:.0f}°, campo {v['hfov']:.0f}°)\n"
                     f"cobre do chão até 16 m, sem depender da altura estimada", fontsize=9)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "07_panorama_360.png"), dpi=130); plt.close(fig)

    # ---------- 08: cadeia de modelos ----------
    etapas = [
        ("Nuvem de pontos\nclassificada", lambda ax: [ax.scatter(s.x[sub][s.cls[sub] == c], s.y[sub][s.cls[sub] == c], s=0.15, c=COR_CLASSE[c], rasterized=True) for c in (2, 1, 5, 6)]),
        ("MDT\n(solo, interpolado)", lambda ax: ax.imshow(sombreado(dtm_g, plt.cm.terrain, zmin, zmax, 2.0)[0], extent=ext)),
        ("MDS\n(qualquer classe)", lambda ax: ax.imshow(sombreado(dsm, plt.cm.terrain, zmin, zmax, 2.0)[0], extent=ext)),
        ("nMDS = MDS − MDT\n(altura s/ terreno)", lambda ax: ax.imshow(sombreado(ndsm_all, plt.cm.magma, 0, 14, 6.0)[0], extent=ext)),
        ("altura mediana\npor polígono", lambda ax: ax.imshow(h_map, extent=ext, cmap="plasma", vmin=2, vmax=13)),
        ("pavimentos\n(altura − 0,5) / 3 m", lambda ax: [poly(ax, fp, facecolor=COR_PAV.get(int(f), "#800026"), edgecolor="k", lw=0.2) for fp, f in zip(s.footprints, floors)]),
        ("um polígono\npor pavimento", lambda ax: [poly(ax, r["geometry"], facecolor=COR_PAV[r["level"]], edgecolor="k", lw=0.15, alpha=0.8) for r in sorted(levels, key=lambda r: r["level"])]),
    ]
    fig, axs = plt.subplots(1, len(etapas), figsize=(21, 3.9))
    for ax, (tit, fn) in zip(axs, etapas):
        fn(ax); ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(tit, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.97), w_pad=2.4)
    for i in range(len(axs) - 1):
        p1, p2 = axs[i].get_position(), axs[i + 1].get_position()
        fig.add_artist(FancyArrowPatch((p1.x1 + 0.002, 0.52), (p2.x0 - 0.002, 0.52), transform=fig.transFigure, arrowstyle="-|>", mutation_scale=14, color="#444"))
    fig.savefig(os.path.join(a.out, "08_cadeia_de_modelos.png"), dpi=130); plt.close(fig)
    print("figuras 01 a 08 ->", os.path.abspath(a.out))


if __name__ == "__main__":
    main()
