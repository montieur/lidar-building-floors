"""Edificações que faltam no conjunto de polígonos: manchas de pontos LiDAR de edificação fora de qualquer polígono.

As manchas são só *candidatas*: no piloto, cerca de 5 de cada 8 das "prováveis" eram edificações ou extensões de
telhado reais; as "duvidosas" eram em geral carros e vegetação. A saída serve para revisão humana, não para inclusão
automática (veja docs/experimentos.md).
"""
import numpy as np
import pandas as pd
from scipy import ndimage

from .config import Params
from .grid import Grid
from .levels import mask_to_polygon
from .terrain import height_above_terrain


def find_unmapped_buildings(x, y, z, cls, dtm, dtm_grid: Grid, id_raster, grid: Grid, params: Params = Params(),
                            margin: float = 1.5, min_area: float = 15.0, min_pts: int = 2) -> pd.DataFrame:
    """Candidatas como DataFrame (colunas: area, h_med, h_std, share_building, categoria, geometry).

    categoria: 'provavel' (altura mediana >= 2,2 m, >= 60% dos pontos da mancha são de edificação e altura estável),
    'duvidosa' ou 'ruido'. `margin` é a folga (m) ao redor dos polígonos existentes, que absorve beirais e bordas.
    """
    x, y, z, cls = map(np.asarray, (x, y, z, cls))
    row, col = grid.to_rc(x, y)
    ok = grid.inside(row, col)
    row, col, x, y, z, cls = row[ok], col[ok], x[ok], y[ok], z[ok], cls[ok]
    h = height_above_terrain(x, y, z, dtm, dtm_grid)
    is_b = cls == params.building_class
    n_b = np.zeros(grid.shape)
    n_all = np.zeros(grid.shape)
    np.add.at(n_b, (row[is_b], col[is_b]), 1)
    np.add.at(n_all, (row, col), 1)
    near = ndimage.binary_dilation(id_raster > 0, iterations=max(int(round(margin / grid.cell)), 1))
    cand = (n_b >= min_pts) & ~near
    cand = ndimage.binary_opening(ndimage.binary_closing(cand, iterations=2), iterations=2)
    lab, n = ndimage.label(cand)
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is None:
            continue
        m = lab[sl] == i
        area = m.sum() * grid.cell ** 2
        if area < min_area:
            continue
        in_comp = (lab[row, col] == i)
        hb = h[in_comp & is_b]
        if len(hb) == 0:
            continue
        h_med, h_std = float(np.median(hb)), float(hb.std())
        share = float(n_b[sl][m].sum() / max(n_all[sl][m].sum(), 1))
        if h_med >= params.annex_max_height and share >= 0.6 and h_std <= 1.8:
            categoria = "provavel"
        elif h_med >= 1.5 and share >= 0.4:
            categoria = "duvidosa"
        else:
            categoria = "ruido"
        x0 = grid.xmin + sl[1].start * grid.cell
        y_top = grid.ymax - sl[0].start * grid.cell
        geom = mask_to_polygon(m, x0, y_top, grid.cell).buffer(0.5).simplify(0.3)
        out.append(dict(area=float(geom.area), h_med=h_med, h_std=h_std, share_building=share, categoria=categoria, geometry=geom))
    return pd.DataFrame(out, columns=["area", "h_med", "h_std", "share_building", "categoria", "geometry"])
