"""Uma pequena grade raster com norte para cima (sem rasterio/GDAL)."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Grid:
    xmin: float
    ymax: float
    cell: float
    width: int
    height: int

    @classmethod
    def from_bounds(cls, xmin, ymin, xmax, ymax, cell):
        return cls(float(xmin), float(ymax), float(cell),
                   int(np.ceil((xmax - xmin) / cell)), int(np.ceil((ymax - ymin) / cell)))

    @property
    def shape(self):
        return (self.height, self.width)

    @property
    def bounds(self):
        return (self.xmin, self.ymax - self.height * self.cell, self.xmin + self.width * self.cell, self.ymax)

    def to_rc(self, x, y):
        """Linha/coluna de cada coordenada (pode cair fora da grade; use `inside`)."""
        col = np.floor((np.asarray(x) - self.xmin) / self.cell).astype(np.int64)
        row = np.floor((self.ymax - np.asarray(y)) / self.cell).astype(np.int64)
        return row, col

    def inside(self, row, col):
        return (row >= 0) & (row < self.height) & (col >= 0) & (col < self.width)

    def centers(self):
        cols, rows = np.meshgrid(np.arange(self.width), np.arange(self.height))
        return self.xmin + (cols + 0.5) * self.cell, self.ymax - (rows + 0.5) * self.cell

    def sample(self, array, x, y):
        """Amostra bilinear de um raster alinhado a esta grade nas coordenadas dadas."""
        from scipy.ndimage import map_coordinates
        r = (self.ymax - np.asarray(y)) / self.cell - 0.5
        c = (np.asarray(x) - self.xmin) / self.cell - 0.5
        return map_coordinates(array, [r, c], order=1, mode="nearest")
