"""Pequenas métricas para contagem de pavimentos."""
import numpy as np


def accuracy(pred, truth) -> dict:
    pred, truth = np.asarray(pred), np.asarray(truth)
    return {"n": int(len(truth)),
            "exact": float((pred == truth).mean()),
            "within_1": float((np.abs(pred - truth) <= 1).mean()),
            "bias": float((pred - truth).mean())}


def confusion(pred, truth, classes=(1, 2, 3, 4)) -> np.ndarray:
    """Linhas = verdade, colunas = previsão; valores acima da última classe são agrupados nela."""
    c = np.zeros((len(classes), len(classes)), dtype=int)
    top = classes[-1]
    for t, p in zip(np.minimum(truth, top), np.minimum(pred, top)):
        if t in classes and p in classes:
            c[classes.index(t), classes.index(p)] += 1
    return c


def per_class_recall(pred, truth, classes=(1, 2, 3, 4)) -> dict:
    pred, truth = np.minimum(np.asarray(pred), classes[-1]), np.minimum(np.asarray(truth), classes[-1])
    return {k: float((pred[truth == k] == k).mean()) if (truth == k).any() else float("nan") for k in classes}


def level_iou(a, b) -> float:
    """Interseção sobre união de duas geometrias shapely."""
    u = a.union(b).area
    return float(a.intersection(b).area / u) if u > 0 else 1.0
