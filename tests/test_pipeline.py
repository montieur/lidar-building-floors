import math
import os
import tempfile
import unittest

import numpy as np
from shapely.geometry import Point, box

from bfl import (build_dsm, Grid, Params, build_dtm, building_height_stats, confidence, cross_validate_rule, floor_level_polygons,
                 floors_from_height, is_annex, ndsm_building_grid, rasterize_footprints, triage_by_agreement)
from bfl.candidates import find_unmapped_buildings
from bfl.evaluation import accuracy, confusion, level_iou
from bfl.pano360 import equirect_to_perspective, facade_view, match_panos
from bfl.synthetic import make_scene
from bfl.triage import summarize


def run_scene(seed=1):
    s = make_scene(seed=seed)
    p = Params()
    b = s.bounds
    g = Grid.from_bounds(b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5, p.cell)
    dg = Grid.from_bounds(b[0] - 5, b[1] - 5, b[2] + 5, b[3] + 5, p.dtm_cell)
    gm = s.cls == 2
    dtm = build_dtm(s.x[gm], s.y[gm], s.z[gm], dg)
    ids = np.arange(1, len(s.footprints) + 1)
    ras = rasterize_footprints(s.footprints, ids, g)
    st = building_height_stats(s.x, s.y, s.z, s.cls, dtm, dg, ras, g)
    return s, p, g, dg, dtm, ids, ras, st


class FloorRule(unittest.TestCase):
    def test_rule(self):
        self.assertEqual(floors_from_height([2.0, 3.4, 6.5, 9.2, 12.0, 40.0]).tolist(), [1, 1, 2, 3, 4, 6])

    def test_annex_and_nan(self):
        self.assertEqual(is_annex([1.0, 2.2, 5.0]).tolist(), [True, False, False])
        self.assertEqual(floors_from_height([np.nan]).tolist(), [1])

    def test_confidence(self):
        c = confidence([50, 15, 5], [10, 3, 1], [1.0, 1.0, 1.0])
        self.assertEqual(c.tolist(), ["alta", "media", "baixa"])

    def test_cross_validation_runs(self):
        rng = np.random.default_rng(0)
        truth = rng.integers(1, 5, 200)
        h = truth * 3.0 + 0.5 + rng.normal(0, 0.4, 200)
        self.assertGreater(cross_validate_rule(h, truth), 0.8)


class Terrain(unittest.TestCase):
    def test_dtm_recovers_plane_under_hole(self):
        rng = np.random.default_rng(0)
        x, y = rng.uniform(0, 100, 40000), rng.uniform(0, 100, 40000)
        hole = (x > 40) & (x < 60) & (y > 40) & (y < 60)
        x, y = x[~hole], y[~hole]
        z = 10 + 0.1 * x + 0.05 * y
        grid = Grid.from_bounds(0, 0, 100, 100, 1.0)
        dtm = build_dtm(x, y, z, grid, smooth_sigma=0.5)
        self.assertLess(abs(grid.sample(dtm, [50.0], [50.0])[0] - (10 + 5 + 2.5)), 0.3)


