"""Qual altura dá a melhor contagem de pavimentos? Compara fontes de altura com a mesma regra calibrada e validação cruzada.

    python experimentos/03_fontes_de_altura.py --labels rotulos.csv

O rotulos.csv precisa de: h_med, h_p90, floors_true e, opcionalmente, h_vendor (altura do topo da edificação de um
produto DSM do fornecedor), h_edge (mediana da altura perto da borda do polígono) e h_dsm (mediana de MDS - MDT sobre
todos os pontos, sem classificação).
"""
import argparse
import csv

import numpy as np

from bfl.floors import cross_validate_rule


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True)
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(a.labels)) if r.get("floors_true") not in ("", None) and float(r["floors_true"]) >= 1]
    y = np.array([float(r["floors_true"]) for r in rows])
    print("amostras", len(y))
    cols = [c for c in ("h_med", "h_p90", "h_edge", "h_dsm", "h_vendor") if c in rows[0]]
    for c in cols:
        h = np.array([float(r[c]) if r[c] not in ("", None) else np.nan for r in rows])
        ok = np.isfinite(h)
        print("%-10s acerto exato da regra arredonda((h - a) / b), CV 5 dobras: %.3f  (n=%d)" % (c, cross_validate_rule(h[ok], y[ok]), ok.sum()))
    if "h_med" in cols and "h_vendor" in cols:
        h = np.array([[float(r["h_med"]), float(r["h_vendor"])] for r in rows])
        ok = np.isfinite(h).all(1)
        print("%-10s acerto exato, CV 5 dobras: %.3f" % ("média(h_med, h_vendor)", cross_validate_rule(h[ok].mean(1), y[ok])))


if __name__ == "__main__":
    main()
