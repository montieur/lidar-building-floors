"""Linha de comando: polígonos + LAZ -> alturas, pavimentos e um polígono por pavimento (GeoPackage)."""
import argparse

import numpy as np

from .config import Params
from .floors import confidence, floors_from_height, is_annex
from .grid import Grid
from .candidates import find_unmapped_buildings
from .heights import building_height_stats, ndsm_building_grid, rasterize_footprints
from .io import read_laz_aoi
from .levels import floor_level_polygons
from .terrain import build_dtm


def run(laz, footprints, out, layer=None, margin=30.0, params: Params = Params(), labels=None, id_field=None,
        check_crs=True):
    import geopandas as gpd
    import pandas as pd

    gdf = gpd.read_file(footprints, layer=layer).reset_index(drop=True)
    if check_crs and (gdf.crs is None or gdf.crs.is_geographic):
        raise SystemExit("os polígonos precisam estar em um CRS projetado (metros); reprojete antes")
    polys = list(gdf.geometry)
    ids = np.arange(1, len(gdf) + 1)
    b = gdf.total_bounds
    aoi = (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin)
    pts = read_laz_aoi(laz, aoi)
    if len(pts["x"]) == 0:
        raise SystemExit("nenhum ponto LiDAR dentro da área dos polígonos; confira o CRS dos dois arquivos")
    x, y, z, cls = pts["x"], pts["y"], pts["z"], pts["classification"]

    grid = Grid.from_bounds(*aoi, params.cell)
    dtm_grid = Grid.from_bounds(*aoi, params.dtm_cell)
    g = cls == params.ground_class
    dtm = build_dtm(x[g], y[g], z[g], dtm_grid)
    id_raster = rasterize_footprints(polys, ids, grid)
    stats = building_height_stats(x, y, z, cls, dtm, dtm_grid, id_raster, grid, params.building_class)
    res = gdf.copy()
    res["building_id"] = ids
    res = res.merge(stats, left_on="building_id", right_index=True, how="left")
    res["floors"] = floors_from_height(res["h_med"].to_numpy(), params)
    res["annex"] = is_annex(res["h_med"].to_numpy(), params)
    res["confidence"] = confidence(res["area_raster"].fillna(0), res["density"].fillna(0),
                                   (res["h_p90"] - res["h_med"]).fillna(99))
    ndsm = ndsm_building_grid(x, y, z, cls, dtm, dtm_grid, grid, params.building_class)
    levels = floor_level_polygons(polys, ids, ndsm, id_raster, grid, res["floors"].to_numpy(), params)
    lv = gpd.GeoDataFrame(pd.DataFrame(levels).drop(columns="geometry"), geometry=[r["geometry"] for r in levels], crs=gdf.crs)
    cand = find_unmapped_buildings(x, y, z, cls, dtm, dtm_grid, id_raster, grid, params)
    res.to_file(out, layer="buildings", driver="GPKG")
    lv.to_file(out, layer="floors", driver="GPKG")
    if len(cand):
        gpd.GeoDataFrame(cand.drop(columns="geometry"), geometry=list(cand["geometry"]), crs=gdf.crs).to_file(
            out, layer="candidates", driver="GPKG")
    print(f"{len(res)} edificações, {len(lv)} polígonos de pavimento, {len(cand)} candidatas sem polígono -> {out}")
    if labels:
        lab = pd.read_csv(labels)
        key = id_field or "building_id"
        j = res[[key, "floors"]].merge(lab.rename(columns={lab.columns[0]: key, lab.columns[1]: "truth"}), on=key)
        from .evaluation import accuracy
        print("acerto contra as contagens:", accuracy(j["floors"].to_numpy(), j["truth"].to_numpy()))
    return res, lv


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bfl", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="roda o pipeline")
    r.add_argument("--laz", required=True)
    r.add_argument("--footprints", required=True, help="qualquer vetor que o GeoPandas leia (CRS projetado em metros)")
    r.add_argument("--layer")
    r.add_argument("--out", required=True, help="GeoPackage de saída (camadas: buildings, floors, candidates)")
    r.add_argument("--labels", help="CSV opcional (id, pavimentos) para calcular o acerto")
    r.add_argument("--id-field", help="coluna dos polígonos que casa com os ids do CSV (padrão: número da linha, a partir de 1)")
    r.add_argument("--floor-height", type=float, default=Params.floor_height)
    r.add_argument("--base-offset", type=float, default=Params.base_offset)
    a = ap.parse_args(argv)
    try:                                     # consoles do Windows costumam usar cp1252
        import sys
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    params = Params(floor_height=a.floor_height, base_offset=a.base_offset)
    run(a.laz, a.footprints, a.out, a.layer, params=params, labels=a.labels, id_field=a.id_field)


if __name__ == "__main__":
    main()
