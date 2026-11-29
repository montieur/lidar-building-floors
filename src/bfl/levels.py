"""Um polígono por pavimento de cada edificação, seguindo o formato do polígono da edificação.

O nível 1 é o próprio polígono. Os níveis superiores são a parte do telhado cuja altura indica um pavimento a
mais, cortada com linhas paralelas aos lados do polígono, aninhada dentro do nível de baixo e limitada pelo
número de pavimentos da edificação.
"""
import math

import numpy as np
import shapely
from scipy import ndimage
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box

from .config import Params
from .grid import Grid


def mask_to_polygon(mask: np.ndarray, x0: float, y_top: float, cell: float):
    """União das células True de uma máscara pequena (caixas por sequência de linha), origem norte em (x0, y_top)."""
    boxes = []
    for r in range(mask.shape[0]):
        row = np.concatenate(([0], mask[r].astype(np.int8), [0]))
        d = np.diff(row)
        for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
            boxes.append(box(x0 + s * cell, y_top - (r + 1) * cell, x0 + e * cell, y_top - r * cell))
    return shapely.union_all(boxes) if boxes else Polygon()


def _polys(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) for p in _polys(p)]


def _as_multi(g):
    ps = [p for p in _polys(g) if p.area > 0]
    return MultiPolygon(ps) if ps else None


def _orientation_deg(poly) -> float:
    """Direção (graus, anti-horário a partir de +x) do maior lado do retângulo mínimo rotacionado."""
    coords = list(shapely.minimum_rotated_rectangle(poly).exterior.coords)[:4]
    edges = [(coords[i + 1][0] - coords[i][0], coords[i + 1][1] - coords[i][1]) for i in range(3)]
    dx, dy = max(edges, key=lambda e: math.hypot(*e))
    return math.degrees(math.atan2(dy, dx))


def rectify(part, footprint):
    """Alinha a mancha do pavimento superior aos eixos do polígono: um retângulo no referencial do polígono quando a
    mancha o preenche bem; senão, a mancha com os vértices ajustados a uma grade de 25 cm nesse referencial."""
    c = footprint.centroid
    ang = _orientation_deg(footprint)
    rot = affinity.rotate(part, -ang, origin=c)
    rect = affinity.rotate(box(*rot.bounds), ang, origin=c).intersection(footprint)
    if rect.is_empty:
        return part.intersection(footprint)
    if part.intersection(rect).area / rect.area >= 0.8:
        return rect
    snapped = shapely.set_precision(rot, 0.25)
    snapped = affinity.rotate(snapped, ang, origin=c)
    snapped = shapely.make_valid(snapped).intersection(footprint)
    return snapped if not snapped.is_empty else part.intersection(footprint)


def floor_level_polygons(footprints, building_ids, ndsm, id_raster, grid: Grid, floors, params: Params = Params()):
    """Devolve uma lista de dicts (building_id, level, floors_total, area, area_rel, partial, base_height, geometry)."""
    out = []
    for poly, bid, cap in zip(footprints, building_ids, floors):
        cap = int(min(cap, params.max_floors))
        area1 = poly.area

        def record(level, geom):
            out.append(dict(building_id=int(bid), level=level, floors_total=cap, area=geom.area,
                            area_rel=geom.area / area1 if area1 else np.nan,
                            partial=bool(level > 1 and geom.area / area1 < params.partial_ratio),
                            base_height=(level - 1) * params.floor_height, geometry=geom))

        record(1, poly)
        if cap < 2:
            continue
        minx, miny, maxx, maxy = poly.bounds
        r0, c0 = grid.to_rc(minx - 1.0, maxy + 1.0)
        r1, c1 = grid.to_rc(maxx + 1.0, miny - 1.0)
        r0, c0, r1, c1 = max(int(r0), 0), max(int(c0), 0), min(int(r1) + 1, grid.height), min(int(c1) + 1, grid.width)
        inside = id_raster[r0:r1, c0:c1] == bid
        h = ndsm[r0:r1, c0:c1]
        valid = inside & np.isfinite(h)
        if valid.sum() < 10:
            continue
        h = np.where(inside & ~np.isfinite(h), np.median(h[valid]), h)
        lvl = np.where(inside, np.clip(np.round((h - params.base_offset) / params.floor_height), 1, cap), 0)
        nearest = ndimage.distance_transform_edt(~inside, return_distances=False, return_indices=True)
        lvl = ndimage.median_filter(lvl[nearest[0], nearest[1]], size=5)
        lvl = np.where(inside, np.clip(lvl, 1, cap), 0)
        x0 = grid.xmin + c0 * grid.cell
        y_top = grid.ymax - r0 * grid.cell
        prev = poly
        for k in range(2, cap + 1):
            m = lvl >= k
            if not m.any():
                break
            raw = mask_to_polygon(m, x0, y_top, grid.cell)
            g = raw.buffer(0.6, 4).buffer(-0.6, 4).simplify(0.2).intersection(poly)
            parts = [p for p in _polys(g) if p.area >= params.min_upper_area]
            if not parts:
                break
            if sum(p.area for p in parts) / prev.area >= params.full_cover_ratio:
                final = [prev]
            else:
                final = [rectify(p, poly) for p in parts]
            g2 = _as_multi(shapely.union_all(final).intersection(prev))
            if g2 is None or g2.area < params.min_upper_area:
                break
            record(k, g2)
            prev = g2
    return out
