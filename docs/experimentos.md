# Experimentos e resultados

Todos os números abaixo são **resultados registrados de um piloto de campo**: uma área de 50 ha de uma cidade
brasileira, ~2.500 polígonos de edificação de um fornecedor comercial de extração por IA, LiDAR aerotransportado
(~17 pts/m²), ortofoto de 5 cm e imagens de rua 360°. As contagens de pavimentos usadas como verdade foram feitas por uma
pessoa olhando a fachada nas imagens 360° (475 edificações ao final do piloto). Os dados não podem ser redistribuídos,
então estes números não são reproduzíveis a partir deste repositório; o código é (veja `exemplos/demo_sintetico.py` e
`tests/`).

As amostras são pequenas (cerca de 350 a 475 edificações rotuladas), então diferenças de 2 a 3 pontos estão dentro do
ruído.

## Resultado principal

| Estimativa | Exato | Até 1 pavimento | n |
|---|---|---|---|
| `arredonda((h_med − 0,5) / 3)` (mediana da altura do telhado, LiDAR) | **70,5%** | **97,9%** | 475 |

## O que não melhorou a contagem de pavimentos

| Ideia | Resultado | Leitura |
|---|---|---|
| Recalibrar desconto e altura do pavimento (CV 5 dobras) | ≈ 69% exato | os padrões já estão perto do ótimo |
| Regra rígida "no máximo 3 m por pavimento": `ceil(h / 3)` | 37,4% (63,9% com desconto de 1 m; 69,0% com 2 m) | o que importa é o desconto, não os 3 m |
| MDS de *todos* os pontos (sem classificação) em vez dos pontos de edificação | 67,5% contra 69,4%; alturas dentro de 1 m em 96% dos polígonos | a classificação não é o gargalo |
| Altura da borda do telhado / quartil inferior do telhado / média da borda e da mediana | 70,9% / 71,7% / 73,2% contra 71,3% (n = 474) | dentro do ruído |
| Altura do "topo da edificação" do fornecedor no lugar do LiDAR | 66,1% contra 71,4% (CV, n = 475); média das duas 71,4% | sem ganho; útil como conferência independente |
| Embeddings da ResNet50 (ImageNet, congelada) da fachada + regressão logística | 50–54% (54–57% com altura) contra 69,1% | características genéricas não contam pavimentos |
| ResNet50 com ajuste fino (fachada + altura), CV 5 dobras | 63,8% contra 69,1% (n = 356) | poucos rótulos |
| Detecção de janelas/sacadas sem treino (Grounding DINO tiny) → fileiras de janelas | só fileiras 35,3%; características sozinhas ~50%; altura + características 65,9% contra só altura 66,2% contra regra 67,9% (n = 405) | portões, fachadas cegas e vizinhas atrapalham a contagem de fileiras |

Por que a altura para perto de 70%: as alturas de telhado de números diferentes de pavimentos se sobrepõem (altura
mediana do telhado por pavimentos reais: 4,0 / 6,3 / 8,9 / 11,7 m para 1 / 2 / 3 / 4). Telhado inclinado, platibanda e
térreo alto levam a edificação para o outro lado do limite de uma classe.

## O que funcionou: triagem por concordância de duas fontes de altura

| Grupo | Edificações | Parcela | Exato | Até 1 |
|---|---|---|---|---|
| confiável (altura do fornecedor − LiDAR entre 0,5 e 3,5 m, sem marca de incerteza) | 1.615 | 64% | **78,2%** | 99,1% |
| revisar | 913 | 36% | **53,1%** | 95,2% |

(acerto medido nas 330 / 145 edificações que tinham contagem humana). A faixa de 0,5 a 3,5 m foi escolhida olhando as
mesmas contagens, então a diferença é um pouco otimista; outras faixas (0–4, 1–3, 0,5–3 m) mostram o mesmo padrão
(confiáveis 73–81%, revisar 41–68%). Serve para mandar a equipe de revisão primeiro às edificações duvidosas.

## Validação da classificação do LiDAR contra os polígonos

* 94,0% dos pontos dentro dos polígonos são de edificação; 84,3% de todos os pontos de edificação caem dentro de um
  polígono (o resto é principalmente beiral/borda e alguns prédios não mapeados).
* 6,5% dos pontos de edificação estão < 1 m acima do terreno (13% < 2 m): base de parede/beiral; a mediana é robusta a eles.
* 159 polígonos (6,3%, 4,8% da área) têm < 50% das células cobertas por pontos de edificação: em geral polígonos
  desenhados sobre quintais e chão aberto.
* Conferência visual de 12 recortes com os pontos coloridos por classe sobre a ortofoto: telhados, lajes e painéis solares
  são edificação, ruas são solo, árvores são vegetação, carros são não classificados. Nenhum erro sistemático visto.

## Completar o conjunto de polígonos

Pontos LiDAR de edificação sem polígono (fora de uma folga de 1,5 m): 151 manchas ≥ 15 m² (7.700 m², cerca de 3% da área
dos polígonos). Por altura, forma e cor foram separadas em 42 prováveis / 67 duvidosas / 42 ruído; em 24 manchas
inspecionadas, cerca de 5 de 8 das "prováveis" eram pequenas edificações ou extensões de telhado reais, e as
"duvidosas" eram em geral carros e vegetação. A seleção automática não é precisa o bastante para incluir edificações
sem revisão.

## Formas dos polígonos por pavimento (revisão humana de 429 edificações)

65% (277) foram julgadas corretas. A reclamação mais comum (31%, 134 edificações) foi o status parcial/completo de um
nível superior; as outras foram polígonos que juntam duas casas (9), contorno ruim (7) e nível faltando/sobrando (2).
Subir o limite de "completo" só troca um erro por outro (num subconjunto anterior, um limite de 0,70 corrigiu 26 de 84
casos marcados e estragou 20 de 142 bons), então não é um problema de limiar.

### O que o "parcial errado" revelou

Em 352 edificações com nível 2 avaliadas como "ok" ou "parcial errado" (132 marcadas), interpretando a marca como "o
status parcial/completo desenhado está errado, em qualquer sentido": dos 105 níveis desenhados como parciais, 80 (76%)
foram marcados; dos 247 desenhados como completos, 52 (21%). Um limiar único baixo (tratar como completo quase tudo, parcial
só abaixo de ~50% do térreo) concorda com 78% das avaliações, contra 62,5% com o limiar atual de 85%. É uma pista (mesmas
amostras usadas para escolher o limiar, e a leitura da marca é uma interpretação), não uma garantia: os padrões
do pacote continuam em 0,90 / 0,85 e a pista foi aplicada como um perfil à parte, `Params.perfil_campo()` (0,5 / 0,5), com o qual os níveis parciais do piloto caíram de 249 para 36.

## Reproduzindo os experimentos

`experimentos/` tem os scripts (exigem um CSV de rótulos e recortes de fachada, veja [dados.md](dados.md)):

```
python experimentos/03_fontes_de_altura.py --labels rotulos.csv       # fontes de altura, regra calibrada + CV
python experimentos/01_embeddings_congelados.py --labels rotulos.csv --crops recortes/
python experimentos/02_deteccao_janelas.py  --labels rotulos.csv --crops recortes/
```
