# Dados

Nenhum dado real é distribuído: o LiDAR, a ortofoto, as imagens 360° e os polígonos do fornecedor pertencem a um projeto
de cliente. `bfl.synthetic.make_scene` gera uma cena com pavimentos conhecidos para o demo e para os testes.

## Entradas do pipeline (`python -m bfl run ...`)

| Entrada | Formato | Requisitos |
|---|---|---|
| Polígonos das edificações | qualquer vetor que o GeoPandas leia | CRS projetado em metros; um polígono por edificação |
| LiDAR | LAS/LAZ | mesmo CRS dos polígonos; classes de solo (2) e edificação (6) |
| Rótulos (opcional) | CSV `id, pavimentos` | contagens humanas, usadas só para imprimir o acerto |

Saída: um GeoPackage com as camadas `buildings` (polígono + `h_med`, `h_p90`, `h_max`, `h_std`, `n_pts`, `density`,
`floors`, `annex`, `confidence`) e `floors` (um polígono por pavimento: `building_id`, `level`, `floors_total`, `area`,
`area_rel`, `partial`, `base_height`). Os valores de `confidence` são `alta`, `media` e `baixa`.

## Entradas dos experimentos

`rotulos.csv`: `building_id, h_med, h_p90, h_max, area_m2, floors_est, floors_true[, h_vendor, h_edge, h_dsm]`.
`recortes/bid_<id>.jpg`: recortes de fachada (retrato). Não incluídos.

## Entradas do painel de QGIS

Veja o docstring de `qgis/validation_panel.py` para as camadas e campos esperados (nomes em português, herdados do projeto).

## Privacidade

Imagens de rua mostram pessoas, placas de veículos e fachadas de casas. Não publique recortes nem panoramas. Divulgue só
números agregados e mantenha nomes de cliente, coordenadas e caminhos de servidor fora do repositório.
