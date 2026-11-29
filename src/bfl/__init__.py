"""bfl: altura e pavimentos de edificações a partir de LiDAR (MDT/MDS), polígonos e imagens de rua 360°."""
from .config import Params
from .grid import Grid
from .terrain import build_dtm, height_above_terrain
from .heights import rasterize_footprints, building_height_stats, ndsm_building_grid, build_dsm
from .floors import floors_from_height, is_annex, confidence, calibrate, cross_validate_rule
from .levels import floor_level_polygons
from .triage import triage_by_agreement, summarize
from .candidates import find_unmapped_buildings

__all__ = ["Params", "Grid", "build_dtm", "height_above_terrain", "rasterize_footprints", "building_height_stats",
           "ndsm_building_grid", "build_dsm", "floors_from_height", "is_annex", "confidence", "calibrate", "cross_validate_rule",
           "floor_level_polygons", "triage_by_agreement", "summarize", "find_unmapped_buildings"]
__version__ = "0.1.0"
