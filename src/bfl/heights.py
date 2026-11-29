"""Estatísticas de altura por edificação a partir de LiDAR + polígonos, e o raster nMDS dos pontos de edificação."""
import numpy as np
import pandas as pd
import shapely

from .grid import Grid
from .terrain import height_above_terrain


def rasterize_footprints(polygons, ids, grid: Grid) -> np.ndarray:
    """Raster inteiro com o id do polígono que cobre cada célula (0 = nenhum). Os ids devem ser > 0."""
    out = np.zeros(grid.shape, dtype=np.int32)
    for pid, poly in zip(ids, polygons):
        minx, miny, maxx, maxy = poly.bounds
        r0, c0 = grid.to_rc(minx, maxy)
        r1, c1 = grid.to_rc(maxx, miny)
        r0, c0 = max(int(r0), 0), max(int(c0), 0)
        r1, c1 = min(int(r1), grid.height - 1), min(int(c1), grid.width - 1)
        if r1 < r0 or c1 < c0:
            continue
        rows, cols = np.mgrid[r0:r1 + 1, c0:c1 + 1]
        xs = grid.xmin + (cols + 0.5) * grid.cell
        ys = grid.ymax - (rows + 0.5) * grid.cell
        inside = shapely.contains_xy(poly, xs, ys)
        sub = out[r0:r1 + 1, c0:c1 + 1]
        sub[inside & (sub == 0)] = pid
    return out


def building_height_stats(x, y, z, cls, dtm, dtm_grid: Grid, id_raster, grid: Grid,
                          building_class: int = 6) -> pd.DataFrame:
    """Mediana / p90 / máximo / desvio da altura acima do terreno dos pontos de edificação dentro de cada polígono."""
    x, y, z, cls = map(np.asarray, (x, y, z, cls))
    m = cls == building_class
    x, y, z = x[m], y[m], z[m]
    row, col = grid.to_rc(x, y)
    ok = grid.inside(row, col)
    ids = np.zeros(len(x), dtype=np.int64)
    ids[ok] = id_raster[row[ok], col[ok]]
    keep = ids > 0
    h = height_above_terrain(x[keep], y[keep], z[keep], dtm, dtm_grid)
    ids = ids[keep]
    order = np.argsort(ids, kind="stable")
    ids, h = ids[order], h[order]
    uniq, start, count = np.unique(ids, return_index=True, return_counts=True)
    rows = []
    for b, s, n in zip(uniq, start, count):
        v = h[s:s + n]
        rows.append((int(b), float(np.median(v)), float(np.percentile(v, 90)), float(v.max()), float(v.std()), int(n)))
    df = pd.DataFrame(rows, columns=["building_id", "h_med", "h_p90", "h_max", "h_std", "n_pts"]).set_index("building_id")
    area = pd.Series(np.bincount(id_raster[id_raster > 0], minlength=int(id_raster.max()) + 1) * grid.cell ** 2)
    df["area_raster"] = area.reindex(df.index).to_numpy()
    df["density"] = df["n_pts"] / df["area_raster"]
    return df


def build_dsm(x, y, z, grid: Grid, fill: bool = True, max_gap: float = None) -> np.ndarray:
    """MDS (modelo digital de superfície): cota do ponto mais alto de *qualquer* classe em cada célula.

    Células sem ponto ficam NaN, ou recebem o valor da célula mais próxima se `fill=True`. Com `max_gap` (m) só são
    preenchidas as células a até essa distância de uma célula com ponto (fecha pequenos buracos sem esticar valores
    por áreas sem dados); o resto continua NaN.
    """
    from scipy import ndimage
    row, col = grid.to_rc(x, y)
    ok = grid.inside(row, col)
    out = np.full(grid.shape, -np.inf)
    np.maximum.at(out, (row[ok], col[ok]), np.asarray(z)[ok])
    out[np.isinf(out)] = np.nan
    if fill and np.isnan(out).any():
        dist, idx = ndimage.distance_transform_edt(np.isnan(out), return_indices=True)
        filled = out[idx[0], idx[1]]
        out = np.where(np.isnan(out) & ((dist * grid.cell <= max_gap) if max_gap is not None else True), filled, out)
    return out


def ndsm_building_grid(x, y, z, cls, dtm, dtm_grid: Grid, grid: Grid, building_class: int = 6) -> np.ndarray:
    """Ponto de edificação mais alto (altura acima do terreno) por célula; NaN onde não há ponto."""
    x, y, z, cls = map(np.asarray, (x, y, z, cls))
    m = cls == building_class
    x, y, z = x[m], y[m], z[m]
    row, col = grid.to_rc(x, y)
    ok = grid.inside(row, col)
    h = height_above_terrain(x[ok], y[ok], z[ok], dtm, dtm_grid)
    out = np.full(grid.shape, -np.inf)
    np.maximum.at(out, (row[ok], col[ok]), h)
    out[np.isinf(out)] = np.nan
    return out
