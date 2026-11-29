"""Resultado negativo: embeddings da ResNet50 (ImageNet, congelada) do recorte de fachada + regressão logística,
comparados com a regra por altura.

    python experimentos/01_embeddings_congelados.py --labels rotulos.csv --crops recortes/

Script de referência (precisa de torch + torchvision e dos dados privados); resultados em docs/experimentos.md.
"""
import argparse

import numpy as np
import torch
import torchvision
from PIL import Image

from common import cv_logistic, load, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True)
    ap.add_argument("--crops", required=True)
    a = ap.parse_args()
    rows, y, est, H = load(a.labels, a.crops, need_images=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    m = torchvision.models.resnet50(weights=torchvision.models.ResNet50_Weights.IMAGENET1K_V1)
    m.fc = torch.nn.Identity()
    m.eval().to(dev)
    mean = torch.tensor([0.485, 0.456, 0.406], device=dev).view(1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=dev).view(1, 3, 1, 1)
    emb = []
    with torch.no_grad():
        for r in rows:
            im = Image.open("%s/bid_%04d.jpg" % (a.crops, int(r["building_id"]))).convert("RGB").resize((320, 424))
            t = torch.from_numpy(np.asarray(im)).permute(2, 0, 1).float().div(255).unsqueeze(0).to(dev)
            t = (t - mean) / std
            emb.append(((m(t) + m(torch.flip(t, dims=[3]))) / 2).squeeze(0).cpu().numpy())
    E = np.array(emb)
    print("amostras", len(y), "| classes", np.bincount(y))
    report("regra por altura (atual)", est, y)
    for wd in (1e-3, 1e-2, 1e-1):
        report("só embedding da fachada  wd=%g" % wd, cv_logistic(E, y, wd), y)
        report("embedding + altura       wd=%g" % wd, cv_logistic(np.hstack([E, np.repeat(H, 40, axis=1)]), y, wd), y)


if __name__ == "__main__":
    main()
