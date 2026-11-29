"""Modelo digital de terreno (MDT) a partir de pontos LiDAR classificados como solo."""
import numpy as np
from scipy import ndimage, interpolate

from .grid import Grid


def build_dtm(x, y, z, grid: Grid, smooth_sigma: float = 1.0) -> np.ndarray:
    """Cota média do solo por célula, interpolação linear nos vazios (sob telhados não há pontos de solo),
    vizinho mais próximo nas bordas e uma suavização gaussiana leve.

    Sob uma edificação o MDT é *interpolado*, não medido; em encostas essa é a principal fonte de erro de
    altura (veja docs/metodo.md).
    """
    row, col = grid.to_rc(x, y)
    ok = grid.inside(row, col)
    total = np.zeros(grid.shape)
    count = np.zeros(grid.shape)
    np.add.at(total, (row[ok], col[ok]), np.asarray(z)[ok])
    np.add.at(count, (row[ok], col[ok]), 1)
    has = count > 0
    if has.sum() < 3:
        raise ValueError("pontos de solo insuficientes para construir o modelo de terreno")
    rr, cc = np.nonzero(has)
    vals = total[has] / count[has]
    grid_r, grid_c = np.mgrid[0:grid.height, 0:grid.width]
    dtm = interpolate.griddata((rr, cc), vals, (grid_r, grid_c), method="linear")
    gaps = np.isnan(dtm)
    if gaps.any():
        dtm[gaps] = interpolate.griddata((rr, cc), vals, (grid_r[gaps], grid_c[gaps]), method="nearest")
    return ndimage.gaussian_filter(dtm, smooth_sigma) if smooth_sigma else dtm


def height_above_terrain(x, y, z, dtm: np.ndarray, dtm_grid: Grid) -> np.ndarray:
    """Altura de cada ponto acima do modelo de terreno (o valor do nMDS no ponto)."""
    return np.asarray(z) - dtm_grid.sample(dtm, x, y)
