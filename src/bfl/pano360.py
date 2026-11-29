"""Panoramas 360° de rua: vistas em perspectiva centradas na fachada e casamento entre panorama e edificação.

Convenções: o panorama é equirretangular com a direção de deslocamento do veículo no centro da imagem;
`yaw` é o ângulo em graus à direita dessa direção e `pitch` o ângulo em graus acima do horizonte.
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree


def wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def equirect_to_perspective(pano: np.ndarray, yaw: float, pitch: float, hfov: float, out_w: int = 480, out_h: int = 640):
    """Vista retilínea de uma imagem equirretangular (H, W, 3), com interpolação bilinear."""
    hp, wp = pano.shape[:2]
    u, v = np.meshgrid(np.arange(out_w) - out_w / 2 + 0.5, np.arange(out_h) - out_h / 2 + 0.5)
    f = (out_w / 2) / math.tan(math.radians(hfov) / 2)
    p = math.radians(pitch)
    y2 = v * math.cos(p) - f * math.sin(p)
    z2 = v * math.sin(p) + f * math.cos(p)
    lon = np.arctan2(u, z2) + math.radians(yaw)
    lat = np.arcsin(-y2 / np.sqrt(u * u + y2 * y2 + z2 * z2))
    mx = ((lon / (2 * math.pi) + 0.5) % 1.0) * wp - 0.5
    my = (0.5 - lat / math.pi) * hp - 0.5
    x0 = np.floor(mx).astype(int)
    y0 = np.floor(my).astype(int)
    fx, fy = (mx - x0)[..., None], (my - y0)[..., None]
    x1, x0 = (x0 + 1) % wp, x0 % wp
    y1, y0 = np.clip(y0 + 1, 0, hp - 1), np.clip(y0, 0, hp - 1)
    img = (pano[y0, x0] * (1 - fx) * (1 - fy) + pano[y0, x1] * fx * (1 - fy)
           + pano[y1, x0] * (1 - fx) * fy + pano[y1, x1] * fx * fy)
    return img.astype(pano.dtype)


def facade_view(pano_xy, heading_deg, footprint, cam_height=2.3, top_height=16.0, aspect=850 / 640, min_dist=3.5):
    """yaw/pitch/campo de visão horizontal que centralizam a fachada voltada para a rua do polígono `footprint` e
    cobrem do chão até `top_height` metros, independentemente de qualquer estimativa de altura (para a contagem
    humana não ser enviesada por ela)."""
    pts = np.asarray(shapely.segmentize(footprint.exterior, 0.5).coords)
    dx, dy = pts[:, 0] - pano_xy[0], pts[:, 1] - pano_xy[1]
    dist = np.hypot(dx, dy)
    bearing = np.degrees(np.arctan2(dx, dy)) % 360.0            # sentido horário a partir do norte
    dmin, dmax = dist.min(), dist.max()
    near = dist <= dmin + max(3.0, 0.35 * (dmax - dmin))         # a fachada voltada para a câmera
    rel = wrap180(bearing - heading_deg)
    r0 = rel[np.argmin(dist)]
    off = wrap180(rel[near] - r0)
    lo, hi = off.min(), off.max()
    yaw, span = wrap180(r0 + (lo + hi) / 2), hi - lo
    dn = max(dmin, min_dist)
    top = math.degrees(math.atan2(top_height - cam_height, dn))
    bot = math.degrees(math.atan2(-cam_height, dn))
    need = (top - bot) + 6.0
    hfov_for_height = 2 * math.degrees(math.atan(math.tan(math.radians(need / 2)) / aspect))
    hfov = float(np.clip(max(span + 18.0, hfov_for_height), 62.0, 100.0))
    vfov = 2 * math.degrees(math.atan(math.tan(math.radians(hfov / 2)) * aspect))
    pitch = (top + bot) / 2
    if vfov < need:                                              # não cabe tudo: prioriza o topo (os pavimentos)
        pitch = top - vfov / 2 + 3.0
    return {"yaw": float(yaw), "pitch": float(pitch), "hfov": hfov, "distance": float(dmin)}


def match_panos(footprints, pano_xy, d_min=5.0, d_max=40.0):
    """Panorama mais próximo de cada polígono cuja linha de visada até o centroide não é bloqueada por outro
    polígono. Devolve (índice do panorama, distância, obstruído) por polígono; índice -1 se não houver nenhum no alcance."""
    pano_xy = np.asarray(pano_xy, float)
    tree = STRtree(list(footprints))
    pano_tree = STRtree([Point(p) for p in pano_xy])
    out = []
    for i, poly in enumerate(footprints):
        c = poly.centroid
        cand = pano_tree.query(c.buffer(d_max))
        cand = sorted(cand, key=lambda j: math.hypot(pano_xy[j, 0] - c.x, pano_xy[j, 1] - c.y))
        best = None
        for j in cand:
            d = math.hypot(pano_xy[j, 0] - c.x, pano_xy[j, 1] - c.y)
            if d < d_min or d > d_max:
                continue
            line = LineString([tuple(pano_xy[j]), (c.x, c.y)])
            blocked = any(k != i and footprints[k].intersects(line) for k in tree.query(line))
            if not blocked:
                best = (int(j), d, False)
                break
            if best is None:
                best = (int(j), d, True)
        out.append(best if best else (-1, float("nan"), True))
    return out
