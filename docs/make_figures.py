"""Gráficos dos resultados *registrados* do piloto de campo em docs/experimentos.md (os números estão digitados abaixo;
os dados são privados).

    python docs/make_figures.py
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.join(os.path.dirname(__file__), "figures")
os.makedirs(OUT, exist_ok=True)

# acerto exato (%), validação cruzada ou amostra separada, conforme docs/experimentos.md
metodos = [
    ("Regra por altura (mediana do telhado, LiDAR)", 70.5, "#2b6cb0"),
    ("Borda + mediana do telhado (dentro do ruído)", 73.2, "#90cdf4"),
    ("Altura de DSM do fornecedor no lugar do LiDAR", 66.1, "#a0aec0"),
    ("MDS de todos os pontos (sem classificação)", 67.5, "#a0aec0"),
    ("ResNet50 com ajuste fino (fachada + altura)", 63.8, "#e53e3e"),
    ("Detecção de janelas/sacadas + altura", 65.9, "#e53e3e"),
    ("Embeddings da ResNet50 congelada + altura", 56.5, "#e53e3e"),
    ("Só fileiras de janelas", 35.3, "#e53e3e"),
]
fig, ax = plt.subplots(figsize=(9.4, 4.2))
nomes = [m[0] for m in metodos][::-1]
vals = [m[1] for m in metodos][::-1]
cores = [m[2] for m in metodos][::-1]
ax.barh(nomes, vals, color=cores)
for i, v in enumerate(vals):
    ax.text(v + 0.8, i, f"{v:.1f}%".replace(".", ","), va="center", fontsize=9)
ax.axvline(70.5, color="#2b6cb0", ls="--", lw=1)
ax.set_xlim(0, 85)
ax.set_xlabel("acerto exato do número de pavimentos (%)")
ax.set_title("O que foi testado para prever pavimentos (piloto de campo, 350 a 475 edificações rotuladas;\n"
             "amostras e validações diferentes, então diferenças de 2 a 3 pontos são ruído)", fontsize=9)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "experimentos.png"), dpi=130)

fig, ax = plt.subplots(figsize=(5.8, 3.8))
grupos = ["todas as rotuladas", "confiáveis\n(64% das edificações)", "revisar\n(36% das edificações)"]
exato = [70.5, 78.2, 53.1]
ate1 = [97.9, 99.1, 95.2]
x = range(3)
ax.bar([i - 0.18 for i in x], exato, 0.36, label="exato", color="#2b6cb0")
ax.bar([i + 0.18 for i in x], ate1, 0.36, label="até 1 pavimento", color="#90cdf4")
for i in x:
    ax.text(i - 0.18, exato[i] + 1, f"{exato[i]:.0f}%", ha="center", fontsize=9)
    ax.text(i + 0.18, ate1[i] + 1, f"{ate1[i]:.0f}%", ha="center", fontsize=9)
ax.set_xticks(list(x)); ax.set_xticklabels(grupos, fontsize=9); ax.set_ylim(0, 112); ax.set_ylabel("acerto (%)")
ax.set_title("Triagem por concordância de duas fontes de altura", fontsize=10)
ax.legend(loc="lower left", fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "triagem.png"), dpi=130)
print("figuras ->", OUT)
