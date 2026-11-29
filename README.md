# lidar-building-floors

[![testes](https://github.com/montieur/lidar-building-floors/actions/workflows/tests.yml/badge.svg)](https://github.com/montieur/lidar-building-floors/actions/workflows/tests.yml)

**Altura e número de pavimentos** de edificações a partir de LiDAR (modelo de terreno MDT e de superfície MDS),
polígonos das edificações e imagens 360° de rua, mais **um polígono por pavimento** que segue o formato de cada
edificação.

*English: [README.en.md](README.en.md)*

![Demo sintético: pavimentos estimados, um polígono por pavimento e matriz de confusão](docs/figures/demo_sintetico.png)

O projeto nasceu de um piloto de cadastro imobiliário: dados polígonos de edificações já extraídos por um fornecedor de
IA, quantos pavimentos cada uma tem e como é cada pavimento em planta? O repositório traz o pipeline reutilizável, a
ferramenta de QGIS usada na validação humana e um relato honesto do que funcionou e do que não funcionou em dados reais
(em `docs/`). Não há dados de cliente aqui; uma cena sintética exercita todo o pipeline.

## Pipeline

```mermaid
flowchart LR
    A[LiDAR .laz] --> B[MDT dos pontos de solo]
    A --> C[MDS / nMDS dos pontos de edificação]
    B --> D[altura por polígono]
    C --> D
    F[polígonos das edificações] --> D
    D --> E[pavimentos = arredonda de altura - 0,5 sobre 3 m]
    D --> T[triagem contra uma 2a fonte de altura]
    C --> L[um polígono por pavimento]
    F --> L
    E --> L
    P[panoramas 360] --> V[vistas de fachada para contagem humana]
    V --> H[contagens humanas]
    H --> R[avaliação / calibração]
    E --> R
```

## Os modelos, desenhados

Cada etapa do pipeline produz um modelo; as figuras abaixo vêm de uma cena sintética
(`python exemplos/modelos_digitais.py`) e estão explicadas em [docs/modelos.md](docs/modelos.md).

![Cadeia de modelos: nuvem, MDT, MDS, nMDS, altura por polígono, pavimentos e polígono por pavimento](docs/figures/08_cadeia_de_modelos.png)

| MDT, MDS e nMDS | Modelo 3D por pavimento |
|---|---|
| ![MDT, MDS e nMDS](docs/figures/02_mdt_mds_nmds.png) | ![Modelo 3D](docs/figures/05_modelo_3d.png) |

![Corte: terreno, superfície e pavimentos](docs/figures/06_perfil_corte.png)

## O que o piloto mostrou (50 ha, ~2.500 edificações, 475 contagens humanas)

* Altura mediana do telhado (LiDAR) → pavimentos: **70,5% de acerto exato e 97,9% com erro de até 1 pavimento**. Só a
  altura chega a ~70%, porque as alturas de telhado de números diferentes de pavimentos se sobrepõem.
* **Não ajudaram** (validação cruzada): recalibrar a regra, MDS feito com todos os pontos, altura da borda do telhado,
  altura de DSM do fornecedor, redes neurais (ImageNet e ajuste fino) na fachada e detecção de janelas e sacadas sem
  treino.
* **Ajudou**: a **triagem por concordância** de duas alturas independentes. Nas 64% das edificações em que elas
  concordam, a estimativa acerta 78%; nas outras 36%, só 53%. A revisão humana vai para onde precisa.
* Contar pavimentos fica rápido com a ferramenta certa: vistas centradas na fachada geradas do panorama, independentes
  da estimativa de altura (contagem sem viés), uma tecla por edificação e vista 360° interativa.

Detalhes e tabela completa: [docs/experimentos.md](docs/experimentos.md). Método: [docs/metodo.md](docs/metodo.md).

![Experimentos](docs/figures/experimentos.png)

## Como usar

```bash
pip install -e ".[demo]"            # numpy, scipy, shapely, pandas, geopandas, laspy[lazrs], matplotlib
python exemplos/demo_sintetico.py   # terreno -> alturas -> pavimentos -> polígonos por pavimento (cena sintética)
python -m unittest discover -s tests -v
```

Com dados próprios (polígonos em CRS projetado em metros + LAS/LAZ classificado):

```bash
python -m bfl run --laz area.laz --footprints edificacoes.gpkg --out resultado.gpkg [--labels contagens.csv]
```

O `resultado.gpkg` tem as camadas `buildings` (estatísticas de altura, pavimentos, anexo, confiança), `floors` (um
polígono por pavimento) e, quando há, `candidates` (manchas de LiDAR de edificação sem polígono, para revisão humana). Uso como biblioteca:

```python
import numpy as np
from bfl import Grid, Params, build_dtm, rasterize_footprints, building_height_stats, floors_from_height

p = Params()                                           # 3 m por pavimento, desconto de 0,5 m, células de 0,5 m
grid = Grid.from_bounds(xmin, ymin, xmax, ymax, p.cell)
dtm_grid = Grid.from_bounds(xmin, ymin, xmax, ymax, p.dtm_cell)
dtm = build_dtm(x[cls == 2], y[cls == 2], z[cls == 2], dtm_grid)
ids = np.arange(1, len(poligonos) + 1)
stats = building_height_stats(x, y, z, cls, dtm, dtm_grid, rasterize_footprints(poligonos, ids, grid), grid)
pavimentos = floors_from_height(stats["h_med"])
```

## Estrutura

| Caminho | O quê |
|---|---|
| `src/bfl/` | o pacote: `terrain` (MDT), `heights` (MDS − MDT por polígono), `floors`, `levels` (polígono por pavimento), `triage`, `candidates` (edificações que faltam no conjunto de polígonos), `pano360` (vistas de fachada, casamento com panoramas), `synthetic`, `cli` |
| `exemplos/demo_sintetico.py` | roda tudo numa cena sintética e desenha a figura do topo |
| `exemplos/modelos_digitais.py` | desenha todos os modelos (nuvem, MDT, MDS, nMDS, ids, níveis, 3D, corte, panorama) |
| `tests/` | testes unitários e um teste de ponta a ponta da linha de comando com LAZ/GeoPackage sintéticos |
| `experimentos/` | os experimentos de `docs/experimentos.md` (exigem rótulos e recortes privados) |
| `qgis/validation_panel.py` | painel de QGIS de uma tecla para validar contagens e formas, com vista 360° interativa |
| `docs/` | método, modelos digitais, experimentos, notas sobre os dados e figuras |

## Limites

* O demo sintético valida o *código*; os 96% dele não são acurácia no mundo real.
* A acurácia real depende dos tipos de telhado da área; calibre com algumas centenas de contagens humanas.
* O terreno sob o telhado é interpolado e enviesa a altura em encostas; polígonos sobre chão aberto e casas unidas num
  só polígono distorcem a contagem.
* O painel de QGIS mantém a interface e os nomes de campo originais em português.

## Licença

MIT (veja `LICENSE`).