class Heights(unittest.TestCase):
    def test_floor_counts_on_synthetic_scene(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene()
        truth = np.array([t["floors"] for t in s.truth])[st.index.values - 1]
        acc = accuracy(floors_from_height(st["h_med"].values), truth)
        self.assertGreater(acc["exact"], 0.9)
        self.assertEqual(acc["within_1"], 1.0)

    def test_dsm_is_never_below_the_terrain(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene()
        dsm = build_dsm(s.x, s.y, s.z, dg)
        self.assertFalse(np.isnan(dsm).any())
        self.assertGreater(float(np.mean(dsm >= dtm - 0.3)), 0.99)
        self.assertGreater(float(np.nanmax(dsm - dtm)), 5.0)        # há telhados e árvores acima do terreno

    def test_dsm_gap_filling_is_limited(self):
        g = Grid.from_bounds(0, 0, 10, 10, 1.0)
        x, y, z = np.array([1.5, 2.5]), np.array([5.5, 5.5]), np.array([30.0, 31.0])
        d = build_dsm(x, y, z, g, max_gap=2.0)
        self.assertEqual(float(d[4, 1]), 30.0)                       # a 1 célula de um ponto: preenchida
        self.assertTrue(np.isnan(d[0, 9]))                           # longe de qualquer ponto: continua NaN
        self.assertFalse(np.isnan(build_dsm(x, y, z, g)).any())      # sem limite: tudo preenchido

    def test_ndsm_has_roofs(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene()
        nd = ndsm_building_grid(s.x, s.y, s.z, s.cls, dtm, dg, g)
        self.assertGreater(np.nanmax(nd), 5.0)
        self.assertTrue(np.isnan(nd[ras == 0]).mean() > 0.5)


class Levels(unittest.TestCase):
    def test_levels_nested_and_shaped_like_the_footprint(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene()
        floors = np.array([floors_from_height(st["h_med"].get(i, np.nan)) for i in ids]).ravel()
        nd = ndsm_building_grid(s.x, s.y, s.z, s.cls, dtm, dg, g)
        lv = floor_level_polygons(s.footprints, ids, nd, ras, g, floors)
        self.assertEqual(sum(r["level"] == 1 for r in lv), len(ids))
        by = {}
        for r in lv:
            by.setdefault(r["building_id"], {})[r["level"]] = r
        for b, levels in by.items():
            fp = s.footprints[b - 1]
            self.assertAlmostEqual(levels[1]["geometry"].area, fp.area, places=3)
            for k in sorted(levels):
                self.assertLessEqual(k, floors[b - 1])
                self.assertLess(levels[k]["geometry"].difference(fp.buffer(1e-6)).area, 1e-3)   # dentro do polígono
                if k > 1:
                    self.assertLess(levels[k]["geometry"].difference(levels[k - 1]["geometry"].buffer(1e-6)).area, 1e-3)  # aninhado

    def test_partial_top_floor_recovered(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene()
        floors = np.array([floors_from_height(st["h_med"].get(i, np.nan)) for i in ids]).ravel()
        nd = ndsm_building_grid(s.x, s.y, s.z, s.cls, dtm, dg, g)
        lv = floor_level_polygons(s.footprints, ids, nd, ras, g, floors)
        ious = []
        for t in s.truth:
            if t["partial"] and floors[t["building_id"] - 1] == t["floors"]:
                rec = [r for r in lv if r["building_id"] == t["building_id"] and r["level"] == t["floors"]]
                ious.append(level_iou(rec[0]["geometry"], t["top_region"]) if rec else 0.0)
        self.assertTrue(ious)
        self.assertGreater(float(np.mean(ious)), 0.75)


class PerfilCampo(unittest.TestCase):
    def test_nivel_que_cobre_70_por_cento_vira_completo_no_perfil_de_campo(self):
        g = Grid.from_bounds(0, 0, 20, 20, 0.5)
        fp = box(5, 5, 15, 15)
        ids = rasterize_footprints([fp], [1], g)
        X, _ = g.centers()
        nd = np.full(g.shape, np.nan)
        nd[ids == 1] = 3.5                                   # 1 pavimento em todo o polígono
        nd[(ids == 1) & (X < 12)] = 6.5                      # 2 pavimentos em 70% dele
        padrao = [r for r in floor_level_polygons([fp], [1], nd, ids, g, [2]) if r["level"] == 2][0]
        campo = [r for r in floor_level_polygons([fp], [1], nd, ids, g, [2], Params.perfil_campo()) if r["level"] == 2][0]
        self.assertTrue(padrao["partial"])
        self.assertLess(padrao["area_rel"], 0.85)
        self.assertFalse(campo["partial"])
        self.assertAlmostEqual(campo["area_rel"], 1.0, places=3)

    def test_nivel_pequeno_continua_parcial_no_perfil_de_campo(self):
        g = Grid.from_bounds(0, 0, 20, 20, 0.5)
        fp = box(5, 5, 15, 15)
        ids = rasterize_footprints([fp], [1], g)
        X, _ = g.centers()
        nd = np.full(g.shape, np.nan)
        nd[ids == 1] = 3.5
        nd[(ids == 1) & (X < 8)] = 6.5                       # 30% do polígono
        campo = [r for r in floor_level_polygons([fp], [1], nd, ids, g, [2], Params.perfil_campo()) if r["level"] == 2][0]
        self.assertTrue(campo["partial"])
        self.assertLess(campo["area_rel"], 0.5)


class Candidates(unittest.TestCase):
    def test_finds_buildings_missing_from_the_footprints(self):
        s, p, g, dg, dtm, ids, ras, st = run_scene(seed=3)
        hidden = [3, 10, 17, 25]
        keep = [i for i in range(len(s.footprints)) if i not in hidden]
        ras2 = rasterize_footprints([s.footprints[i] for i in keep], np.arange(1, len(keep) + 1), g)
        df = find_unmapped_buildings(s.x, s.y, s.z, s.cls, dtm, dg, ras2, g)
        found = sum(any(r.geometry.intersection(s.footprints[i]).area > 0.3 * s.footprints[i].area for r in df.itertuples())
                    for i in hidden)
        self.assertEqual(found, len(hidden))
        self.assertTrue((df["categoria"] == "provavel").all())
        self.assertEqual(len(find_unmapped_buildings(s.x, s.y, s.z, s.cls, dtm, dg, ras, g)), 0)   # nada falta: nenhuma candidata


class Triage(unittest.TestCase):
    def test_band_and_flag(self):
        t = triage_by_agreement([5, 5, 5, 5], [7, 5.2, 12, 7], flag=[False, False, False, True])
        self.assertEqual(t.tolist(), ["confiavel", "revisar", "revisar", "revisar"])

    def test_summary(self):
        s = summarize(["confiavel", "confiavel", "revisar"], [True, True, False])
        self.assertEqual(s["confiavel"]["accuracy"], 1.0)
        self.assertEqual(s["revisar"]["n"], 1)

    def test_confusion(self):
        c = confusion([1, 2, 2, 5], [1, 2, 3, 4])
        self.assertEqual(int(c.sum()), 4)


class Pano360(unittest.TestCase):
    def test_marker_lands_at_view_centre(self):
        pano = np.zeros((360, 720, 3), dtype=np.uint8)
        yaw, pitch = 30.0, 10.0
        cx = int(((yaw / 360) + 0.5) * 720)
        cy = int((0.5 - pitch / 180) * 360)
        pano[cy - 3:cy + 4, cx - 3:cx + 4] = 255
        view = equirect_to_perspective(pano, yaw, pitch, 60, 120, 160)
        self.assertGreater(view[80, 60].mean(), 200)
        other = equirect_to_perspective(pano, yaw + 90, pitch, 60, 120, 160)
        self.assertLess(other[80, 60].mean(), 10)

    def test_facade_view_yaw_follows_geometry(self):
        fp = box(-4, 10, 4, 20)                                   # ao norte de uma câmera na origem
        self.assertLess(abs(facade_view((0, 0), 0.0, fp)["yaw"]), 5)         # indo para o norte: à frente
        self.assertLess(abs(facade_view((0, 0), 90.0, fp)["yaw"] + 90), 5)   # indo para o leste: a edificação fica à esquerda
        v = facade_view((0, 0), 0.0, fp)
        self.assertGreater(v["pitch"], 0)                                     # olha para cima para incluir os pavimentos

    def test_match_skips_obstructed(self):
        a, b = box(0, 10, 10, 20), box(0, 22, 10, 32)            # b fica atrás de a visto de (5, 0)
        m = match_panos([a, b], [(5, 0), (30, 27)], d_min=5, d_max=40)
        self.assertEqual(m[0][0], 0)
        self.assertEqual(m[1][0], 1)                                           # chega em b pelo lado
        self.assertFalse(m[1][2])


class EndToEnd(unittest.TestCase):
    def test_cli_on_synthetic_files(self):
        try:
            import geopandas as gpd
            import laspy
        except ImportError:
            self.skipTest("geopandas/laspy não instalados")
        from bfl.cli import run
        s = make_scene(seed=2)
        with tempfile.TemporaryDirectory() as d:
            hdr = laspy.LasHeader(point_format=3, version="1.2")
            hdr.offsets = [s.x.min(), s.y.min(), s.z.min()]
            hdr.scales = [0.001, 0.001, 0.001]
            las = laspy.LasData(hdr)
            las.x, las.y, las.z = s.x, s.y, s.z
            las.classification = s.cls.astype(np.uint8)
            laz = os.path.join(d, "scene.laz")
            las.write(laz)
            gdf = gpd.GeoDataFrame({"fid": np.arange(1, len(s.footprints) + 1)}, geometry=s.footprints, crs="EPSG:32725")
            shp = os.path.join(d, "fp.gpkg")
            gdf.to_file(shp, driver="GPKG")
            out = os.path.join(d, "out.gpkg")
            # algumas instalações mínimas de GDAL/PROJ não conseguem criar um CRS; o pipeline em si não precisa dele
            res, lv = run(laz, shp, out, check_crs=gdf.crs is not None)
            self.assertEqual(len(res), len(s.footprints))
            truth = np.array([t["floors"] for t in s.truth])
            self.assertGreater(accuracy(res["floors"].to_numpy(), truth)["exact"], 0.9)
            self.assertGreaterEqual(len(lv), len(res))
            self.assertTrue(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
