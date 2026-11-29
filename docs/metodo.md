# Método

Como a altura das edificações e o número de pavimentos são obtidos, e por que cada escolha foi feita. Os números
citados vêm de um piloto de campo de 50 ha numa cidade brasileira (cerca de 2.500 polígonos de edificação, LiDAR
com ~17 pts/m², ortofoto de 5 cm e imagens de rua 360°); a avaliação completa está em
[experimentos.md](experimentos.md).

## 1. Modelos de superfície e de terreno (MDS / MDT)

| Modelo | Feito com | Célula | Observações |
|---|---|---|---|
| MDT (terreno) | pontos de solo (ASPRS 2): média por célula, interpolação linear nos vazios, suavização gaussiana leve | 1,0 m | Sob um telhado não há pontos de solo, então o terreno ali é **interpolado**. Em encostas essa é a principal fonte de erro de altura (no piloto, o terreno interpolado sob os polígonos ficou ~1,3 m abaixo do anel ao redor). |
| MDS (superfície) | ponto de edificação mais alto por célula, menos o terreno (um nMDS) | 0,5 m (0,25 m se a densidade permitir) | Usado para os polígonos por pavimento. |

Resolução recomendada: os degraus entre pavimentos têm ~3 m, mas a *borda* de um pavimento superior pede precisão de
decímetros, então 0,25 a 0,5 m para a superfície e 1 m para o terreno bastam. Superfícies mais finas (10 a 15 cm da
fotogrametria) quase só acrescentam ruído para esta tarefa. Seja qual for a origem, use o mesmo CRS projetado, a mesma
grade e o mesmo referencial vertical (altura ortométrica e elipsoidal diferem em dezenas de metros no Brasil e
estragam MDS − MDT sem avisar).

## 2. Altura por polígono

Para cada polígono: pegar os pontos de edificação que caem dentro dele (por um raster de ids), calcular a altura de cada
ponto acima do terreno e guardar a **mediana** (`h_med`), mais p90, máximo, desvio e densidade de pontos.

* A mediana, e não o máximo: antenas, caixas d'água e platibandas inflam o máximo.
* Um MDS independente feito com *todos* os pontos (sem classificação) deu alturas dentro de 1 m para 96% dos polígonos
  (diferença mediana de 0,07 m), então a qualidade da classificação não é o gargalo.

## 3. Pavimentos a partir da altura

```
pavimentos = limita(arredonda((h_med - 0,5) / 3,0), 1, 6)      anexo se h_med < 2,2 m (ainda conta 1)
```

`h_med` é a altura do *telhado*, então um desconto de base/telhado faz parte da regra. O ajuste às contagens humanas
deu algo como **1 m de telhado + 2,7 m por pavimento**; as alturas medianas de telhado para 1/2/3/4 pavimentos reais
foram 4,0 / 6,3 / 8,9 / 11,7 m. Uma regra rígida de "nenhum pavimento acima de 3 m" (`ceil(h/3)`) superconta muito (37%
de acerto exato) a menos que se desconte ~2 m antes, o que a transforma de volta na regra acima. Recalibrar os dois
números por validação cruzada não superou os padrões.

`confidence` é um sinal grosseiro a partir da área do polígono, da densidade de pontos e da dispersão da altura
(p90 − mediana).

## 4. Um polígono por pavimento

O nível 1 é o próprio polígono. Para cada nível superior:

1. Converter o nMDS de edificação dentro do polígono em um nível por célula com a mesma regra, limitado ao número de
   pavimentos da edificação; preencher buracos com a mediana da edificação e suavizar com um filtro de mediana de 2,5 m.
2. Vetorizar as células com nível ≥ k (caixas por sequência de linha + união), fechar pequenos vazios (buffer +0,6/−0,6 m),
   simplificar e recortar pelo polígono e pelo nível de baixo (os níveis são aninhados).
