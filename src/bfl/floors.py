"""Da altura do telhado ao número de pavimentos, com uma sinalização simples de confiança e calibração da regra."""
import numpy as np

from .config import Params


def floors_from_height(h, params: Params = Params()) -> np.ndarray:
    """pavimentos = arredonda((h - base_offset) / floor_height), no mínimo 1. Coberturas abaixo de `annex_max_height` contam 1.

    h é a *mediana da altura do telhado acima do terreno*, então o desconto base_offset absorve telhado/platibanda;
    por isso a regra pura ceil(h / 3) superconta (veja docs/experimentos.md).
    """
    h = np.asarray(h, dtype=float)
    f = np.round((h - params.base_offset) / params.floor_height)
    return np.clip(np.nan_to_num(f, nan=1.0), 1, params.max_floors).astype(int)


def is_annex(h, params: Params = Params()) -> np.ndarray:
    return np.asarray(h, dtype=float) < params.annex_max_height


def confidence(area, density, spread) -> np.ndarray:
    """'alta' / 'media' / 'baixa' a partir da área do polígono (m2), da densidade de pontos (pts/m2) e da dispersão
    da altura (p90 - mediana, m)."""
    area, density, spread = (np.asarray(v, dtype=float) for v in (area, density, spread))
    alta = (area >= 20) & (density >= 4) & (spread < 2.5)
    media = (area >= 12) & (density >= 2)
    return np.where(alta, "alta", np.where(media, "media", "baixa"))


def calibrate(h, truth, offsets=np.arange(-1.0, 3.01, 0.25), heights=np.arange(2.4, 4.01, 0.1)):
    """Busca em grade (desconto, altura do pavimento) que maximiza o acerto exato de arredonda((h - desconto) / altura)."""
    h, truth = np.asarray(h, float), np.asarray(truth)
    best = max(((a, b) for a in offsets for b in heights),
               key=lambda t: (np.clip(np.round((h - t[0]) / t[1]), 1, 6) == truth).mean())
    return float(best[0]), float(best[1])


def cross_validate_rule(h, truth, folds: int = 5, seed: int = 0) -> float:
    """Acerto médio em dados não vistos quando os dois números da regra são recalibrados dentro de cada dobra de treino."""
    h, truth = np.asarray(h, float), np.asarray(truth)
    idx = np.random.default_rng(seed).permutation(len(h))
    parts = np.array_split(idx, folds)
    scores = []
    for k in range(folds):
        test = parts[k]
        train = np.concatenate([parts[j] for j in range(folds) if j != k])
        a, b = calibrate(h[train], truth[train])
        pred = np.clip(np.round((h[test] - a) / b), 1, 6)
        scores.append((pred == truth[test]).mean())
    return float(np.mean(scores))
