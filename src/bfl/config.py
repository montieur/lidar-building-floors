"""Parâmetros compartilhados por todo o pipeline."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Params:
    """Os padrões vêm de um piloto de campo; veja docs/metodo.md para saber como cada valor foi escolhido."""

    floor_height: float = 3.0         # m por pavimento usado para converter altura em número de pavimentos
    base_offset: float = 0.5          # m descontados (embasamento/telhado/platibanda) antes de dividir por floor_height
    annex_max_height: float = 2.2     # m: coberturas mais baixas são marcadas como anexo (contam como 1 pavimento)
    max_floors: int = 6               # teto do número de pavimentos
    cell: float = 0.5                 # m, grade usada para alturas e polígonos por pavimento
    dtm_cell: float = 1.0             # m, grade usada para o modelo de terreno
    building_class: int = 6           # classe ASPRS dos pontos de edificação
    ground_class: int = 2             # classe ASPRS dos pontos de solo
    min_upper_area: float = 6.0       # m2: manchas de pavimento superior menores que isso são descartadas
    full_cover_ratio: float = 0.9     # nível que cobre >= esta fração do nível de baixo copia o formato dele
    partial_ratio: float = 0.85       # nível superior que cobre < esta fração do térreo é marcado "parcial"

    @classmethod
    def perfil_campo(cls, **kw):
        """Perfil ajustado ao julgamento humano do piloto de campo: um nível que cobre pelo menos metade do nível de
        baixo é desenhado como completo (copia o formato dele), e só abaixo disso é marcado "parcial". Em 105 níveis
        desenhados como parciais com o padrão (0,85), 80 (76%) foram julgados errados (veja docs/experimentos.md)."""
        base = dict(full_cover_ratio=0.5, partial_ratio=0.5)
        base.update(kw)
        return cls(**base)
