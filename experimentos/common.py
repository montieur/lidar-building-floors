"""Código de carga compartilhado pelos experimentos.

Entradas (não incluídas no repositório, veja docs/dados.md):
  rotulos.csv  colunas: building_id, h_med, h_p90, h_max, area_m2, floors_est, floors_true  [, h_vendor]
  recortes/    recortes de fachada chamados bid_<building_id com 4 dígitos>.jpg (retrato, veja bfl.pano360.facade_view)
"""
import csv
import os

import numpy as np


def load(labels_csv, crops_dir=None, need_images=False):
    rows = list(csv.DictReader(open(labels_csv)))
    rows = [r for r in rows if r["floors_true"] not in ("", None) and int(float(r["floors_true"])) >= 1]
    if need_images:
        rows = [r for r in rows if os.path.exists(os.path.join(crops_dir, "bid_%04d.jpg" % int(r["building_id"])))]
    y = np.array([min(int(float(r["floors_true"])), 4) for r in rows]) - 1          # classes 0..3 (4+ agrupado)
    est = np.array([min(int(float(r["floors_est"])), 4) for r in rows]) - 1
    h = np.array([[float(r["h_med"]), float(r["h_p90"]), float(r["h_max"]), np.log(float(r["area_m2"]))] for r in rows])
    return rows, y, est, h


def stratified_folds(y, k=5, seed=0):
    rng = np.random.default_rng(seed)
    folds = [[] for _ in range(k)]
    for c in np.unique(y):
        ii = np.where(y == c)[0]
        rng.shuffle(ii)
        for j, v in enumerate(ii):
            folds[j % k].append(v)
    return [np.array(f) for f in folds]


def softmax_fit(X, y, wd, steps=400, classes=4):
    import torch
    X = torch.tensor(X, dtype=torch.float32)
    y = torch.tensor(y)
    W = torch.zeros(X.shape[1], classes, requires_grad=True)
    b = torch.zeros(classes, requires_grad=True)
    opt = torch.optim.Adam([W, b], lr=0.05)
    for _ in range(steps):
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(X @ W + b, y) + wd * (W ** 2).sum()
        loss.backward()
        opt.step()
    return W.detach(), b.detach()


def cv_logistic(X, y, wd, k=5, seed=0):
    import torch
    pred = np.zeros(len(y), int)
    idx = np.arange(len(y))
    for te in stratified_folds(y, k, seed):
        tr = np.setdiff1d(idx, te)
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
        W, b = softmax_fit((X[tr] - mu) / sd, y[tr], wd)
        pred[te] = (torch.tensor((X[te] - mu) / sd, dtype=torch.float32) @ W + b).argmax(1).numpy()
    return pred


def report(name, pred, y):
    print("%-40s exato %.3f | até 1 %.3f | acerto por classe %s" % (
        name, (pred == y).mean(), (abs(pred - y) <= 1).mean(),
        [round(float((pred[y == k] == k).mean()), 2) for k in range(4)]))
