"""Painel acoplado do QGIS para validação humana rápida das contagens de pavimentos e das formas dos polígonos por pavimento.

Implementação de referência (interface e nomes de campo em português, herdados do projeto). Rode pelo Console Python do QGIS:

    import os; os.environ["BFL_WORKDIR"] = r"/pasta/com/recortes"; os.environ["BFL_PANO_DIR"] = r"/pasta/dos/panoramas"
    exec(open("qgis/validation_panel.py", encoding="utf-8").read())

Camadas esperadas no projeto: "Piloto_pavimentos" (polígonos com bid, h_med, pav_est, pav_real, forma_val, obs_valid, conf,
anexo, triagem, rel_vendor, dif_alt, pano_arq, pano_yaw, pano_pitch, pano_fov), "Pavimentos_individuais" (polígonos por
pavimento com bid, pav_nivel, parcial), "panos_360" (pontos dos panoramas com o nome do arquivo em "arquivo") e uma camada de
ortofoto cujo nome comece com "ortho"/"Ortofoto". Veja docs/dados.md. Teclas: 1-6 pavimentos, 0 anexo, X não dá para ver,
Enter mantém a contagem, Espaço pula, Backspace volta, O/C/P/N/J julgamento da forma. A caixa "360" transforma a fachada
numa vista interativa do panorama.
"""
import os, random, math
import numpy as np
from PIL import Image
from qgis.core import (QgsProject, QgsFeatureRequest, QgsCoordinateTransform, QgsCoordinateReferenceSystem, QgsRectangle, NULL,
                       QgsMapSettings, QgsMapRendererSequentialJob, QgsPointXY, QgsRasterLayer, QgsField, QgsGeometry, QgsWkbTypes)
from qgis.gui import QgsRubberBand
from qgis.utils import iface
import threading
from qgis.PyQt.QtCore import Qt, QSize, QPointF, QVariant, QTimer
from qgis.PyQt.QtGui import QPixmap, QKeySequence, QPainter, QPen, QColor, QPolygonF, QPainterPath, QImage
from qgis.PyQt.QtWidgets import (QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox, QGridLayout,
                                 QSizePolicy, QButtonGroup)
try:
    from qgis.PyQt.QtWidgets import QShortcut
except Exception:
    from qgis.PyQt.QtGui import QShortcut

WORKDIR = os.environ.get("BFL_WORKDIR", os.getcwd())             # folder holding the facade crops (crops/bid_0001.jpg ...)
CROPS = os.path.join(WORKDIR, "crops")
mw = iface.mainWindow()
old = getattr(mw, "_validador", None)
if old is not None:
    try:
        old.cleanup(); old.close(); old.deleteLater()
    except Exception:
        pass

FORMAS = [("ok", "O  forma OK"), ("contorno", "C  contorno ruim"), ("parcial", "P  parcial errado"),
          ("nivel", "N  falta/sobra nivel"), ("junto", "J  poligono c/ 2+ casas")]

PANO_DIR = os.environ.get("BFL_PANO_DIR", "")                    # folder with the equirectangular panoramas (.jpg)
_PANOS = {}
_GRID = {}

