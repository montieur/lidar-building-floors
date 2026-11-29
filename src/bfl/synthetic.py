"""Quadras sintéticas com número de pavimentos conhecido, para exercitar todo o pipeline sem dados reais.

A cena tem terreno inclinado, fileiras rotacionadas de edificações (1 a 4 pavimentos, telhado plano ou de duas
águas, algumas com o último pavimento menor), pontos de solo só onde não há telhado (como no LiDAR real), algumas
árvores e uns poucos pontos baixos rotulados como "edificação" perto das paredes. Os números produzidos nesta
cena validam o *código*, não a acurácia no mundo real.
"""
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box


@dataclass
class Scene:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    cls: np.ndarray
    footprints: list
    truth: list = field(default_factory=list)        # dicts: building_id, floors, partial, top_region (shapely ou None)
    bounds: tuple = (0, 0, 0, 0)


def terrain(x, y):
    return 20.0 + 0.03 * x + 0.015 * y + 0.4 * np.sin(x / 25.0)


def make_scene(seed: int = 0, nx: int = 8, ny: int = 6, density: float = 12.0, rotation_deg: float = 15.0,
               partial_prob: float = 0.35, footprint_noise: float = 0.15,
               partial_range: tuple = (0.5, 0.85)) -> Scene:
    rng = np.random.default_rng(seed)
    lot_w, lot_d, gap_x, gap_y = 10.0, 18.0, 4.0, 8.0
    pts = {k: [] for k in ("x", "y", "z", "c")}
    footprints, truth = [], []
    local_polys = []
    bid = 0
    for i in range(nx):
        for j in range(ny):
            bid += 1
            w = lot_w * rng.uniform(0.8, 1.0)
            d = lot_d * rng.uniform(0.8, 1.0)
            x0 = i * (lot_w + gap_x)
            y0 = j * (lot_d + gap_y)
            poly = box(x0, y0, x0 + w, y0 + d)
            n = int(rng.choice([1, 2, 3, 4], p=[0.45, 0.32, 0.18, 0.05]))
            fh = rng.uniform(2.7, 3.1)
            offset = rng.uniform(0.3, 1.5)
            ridge = rng.uniform(0.3, 0.9) if rng.random() < 0.4 else 0.0
            partial = n >= 2 and rng.random() < partial_prob
            region = None
            if partial:
                frac = rng.uniform(*partial_range)
                region = box(x0, y0, x0 + w, y0 + d * frac) if rng.random() < 0.5 else box(x0, y0 + d * (1 - frac), x0 + w, y0 + d)
            ground = float(terrain(x0 + w / 2, y0 + d / 2))
            m = max(int(poly.area * density), 20)
            px, py = rng.uniform(x0, x0 + w, m), rng.uniform(y0, y0 + d, m)
            top_floors = np.full(m, n, dtype=float)
            if partial:
                in_region = shapely.contains_xy(region, px, py)
                top_floors = np.where(in_region, n, n - 1)
            u = np.abs((px - (x0 + w / 2)) / (w / 2))
            pz = ground + top_floors * fh + offset + ridge * (1 - u) + rng.normal(0, 0.05, m)
            pc = np.full(m, 6)
            pc[rng.random(m) < 0.03] = 1                                   # não classificado
            low = rng.random(m) < 0.02                                     # pontos de parede/beiral rotulados como edificação
            pz[low] = ground + rng.uniform(0, 1.0, low.sum())
            for k, v in (("x", px), ("y", py), ("z", pz), ("c", pc)):
                pts[k].append(v)
            local_polys.append(poly)
            footprints.append(poly)
            truth.append(dict(building_id=bid, floors=n, partial=partial, top_region=region, floor_height=fh))
    xmin, ymin, xmax, ymax = -6.0, -6.0, nx * (lot_w + gap_x) + 2.0, ny * (lot_d + gap_y) + 2.0
    occupied = shapely.union_all([p.buffer(0.5) for p in local_polys])
    area = (xmax - xmin) * (ymax - ymin)
    gx, gy = rng.uniform(xmin, xmax, int(area * density * 0.6)), rng.uniform(ymin, ymax, int(area * density * 0.6))
    free = ~shapely.contains_xy(occupied, gx, gy)
    gx, gy = gx[free], gy[free]
    gz = terrain(gx, gy) + rng.normal(0, 0.05, len(gx))
    for k, v in (("x", gx), ("y", gy), ("z", gz), ("c", np.full(len(gx), 2))):
        pts[k].append(v)
    for _ in range(25):                                                    # árvores
        cx, cy = rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)
        if occupied.contains(shapely.Point(cx, cy)):
            continue
        m = 150
        tx, ty = cx + rng.normal(0, 1.2, m), cy + rng.normal(0, 1.2, m)
        tz = terrain(tx, ty) + rng.uniform(3, 8, m)
        for k, v in (("x", tx), ("y", ty), ("z", tz), ("c", np.full(m, 5))):
            pts[k].append(v)
    x, y, z, c = (np.concatenate(pts[k]) for k in ("x", "y", "z", "c"))
    # gira a cena inteira para os polígonos não ficarem alinhados aos eixos (z acompanha cada ponto)
    origin = (0.0, 0.0)
    a = np.radians(rotation_deg)
    xr = x * np.cos(a) - y * np.sin(a)
    yr = x * np.sin(a) + y * np.cos(a)
    footprints_r = []
    for poly in footprints:
        r = affinity.rotate(poly, rotation_deg, origin=origin)
        footprints_r.append(r.buffer(rng.normal(0, footprint_noise), join_style=2) if footprint_noise else r)
    for t in truth:
        if t["top_region"] is not None:
            t["top_region"] = affinity.rotate(t["top_region"], rotation_deg, origin=origin)
    allpts = shapely.MultiPoint(np.column_stack([xr, yr]))
    minx, miny, maxx, maxy = allpts.bounds
    return Scene(xr, yr, z, c.astype(int), footprints_r, truth, (minx, miny, maxx, maxy))