3. Se a mancha cobre ≥ 90% do nível de baixo, copiar a geometria dele. Senão, **alinhar o corte aos eixos do polígono**:
   um retângulo no referencial rotacionado do polígono se ele preenche bem a mancha (≥ 80%), ou a mancha com os vértices
   ajustados a uma grade de 25 cm nesse referencial.
4. Descartar manchas < 6 m²; marcar como `partial` os níveis que cobrem < 85% do térreo.

**Perfil de campo.** Os limites acima (0,90 para copiar o nível de baixo, 0,85 para `partial`) são os padrões
conservadores de `Params()`. No piloto, a revisão humana discordou do status parcial/completo em 76% dos níveis
desenhados como parciais; `Params.perfil_campo()` usa 0,5 nos dois limites (um nível que cobre pelo menos metade do de
baixo é desenhado como completo e só abaixo disso é "parcial"). Com ele, os níveis parciais do piloto caíram de 249 para
36. Os padrões continuam os do método geral; o perfil de campo é uma calibração com julgamento humano.

Exigência do campo: os polígonos devem seguir o formato do polígono já vetorizado, então todo nível é derivado dele e
recortado por ele.

Limitação conhecida: quando o último pavimento é parcial e cobre cerca de metade do polígono ou menos, a *mediana* da
altura cai no telhado de baixo e a contagem fica um pavimento abaixo (aparece também no demo sintético).

## 5. Imagens de rua 360° (validação, não previsão)

Os panoramas são casados com os polígonos (o panorama mais próximo, a 5 a 40 m, cuja linha de visada não é bloqueada por
outro polígono) e gera-se uma vista em retrato centrada na fachada: o `yaw` é o centro da fachada voltada para a rua e o
campo de visão cobre do chão até 16 m **independentemente da estimativa de altura**, para a pessoa que conta não ser
enviesada por ela. Uma pessoa conta os pavimentos; essas contagens são os rótulos de todos os números da avaliação.
`bfl.pano360` implementa a projeção, os parâmetros da vista e o casamento; `qgis/validation_panel.py` é o painel de
QGIS de uma tecla usado na contagem.

## 6. Triagem por concordância de duas fontes de altura

As alturas de duas fontes independentes (LiDAR e uma altura de "topo da edificação" de um produto DSM do fornecedor)
concordam quando a do fornecedor fica 0,5 a 3,5 m acima da mediana do telhado. As edificações que concordam são
`confiavel` e as demais `revisar`. No piloto: confiáveis = 64% das edificações com 78% de acerto exato; revisar = 36%
com 53%. A triagem não muda nenhuma estimativa; ela diz à equipe de revisão onde olhar primeiro.

## 7. Edificações que faltam no conjunto de polígonos

`bfl.candidates.find_unmapped_buildings` procura células com pontos de edificação (≥ 2 por célula) fora de qualquer polígono
(com folga de 1,5 m para beirais), limpa a máscara (fechamento e abertura morfológicos), agrupa em manchas ≥ 15 m² e as
classifica pela altura mediana, pela estabilidade da altura e pela parcela de pontos de edificação:
`provavel`, `duvidosa` ou `ruido`. No piloto só cerca de 5 em cada 8 "prováveis" eram edificações reais, então a saída é
só para revisão humana. No teste sintético (4 prédios escondidos do conjunto) as 4 manchas são achadas e nenhuma sobra.

## 8. Onde falha

* Só a altura não separa os pavimentos: as faixas de altura de telhado se sobrepõem entre as classes (percentis 10 a 90;
  1 pavimento: 2,3–6,7 m; 2: 5,2–8,5 m; 3: 6,9–11 m), o que limita o acerto exato a cerca de 70%.
* Terreno interpolado sob os polígonos em encostas; polígonos desenhados sobre chão aberto (cerca de 5% da área dos
  polígonos tinha < 50% de cobertura de pontos de edificação); polígonos que juntam duas casas; edificações que faltam
  no conjunto de polígonos.
