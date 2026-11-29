"""Resultado negativo: contar fileiras de janelas e sacadas na fachada com um detector de objetos por texto
(Grounding DINO, sem treino) e usá-las (sozinhas ou com as características de altura) para prever pavimentos.

    python experimentos/02_deteccao_janelas.py --labels rotulos.csv --crops recortes/

Script de referência (precisa de torch, transformers e dos dados privados); o modelo é baixado do Hugging Face na
primeira execução. Resultados em docs/experimentos.md.
"""
import argparse
import json
import os

import numpy as np
import torch
from PIL import Image

from common import cv_logistic, load, report


def detect(rows, crops, cache):
    det = json.load(open(cache)) if os.path.exists(cache) else {}
    todo = [r for r in rows if r["building_id"] not in det]
    if todo:
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        name = "IDEA-Research/grounding-dino-tiny"
        proc = AutoProcessor.from_pretrained(name)
        model = AutoModelForZeroShotObjectDetection.from_pretrained(name).to(dev).eval()
        for r in todo:
            im = Image.open("%s/bid_%04d.jpg" % (crops, int(r["building_id"]))).convert("RGB")
            inp = proc(images=im, text="a window. a balcony. a door. a garage door.", return_tensors="pt").to(dev)
            with torch.no_grad():
                out = model(**inp)
            res = proc.post_process_grounded_object_detection(out, inp.input_ids, threshold=0.28, text_threshold=0.22,
                                                              target_sizes=[im.size[::-1]])[0]
            labs = res.get("text_labels", res.get("labels"))
            det[r["building_id"]] = [dict(l=str(l), s=float(s), b=[float(v) for v in b])
                                     for l, s, b in zip(labs, res["scores"], res["boxes"])] + [dict(W=im.size[0], H=im.size[1])]
        json.dump(det, open(cache, "w"))
    return det


def features(d):
    meta = d[-1]
    W, Hh = meta["W"], meta["H"]
    win, bal, door = [], [], []
    for o in d[:-1]:
        x0, y0, x1, y1 = o["b"]
        cx, cy = (x0 + x1) / 2 / W, (y0 + y1) / 2 / Hh
        if not 0.22 <= cx <= 0.78:                       # faixa central = fachada alvo
            continue
        (bal if "balcon" in o["l"] else door if ("door" in o["l"] or "garage" in o["l"]) else win).append(cy)
    ys = sorted(win + bal)
    n_rows, last = 0, -1.0
    for v in ys:
        if last < 0 or v - last > 0.07:
            n_rows += 1
        last = v
    top = min(ys) if ys else 1.0
    spread = (max(ys) - min(ys)) if ys else 0.0
    return [len(win), len(bal), len(door), n_rows, 1.0 - top, spread]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True)
    ap.add_argument("--crops", required=True)
    ap.add_argument("--cache", default="deteccoes.json")
    a = ap.parse_args()
    rows, y, est, H = load(a.labels, a.crops, need_images=True)
    det = detect(rows, a.crops, a.cache)
    F = np.array([features(det[r["building_id"]]) for r in rows], float)
    print("amostras", len(y), "| classes", np.bincount(y))
    report("regra por altura (atual)", est, y)
    report("fileiras de janelas/sacadas (contagem)", np.clip(F[:, 3], 1, 4).astype(int) - 1, y)
    for wd in (1e-3, 1e-2, 1e-1):
        report("só altura (logística) wd=%g" % wd, cv_logistic(H, y, wd), y)
        report("só janelas/sacadas     wd=%g" % wd, cv_logistic(F, y, wd), y)
        report("altura + janelas/sacadas wd=%g" % wd, cv_logistic(np.hstack([H, F]), y, wd), y)


if __name__ == "__main__":
    main()
