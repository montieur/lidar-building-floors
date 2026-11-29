# Modelos digitais do pipeline

Tudo abaixo é desenhado numa cena **sintética** por `exemplos/modelos_digitais.py` (`python exemplos/modelos_digitais.py`),
para mostrar o que cada modelo representa. As figuras ficam em `docs/figures/`.

![Cadeia de modelos](figures/08_cadeia_de_modelos.png)

| Modelo | Sigla em inglês | O que é | Como é feito aqui | Para que serve |
|---|---|---|---|---|
| Nuvem de pontos classificada | point cloud | pontos LiDAR com classe ASPRS (solo 2, vegetação alta 5, edificação 6) | `bfl.io.read_laz_aoi` | matéria-prima de todos os outros |
| **MDT** | DTM | cota do terreno sem construções nem árvores | `bfl.build_dtm`: média dos pontos de solo por célula de 1 m, interpolação nos vazios, suavização | referência de altura zero |
| **MDS** | DSM | cota da superfície (telhados, árvores, terreno) | `bfl.build_dsm`: ponto mais alto de qualquer classe por célula de 0,5 m | forma das coberturas |
| **nMDS** | nDSM / CHM | altura sobre o terreno = MDS − MDT | `bfl.height_above_terrain` / `ndsm_building_grid` | altura de edificações e árvores |
| Raster de ids | – | qual polígono cobre cada célula | `bfl.rasterize_footprints` | liga pontos e células a cada edificação |
| Altura por polígono | – | mediana, p90, máximo e desvio da altura dos pontos de edificação de cada polígono | `bfl.building_height_stats` | estimar pavimentos |
| Pavimentos | – | `arredonda((h_med − 0,5) / 3)` | `bfl.floors_from_height` | contagem por edificação |
| Polígono por pavimento | – | um polígono por nível, aninhados e alinhados aos lados do polígono | `bfl.floor_level_polygons` | forma de cada pavimento |
| Modelo 3D por pavimento | LoD1 por pavimento | os níveis extrudados em blocos de 3 m sobre o MDT | `exemplos/modelos_digitais.py` | visualização/comunicação |
| Perfil (corte) | cross-section | terreno, superfície e pavimentos ao longo de uma linha | `exemplos/modelos_digitais.py` | conferir alturas visualmente |
| Vista de fachada | – | recorte em perspectiva do panorama 360° centrado na fachada | `bfl.pano360` | contagem humana (validação) |

## 1. Nuvem de pontos

![Nuvem de pontos por classe e perfil lateral](figures/01_nuvem_de_pontos.png)

Sob um telhado não há ponto de solo: o LiDAR só vê o telhado. Por isso o terreno sob as edificações é *interpolado*.

## 2. MDT, MDS e nMDS

![MDT, MDS e nMDS](figures/02_mdt_mds_nmds.png)

O MDT é suave (só terreno), o MDS mostra os telhados e as árvores, e a diferença entre os dois (nMDS) é a altura sobre o
terreno. As curvas de nível no MDT têm 1 m.

## 3. Modelos por edificação

![nMDS de edificação, raster de ids e altura por polígono](figures/03_modelos_por_edificacao.png)

O nMDS só com pontos de edificação (esquerda) é a base dos níveis. O raster de ids (centro) liga cada célula ao polígono.
A altura mediana por polígono (direita) é o que vira número de pavimentos.

## 4. Um polígono por pavimento

![Níveis por pavimento](figures/04_niveis_por_pavimento.png)

Cada nível está dentro do anterior. Os níveis parciais (último pavimento menor que o térreo) aparecem recortados com linhas
paralelas aos lados do polígono.

## 5. Modelo 3D

![Modelo 3D por pavimento e MDS em 3D](figures/05_modelo_3d.png)

À esquerda, os pavimentos extrudados em blocos de 3 m sobre o MDT; à direita, o MDS em 3D (as árvores aparecem como
pontas).

## 6. Corte

![Perfil/corte](figures/06_perfil_corte.png)

Ao longo de uma linha que atravessa uma fileira de edificações: o terreno (MDT), a superfície (MDS) e os pavimentos
estimados em blocos de 3 m. A diferença entre o topo do bloco e o MDS é o desconto de 0,5 m para telhado/platibanda e o
telhado de duas águas.

## 7. Panorama 360° e vista de fachada

![Panorama equirretangular e vista da fachada](figures/07_panorama_360.png)

O panorama equirretangular (esquerda, com a frente do veículo no centro) vira uma vista em perspectiva (direita) centrada
na fachada voltada para a rua e cobrindo do chão até 16 m, independentemente da altura estimada, para a contagem humana
não ser enviesada. O panorama desta figura é sintético.
