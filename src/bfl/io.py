"""Entrada LiDAR: lê só os pontos dentro de uma área de interesse de um arquivo LAS/LAZ (possivelmente enorme)."""
import numpy as np


def read_laz_aoi(path, bounds, chunk: int = 5_000_000) -> dict:
    """Percorre o arquivo em blocos e guarda os pontos dentro de bounds=(xmin, ymin, xmax, ymax).
    Devolve arrays numpy: x, y, z, classification, return_number, number_of_returns."""
    import laspy

    xmin, ymin, xmax, ymax = bounds
    keep = {k: [] for k in ("x", "y", "z", "classification", "return_number", "number_of_returns")}
    with laspy.open(path) as f:
        for ch in f.chunk_iterator(chunk):
            x, y = np.asarray(ch.x), np.asarray(ch.y)
            m = (x >= xmin) & (x <= xmax) & (y >= ymin) & (y <= ymax)
            if not m.any():
                continue
            keep["x"].append(x[m]); keep["y"].append(y[m]); keep["z"].append(np.asarray(ch.z)[m])
            for k in ("classification", "return_number", "number_of_returns"):
                keep[k].append(np.asarray(getattr(ch, k))[m])
    return {k: (np.concatenate(v) if v else np.array([])) for k, v in keep.items()}
