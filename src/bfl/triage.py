"""Triagem por concordância entre duas fontes de altura independentes (por exemplo LiDAR x altura de um DSM do fornecedor)."""
import numpy as np


def triage_by_agreement(h_primary, h_other, lo: float = 0.5, hi: float = 3.5, flag=None) -> np.ndarray:
    """'confiavel' quando (h_other - h_primary) está em [lo, hi] e a outra fonte não marcou a edificação;
    caso contrário 'revisar'. A faixa é assimétrica de propósito: a altura de um fornecedor costuma ser o *topo* da
    edificação, então fica acima da mediana da altura do telhado."""
    d = np.asarray(h_other, float) - np.asarray(h_primary, float)
    ok = np.isfinite(d) & (d >= lo) & (d <= hi)
    if flag is not None:
        ok &= ~np.asarray(flag, bool)
    return np.where(ok, "confiavel", "revisar")


def summarize(triage, correct) -> dict:
    """Acerto da estimativa principal dentro de cada grupo da triagem (precisa de um booleano `correct` por edificação)."""
    triage, correct = np.asarray(triage), np.asarray(correct, bool)
    out = {}
    for g in ("confiavel", "revisar"):
        m = triage == g
        out[g] = {"n": int(m.sum()), "share": float(m.mean()) if len(m) else float("nan"),
                  "accuracy": float(correct[m].mean()) if m.any() else float("nan")}
    return out