def load_pano(arq):
    """Carrega o pano 360 em 1/4 da resolucao (decodificacao rapida do JPEG) e guarda poucos em cache."""
    if arq in _PANOS: return _PANOS[arq]
    im = Image.open(os.path.join(PANO_DIR, arq)); im.draft("RGB", (im.width // 4, im.height // 4))
    a = np.asarray(im.convert("RGB"))
    if len(_PANOS) >= 4: _PANOS.pop(next(iter(_PANOS)))
    _PANOS[arq] = a; return a

def render_view(a, yaw, pitch, fov, Wo=480, Ho=640):
    """Vista em perspectiva do pano equiretangular. yaw>0 = direita da frente do veiculo; pitch>0 = olha para cima."""
    Hp, Wp = a.shape[:2]
    if (Wo, Ho) not in _GRID:
        u, v = np.meshgrid(np.arange(Wo) - Wo / 2 + 0.5, np.arange(Ho) - Ho / 2 + 0.5); _GRID[(Wo, Ho)] = (u.astype(np.float32), v.astype(np.float32))
    u, v = _GRID[(Wo, Ho)]
    f = (Wo / 2) / math.tan(math.radians(fov) / 2); p = math.radians(pitch)
    y2 = v * math.cos(p) - f * math.sin(p); z2 = v * math.sin(p) + f * math.cos(p)
    n = np.sqrt(u * u + y2 * y2 + z2 * z2)
    lon = np.arctan2(u, z2) + math.radians(yaw); lat = np.arcsin(-y2 / n)
    mx = ((lon / (2 * math.pi) + 0.5) % 1.0) * Wp - 0.5; my = (0.5 - lat / math.pi) * Hp - 0.5
    x0 = np.floor(mx).astype(np.int32); y0 = np.floor(my).astype(np.int32); fx = (mx - x0)[..., None]; fy = (my - y0)[..., None]
    x1 = (x0 + 1) % Wp; x0 = x0 % Wp; y1 = np.clip(y0 + 1, 0, Hp - 1); y0 = np.clip(y0, 0, Hp - 1)
    out = (a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x1] * fx * (1 - fy) + a[y1, x0] * (1 - fx) * fy + a[y1, x1] * fx * fy)
    return np.ascontiguousarray(out.astype(np.uint8))

def project_dir(yaw, pitch, fov, yaw0, pitch0, Wo=480, Ho=640):
    """Posicao (px) na vista da direcao (yaw0, pitch0) do pano; None se estiver atras da camera."""
    f = (Wo / 2) / math.tan(math.radians(fov) / 2); p = math.radians(pitch)
    lon = math.radians(yaw0 - yaw); lat = math.radians(pitch0)
    x = math.cos(lat) * math.sin(lon); z2 = math.cos(lat) * math.cos(lon); y2 = -math.sin(lat)
    v = y2 * math.cos(p) + z2 * math.sin(p); z = -y2 * math.sin(p) + z2 * math.cos(p)
    if z <= 1e-6: return None
    return Wo / 2 + f * x / z, Ho / 2 + f * v / z

class View360(QLabel):
    """Rotulo de imagem com modo 360 interativo: arrastar = girar, roda = zoom, duplo clique = reiniciar."""
    WO, HO = 480, 640
    def __init__(self):
        super().__init__("sem imagem"); self.mode = False; self.arr = None; self.ring = True; self.target = None
        self.base = (0.0, 0.0, 80.0); self.st = [0.0, 0.0, 80.0]; self._p = None
        self.setFocusPolicy(Qt.ClickFocus)
        self._tm = QTimer(self); self._tm.setSingleShot(True); self._tm.timeout.connect(lambda: self.paintv(False))

    def set_pano(self, a, yaw, pitch, fov, target, ring):
        self.arr = a; self.base = (yaw, pitch, fov); self.st = [yaw, pitch, fov]; self.target = target; self.ring = ring; self.mode = True
        self.setCursor(Qt.OpenHandCursor); self.paintv()

    def leave360(self):
        self.mode = False; self.unsetCursor()

    def reset(self):
        if self.mode: self.st = list(self.base); self.paintv()

    def paintv(self, fast=False):
        if self.arr is None: return
        yaw, pitch, fov = self.st
        Wo, Ho = (self.WO // 2, self.HO // 2) if fast else (self.WO, self.HO)      # durante o arraste: metade da resolucao
        a = render_view(self.arr, yaw, pitch, fov, Wo, Ho)
        img = QImage(a.data, Wo, Ho, 3 * Wo, QImage.Format_RGB888).copy()
        if self.ring and self.target is not None:
            pos = project_dir(yaw, pitch, fov, self.target[0], self.target[1], Wo, Ho)
            s = Wo / self.WO
            if pos is not None and -30 < pos[0] < Wo + 30 and -30 < pos[1] < Ho + 30:
                pt = QPainter(img); pt.setRenderHint(QPainter.Antialiasing); c = QPointF(pos[0], pos[1])
                for cor, larg, r in ((QColor(255, 255, 255), 9 * s, 24 * s), (QColor(230, 20, 20), 5 * s, 24 * s)):
                    pt.setPen(QPen(cor, larg)); pt.setBrush(Qt.NoBrush); pt.drawEllipse(c, r, r)
                pt.setPen(Qt.NoPen); pt.setBrush(QColor(255, 255, 255)); pt.drawEllipse(c, 8 * s, 8 * s)
                pt.setBrush(QColor(230, 20, 20)); pt.drawEllipse(c, 5 * s, 5 * s); pt.end()
        mode = Qt.FastTransformation if fast else Qt.SmoothTransformation
        self.setPixmap(QPixmap.fromImage(img).scaled(self.size(), Qt.KeepAspectRatio, mode))

    def _depois(self):
        self._tm.start(180)       # volta a resolucao total quando para de mexer

    def mousePressEvent(self, e):
        if self.mode:
            self._p = e.pos(); self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.mode and self._p is not None:
            shown_w = min(self.width(), self.height() * self.WO / self.HO); deg = self.st[2] / max(shown_w, 1)
            dx, dy = e.pos().x() - self._p.x(), e.pos().y() - self._p.y(); self._p = e.pos()
            self.st[0] = (self.st[0] - dx * deg + 180) % 360 - 180
            self.st[1] = max(-60.0, min(85.0, self.st[1] + dy * deg)); self.paintv(True); self._depois()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._p = None
        if self.mode: self.setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        if not self.mode: return super().wheelEvent(e)
        k = 0.88 if e.angleDelta().y() > 0 else 1 / 0.88
        self.st[2] = max(28.0, min(115.0, self.st[2] * k)); self.paintv(True); self._depois()

    def mouseDoubleClickEvent(self, e):
        if self.mode: self.reset()
        else: super().mouseDoubleClickEvent(e)

class Validador(QDockWidget):
    def __init__(self):
        super().__init__("Validacao de pavimentos e forma", mw)
        self.setObjectName("ValidadorPavimentos")
        self.p = QgsProject.instance()
        L = {l.name(): l for l in self.p.mapLayers().values()}
        self.lyr = L["Piloto_pavimentos"]; self.pav = L["Pavimentos_individuais"]; self.pn = L["panos_360"]
        if "forma_val" not in self.lyr.fields().names():
            self.lyr.dataProvider().addAttributes([QgsField("forma_val", QVariant.String)]); self.lyr.updateFields()
        self.i_real = self.lyr.fields().indexOf("pav_real"); self.i_obs = self.lyr.fields().indexOf("obs_valid"); self.i_forma = self.lyr.fields().indexOf("forma_val")
        # ortofoto local (rapida) se existir; senao a de rede
        # usa a propria camada do projeto (uma segunda instancia do mesmo raster ficava ~300x mais lenta)
        self.ortho = next((l for n, l in L.items() if n.lower().startswith(("ortho", "ortofoto"))), None)
        self.tr = QgsCoordinateTransform(self.lyr.crs(), self.p.crs(), self.p)
        box = QgsRectangle(self.lyr.extent()); box.grow(80)
        self.panos = {f["arquivo"]: f.geometry().asPoint() for f in self.pn.getFeatures(QgsFeatureRequest().setFilterRect(box))}
        self.arq = {f.id(): f["pano_arq"] for f in self.lyr.getFeatures() if f["pano_arq"] not in (NULL, None)}   # p/ pre-carregar o proximo pano
        self._busy = False; self.hist = []; self.cur = None; self.forma = "ok"
        # contorno do alvo desenhado direto no mapa (nao depende de qual camada esta visivel/selecionada)
        cv = iface.mapCanvas(); self.rbs = []
        for cor, larg in ((QColor(255, 255, 255), 7), (QColor(0, 120, 255), 3.5)):
            rb = QgsRubberBand(cv, QgsWkbTypes.PolygonGeometry); rb.setFillColor(QColor(0, 0, 0, 0)); rb.setStrokeColor(cor); rb.setWidth(larg)
            self.rbs.append(rb)
        self._niveis()
        self._monta_fila()
        w = QWidget(); self.setWidget(w); v = QVBoxLayout(w)
        top = QHBoxLayout()
        self.thumb = QLabel(); self.thumb.setFixedSize(300, 300); self.thumb.setStyleSheet("background:#ddd;")
        col = QVBoxLayout()
        self.info = QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("font-size:12px;")
        self.stat = QLabel(); self.stat.setWordWrap(True); self.stat.setStyleSheet("font-size:11px;color:#444;")
        col.addWidget(self.info); col.addWidget(self.stat)
        self.grp = QButtonGroup(self); self.fb = {}
        for key, rot in FORMAS:
            b = QPushButton(rot); b.setCheckable(True); b.setMinimumHeight(26); self.grp.addButton(b); self.fb[key] = b
            b.clicked.connect(lambda _=False, k=key: self.set_forma(k)); col.addWidget(b)
        self.fb["ok"].setChecked(True); self.grp.setExclusive(True)
        top.addWidget(self.thumb); top.addLayout(col, 1); v.addLayout(top)
        g = QGridLayout()
        for k, (rot, val) in enumerate([("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("6+", 6)]):
            b = QPushButton(rot); b.setMinimumHeight(38); b.clicked.connect(lambda _=False, x=val: self.grava(x)); g.addWidget(b, 0, k)
        for c, (rot, fn) in enumerate([("0  anexo", lambda: self.grava(0)), ("Enter  manter contagem", self.mantem),
                                       ("X  nao da p/ ver", self.inviavel), ("Espaco  pular", self.pula), ("<  voltar", self.volta)]):
            b = QPushButton(rot); b.clicked.connect(fn)
            g.addWidget(b, 1, [0, 1, 3, 4, 5][c], 1, {0: 1, 1: 2, 2: 1, 3: 1, 4: 1}[c])
        v.addLayout(g)
        opts = QHBoxLayout()
        self.mk = QCheckBox("Anel na fachada"); self.mk.setChecked(True); self.mk.stateChanged.connect(lambda *_: self._mk_mudou())
        self.chk = QCheckBox("Mostrar estimativa"); self.chk.stateChanged.connect(lambda *_: self._atualiza_info())
        self.c360 = QCheckBox("360 (arrastar, roda = zoom)"); self.c360.stateChanged.connect(lambda *_: self._repinta())
        self.rst = QPushButton("Reiniciar vista"); self.rst.clicked.connect(lambda: self.img.reset())
        opts.addWidget(self.mk); opts.addWidget(self.chk); opts.addWidget(self.c360); opts.addWidget(self.rst); opts.addStretch(1); v.addLayout(opts)
        self.img = View360(); self.img.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.img.setMinimumSize(QSize(240, 240)); self.img.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.img.setStyleSheet("background:#222;color:#bbb;"); v.addWidget(self.img, 1)
        ctx = Qt.WidgetWithChildrenShortcut
        atalhos = [(str(i), (lambda x=i: self.grava(x))) for i in range(0, 7)] + [
            ("X", self.inviavel), ("Space", self.pula), ("Backspace", self.volta), ("Left", self.volta), ("Right", self.pula),
            ("Return", self.mantem), ("Enter", self.mantem), ("O", lambda: self.set_forma("ok")), ("C", lambda: self.set_forma("contorno")),
            ("P", lambda: self.set_forma("parcial")), ("N", lambda: self.set_forma("nivel")), ("J", lambda: self.set_forma("junto"))]
        for tecla, fn in atalhos:
            s = QShortcut(QKeySequence(tecla), w); s.setContext(ctx); s.activated.connect(fn)
        self.lyr.selectionChanged.connect(self._sel_mudou)
        mw.addDockWidget(Qt.RightDockWidgetArea, self); self.setMinimumWidth(560); self.show()
        self.proximo()

    def cleanup(self):
        try: self.lyr.selectionChanged.disconnect(self._sel_mudou)
        except Exception: pass
        for rb in getattr(self, "rbs", []):
            try: rb.reset()
            except Exception: pass

    def closeEvent(self, e):
        self.cleanup(); super().closeEvent(e)

    # ---------- dados ----------
    def _niveis(self):
        self.nv = {}
        for f in self.pav.getFeatures():
            d = self.nv.setdefault(f["bid"], {"max": 1, "parc": 0})
            d["max"] = max(d["max"], f["pav_nivel"]); d["parc"] += int(f["parcial"] == 1)

    def _monta_fila(self):
        random.seed(5)
        # Prioridade (triagem por concordancia LiDAR x altura do fornecedor): 1) 'revisar' ainda sem contagem; 2) 'revisar' ja contada (falta so a forma);
        # 3) 'confiavel' com niveis parciais/multiplos; 4) o resto. Dentro de cada grupo, parciais/multiplos primeiro.
        itens = []
        for f in self.lyr.getFeatures():
            if not os.path.exists(os.path.join(CROPS, "bid_%04d.jpg" % f["bid"])): continue
            if f["forma_val"] not in (NULL, None): continue
            if f["obs_valid"] not in (NULL, None) and str(f["obs_valid"]).startswith("inviavel"): continue
            d = self.nv.get(f["bid"], {"max": 1, "parc": 0})
            interessante = 0 if (d["parc"] or d["max"] >= 2) else 1
            revisar = f["triagem"] in (NULL, None) or f["triagem"] == "revisar"
            contada = f["pav_real"] not in (NULL, None)
            g = (0 if not contada else 1) if revisar else (2 if interessante == 0 else 3)
            itens.append((g, interessante, random.random(), f.id()))
        itens.sort()
        self.fila = [i[3] for i in itens]; self.total = len(self.fila)

    # ---------- navegacao ----------
    def _mostra(self, fid, mover=True):
        self.cur = fid; f = self.lyr.getFeature(fid)
        self.set_forma(f["forma_val"] if f["forma_val"] not in (NULL, None) and f["forma_val"] in self.fb else "ok")
        if mover:
            self._busy = True
            self.lyr.selectByIds([fid])
            c = f.geometry().boundingBox(); c.grow(30)
            iface.mapCanvas().setExtent(self.tr.transformBoundingBox(c)); iface.mapCanvas().refresh()
            self._busy = False
        for rb in self.rbs: rb.setToGeometry(f.geometry(), self.lyr)
        self._repinta(); self._thumb(f); self._atualiza_info(); self._stats(); self.setFocus()
        if self.c360.isChecked():     # pre-carrega os proximos panos em segundo plano
            nomes = [self.arq[i] for i in self.fila[:2] if i in self.arq]
            threading.Thread(target=lambda: [load_pano(n) for n in nomes if n not in _PANOS], daemon=True).start()

    def _thumb(self, f):
        if self.ortho is None: return
        bb = f.geometry().boundingBox(); cx, cy = bb.center().x(), bb.center().y()
        r = max(bb.width(), bb.height())/2 + 9
        ext = QgsRectangle(cx-r, cy-r, cx+r, cy+r)
        ms = QgsMapSettings(); ms.setDestinationCrs(self.lyr.crs())
        ms.setLayers([self.pav, self.ortho]); ms.setExtent(ext); ms.setOutputSize(QSize(300, 300)); ms.setBackgroundColor(QColor(255, 255, 255))
        ms.setFlag(QgsMapSettings.Antialiasing, True)
        job = QgsMapRendererSequentialJob(ms); job.start(); job.waitForFinished()
        img = job.renderedImage(); pt = QPainter(img); pt.setRenderHint(QPainter.Antialiasing)
        m2p = ms.mapToPixel()
        # contorno do alvo
        path = QPainterPath()
        g = f.geometry()
        polys = g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]
        for poly in polys:
            for ring in poly:
                pts = [m2p.transform(QgsPointXY(p.x(), p.y())) for p in ring]
                path.moveTo(pts[0].x(), pts[0].y())
                for q in pts[1:]: path.lineTo(q.x(), q.y())
        pt.setBrush(Qt.NoBrush); pt.setPen(QPen(QColor(255, 255, 255), 5)); pt.drawPath(path)
        pt.setPen(QPen(QColor(0, 120, 255), 2.5)); pt.drawPath(path)
        # posicao e direcao do pano 360
        pp = self.panos.get(f["pano_arq"]) if f["pano_arq"] not in (NULL, None) else None
        if pp is not None:
            a = m2p.transform(QgsPointXY(pp.x(), pp.y())); c0 = m2p.transform(QgsPointXY(cx, cy))
            ax, ay = a.x(), a.y()
            m = 16
            if not (m <= ax <= 300-m and m <= ay <= 300-m):
                dx, dy = ax-c0.x(), ay-c0.y(); t = min((150-m)/max(abs(dx), 1e-6), (150-m)/max(abs(dy), 1e-6))
                ax, ay = c0.x()+dx*t, c0.y()+dy*t
            ang = math.atan2(c0.y()-ay, c0.x()-ax)
            pt.setPen(QPen(QColor(255, 255, 255), 6)); pt.drawLine(QPointF(ax, ay), QPointF(ax+math.cos(ang)*22, ay+math.sin(ang)*22))
            pt.setPen(QPen(QColor(220, 0, 120), 3)); pt.drawLine(QPointF(ax, ay), QPointF(ax+math.cos(ang)*22, ay+math.sin(ang)*22))
            pt.setBrush(QColor(220, 0, 120)); pt.setPen(QPen(QColor(255, 255, 255), 2)); pt.drawEllipse(QPointF(ax, ay), 7, 7)
        pt.end(); self.thumb.setPixmap(QPixmap.fromImage(img))

    def _mk_mudou(self):
        if self.img.mode: self.img.ring = self.mk.isChecked(); self.img.paintv()
        else: self._repinta()

    def _repinta(self):
        if self.cur is None: return
        f = self.lyr.getFeature(self.cur)
        if self.c360.isChecked() and f["pano_arq"] not in (NULL, None):
            try:   # modo 360: vista inicial = recorte calculado, um pouco mais aberta
                a = load_pano(f["pano_arq"])
                self.img.set_pano(a, f["pano_yaw"], f["pano_pitch"], min(115.0, (f["pano_fov"] or 80) + 12),
                                  (f["pano_yaw"], f["pano_pitch"]), self.mk.isChecked()); return
            except Exception as ex:
                self.img.leave360(); self.img.setText("nao abriu o pano 360: %s" % ex); return
        self.img.leave360()
        pm = QPixmap(os.path.join(CROPS, "bid_%04d.jpg" % f["bid"]))
        if pm.isNull():
            self.img.setText("sem fachada para esta edificacao"); return
        if self.mk.isChecked():
            pt = QPainter(pm); pt.setRenderHint(QPainter.Antialiasing); cx, cy = pm.width()/2, pm.height()/2
            for cor, larg, r in ((QColor(255, 255, 255), 9, 24), (QColor(230, 20, 20), 5, 24)):
                pt.setPen(QPen(cor, larg)); pt.setBrush(Qt.NoBrush); pt.drawEllipse(QPointF(cx, cy), r, r)
            pt.setPen(Qt.NoPen); pt.setBrush(QColor(255, 255, 255)); pt.drawEllipse(QPointF(cx, cy), 8, 8)
            pt.setBrush(QColor(230, 20, 20)); pt.drawEllipse(QPointF(cx, cy), 5, 5); pt.end()
        self.img.setPixmap(pm.scaled(self.img.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.img.mode: self.img.paintv()
        else: self._repinta()

    def _atualiza_info(self):
        if self.cur is None: return
        f = self.lyr.getFeature(self.cur); d = self.nv.get(f["bid"], {"max": 1, "parc": 0})
        t = "<b>ID %d</b> conf. %s<br>niveis desenhados: <b>%d</b> (parciais: %d)<br>restam %d" % (f["bid"], f["conf"], d["max"], d["parc"], len(self.fila))
        if self.chk.isChecked():
            t += "<br>estimado: <b>%s pav</b> h=%s m%s" % (f["pav_est"], f["h_med"], " [anexo]" if f["anexo"] == 1 else "")
            t += "<br>triagem: <b>%s</b> (altura do fornecedor %s m, dif. %s m)" % (f["triagem"], f["rel_vendor"], f["dif_alt"])
        if f["pav_real"] not in (NULL, None): t += "<br>contado: <b>%s</b>" % f["pav_real"]
        self.info.setText(t)

    def set_forma(self, k):
        self.forma = k; self.fb[k].setChecked(True)

    def proximo(self):
        while self.fila:
            fid = self.fila.pop(0)
            if fid in self.hist: continue
            self.hist.append(fid); self._mostra(fid); return
        self.info.setText("<b>Fila concluida.</b>"); self.img.setText("fim")

    def pula(self): self.proximo()

    def volta(self):
        if len(self.hist) >= 2:
            self.hist.pop(); self._mostra(self.hist[-1])

    def _sel_mudou(self, sel, des, clear):
        if self._busy or len(sel) != 1: return
        if sel[0] != self.cur:
            self.hist.append(sel[0]); self._mostra(sel[0], mover=False)

    # ---------- gravacao ----------
    def _grava(self, attrs):
        self.lyr.dataProvider().changeAttributeValues({self.cur: attrs}); self.lyr.triggerRepaint()

    def grava(self, val):
        if self.cur is None: return
        self._grava({self.i_real: val, self.i_forma: self.forma}); self.proximo()

    def mantem(self):
        if self.cur is None: return
        self._grava({self.i_forma: self.forma}); self.proximo()

    def inviavel(self):
        if self.cur is None: return
        self._grava({self.i_obs: "inviavel: nao da para contar na imagem", self.i_forma: self.forma}); self.proximo()

    def _stats(self):
        n = ex = pm1 = 0; fm = {}
        for f in self.lyr.getFeatures():
            r, e = f["pav_real"], f["pav_est"]
            if f["forma_val"] not in (NULL, None): fm[f["forma_val"]] = fm.get(f["forma_val"], 0) + 1
            if r in (NULL, None) or e in (NULL, None): continue
            n += 1; ex += (r == e); pm1 += (abs(r - e) <= 1)
        s = "contadas %d | exato %.0f%% | +-1: %.0f%%" % (n, 100*ex/n, 100*pm1/n) if n else "contadas 0"
        if fm:
            tot = sum(fm.values()); s += "<br>forma avaliada: %d | OK %.0f%%" % (tot, 100*fm.get("ok", 0)/tot)
        self.stat.setText(s)

d = Validador()
mw._validador = d
print("painel v2 pronto, fila:", d.total, "| ortho:", d.ortho.source() if d.ortho else None)
