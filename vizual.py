"""Vad calculele peste imagine: puncte, plasa, sageti de viteza, harta de culoare, alerte.

  python vizual.py                                      simularea, fara Redis
  python vizual.py --de-la 25                           simularea, sare peste inceput
  python vizual.py --video clip.mp4 --calib calib.json  clip real: sageti din Farneback
  python vizual.py --video clip.mp4 --calib calib.json --redis --feed cam1
                                                        clip real cu points si flow din Redis
  adauga --salveaza demo.mp4 ca sa inregistrezi ecranul

Taste: 1 densitate  2 presiune  3 risc  0 fara harta
       P puncte  S sageti  M plasa (plata / relief / fara)  SPATIU pauza  Q iesire
"""
import argparse
import json
import time
from collections import deque

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from comun import CELULA, conectare, puncte_din
from generator import ADANCIME, LATIME, Multime, mesaje
from motor import NIVELURI, Motor, ro

PANOU = 380                       # px, latimea panoului din dreapta
SAGEATA = 5.0                     # o sageata arata drumul pe care l-ar face omul in 5 s
CULORI_RISC = {1: (60, 200, 250), 2: (40, 130, 255), 3: (60, 50, 235)}      # BGR
NUME_RISC = {1: "INFO", 2: "ATENȚIE", 3: "CRITIC"}
STRATURI = {"1": ("densitate", "oameni/m²", 8.0), "2": ("presiune", "1/s²", 0.20),
            "3": ("risc", "", 3.0), "0": ("fără hartă", "", 1.0)}


def calib_camera(pozitie, spre, f, colturi, marime=(1280, 720)):
    """calib.json pentru o camera reala: pozitie si tinta in metri (z in sus), f in pixeli."""
    c = np.array(pozitie, float)
    z = np.array(spre, float) - c
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1])
    x /= np.linalg.norm(x)
    d = (np.array([[*k, 0] for k in colturi], float) - c) @ np.stack([x, np.cross(z, x), z], 1)
    px = d[:, :2] / d[:, 2:] * f + np.array(marime) / 2
    return {"feed": "sim", "img_pts": px.round(3).tolist(), "sol_m": [list(k) for k in colturi]}


# camera simularii: pe un turn langa scena, priveste oblic spre public
CALIB_SIM = calib_camera((8, -13, 17), (25, 8.5, 0), 850,
                         [(0, 0), (LATIME, 0), (LATIME, ADANCIME), (0, ADANCIME)])


def proiecteaza(H, p):
    p = np.asarray(p, np.float64)
    return cv2.perspectiveTransform(p.reshape(-1, 1, 2), H).reshape(p.shape)


def alege_calib(cale, feed, marime=None):
    """Calibrarea unui feed din calib.json: un singur feed, o lista, sau {"feeds": [...]} (repo-ul Annei).

    marime = (latime, inaltime) clipului; daca difera de img_size, colturile se scaleaza.
    """
    with open(cale, encoding="utf-8") as f:
        d = json.load(f)
    toate = d if isinstance(d, list) else d.get("feeds", [d])
    c = next((c for c in toate if c.get("feed") == feed), toate[0] if len(toate) == 1 else None)
    if c is None:
        raise SystemExit(f"{cale} nu are feed-ul {feed!r}. Are: {', '.join(str(c.get('feed')) for c in toate)}")
    if marime and c.get("img_size"):
        k = [m / s for m, s in zip(marime, c["img_size"])]
        c = {**c, "img_pts": [[u * k[0], v * k[1]] for u, v in c["img_pts"]], "img_size": list(marime)}
    return c


def citeste_calib(c):
    """H (pixel -> metri) si forma gridului care acopera sol_m."""
    sol = np.float32(c["sol_m"])
    H = cv2.getPerspectiveTransform(np.float32(c["img_pts"]), sol).astype(np.float64)
    nx, ny = np.ceil(sol.max(0) / CELULA).astype(int)
    return H, (int(ny), int(nx))


# ---------------------------------------------------------------- surse de date

class CameraSim:
    """Deseneaza multimea sintetica ca si cum ar fi filmata."""

    def __init__(self, H, n):
        rng = np.random.default_rng(1)
        self.Hi = np.linalg.inv(H)
        ton, nuanta = rng.uniform(0.55, 1.0, (n, 1)), rng.integers(-18, 18, (n, 3))
        self.haina = np.clip(70 * ton + nuanta, 10, 255).astype(int).tolist()
        self.par = np.clip(np.array([88, 105, 130]) * ton + nuanta, 10, 255).astype(int)
        self.luciu = np.minimum(self.par + 35, 255).tolist()
        self.par = self.par.tolist()
        podea = np.linspace(22, 46, 720)[:, None, None] + rng.normal(0, 3, (720, 1280, 3))
        self.podea = np.clip(podea, 0, 255).astype(np.uint8)

    def __call__(self, cap):
        cadru = self.podea.copy()
        px = proiecteaza(self.Hi, cap)
        raza = np.maximum(2, np.hypot(*(proiecteaza(self.Hi, cap + [0.13, 0]) - px).T).astype(int))
        xy = px.astype(int)
        # conversiile pe tot vectorul odata: la ~2400 de oameni, facute pe rand luau cam o treime din cadru
        ordine = np.argsort(px[:, 1])                    # de la departe la aproape
        x_, y_ = xy[ordine, 0], xy[ordine, 1]
        ordine = ordine[(-30 < x_) & (x_ < 1310) & (-30 < y_) & (y_ < 750)]
        elipsa, cerc, AA = cv2.ellipse, cv2.circle, cv2.LINE_AA
        for j, x, y, r in zip(ordine.tolist(), xy[ordine, 0].tolist(), xy[ordine, 1].tolist(), raza[ordine].tolist()):
            elipsa(cadru, (x, y + r), (int(r * 1.7), int(r * 1.1)), 0, 0, 360, self.haina[j], -1, AA)
            cerc(cadru, (x, y), r, self.par[j], -1, AA)
            cerc(cadru, (x - r // 3, y - r // 3), max(1, r // 3), self.luciu[j], -1, AA)
        return cadru


def sursa_simulare(a, H):
    m, dt, i = Multime(), 1 / a.hz, 0
    for k in range(int(5 * a.hz), 0, -1):
        m.pas(max(0, a.de_la - k * dt), dt)
    camera = CameraSim(H, len(m.rar))
    while True:
        t = a.de_la + i * dt
        p, f = mesaje(m, t, dt, t, "sim", a.zgomot)
        yield t, camera(m.anterior), p["points"], (f["vx"], f["vy"])
        i += 1


class Farneback:
    """Fluxul optic dens, trecut in m/s pe celule: H(p + deplasare) - H(p), impartit la dt."""

    def __init__(self, H, forma, marime, sub=4):
        ny, nx = forma
        self.H, self.forma, self.sub, self.anterior = H, forma, sub, None
        pas = (np.arange(sub) + 0.5) / sub
        x = (np.arange(nx)[:, None] + pas).ravel() * CELULA
        y = (np.arange(ny)[:, None] + pas).ravel() * CELULA
        self.sol = np.stack(np.meshgrid(x, y), -1)
        self.px = proiecteaza(np.linalg.inv(H), self.sol).astype(np.float32)
        w, h = marime
        self.scara = min(1.0, 960 / w)                   # destul pentru flux, de cateva ori mai rapid
        self.vizibil = ((self.px >= 0) & (self.px < [w, h])).all(-1)

    def __call__(self, cadru, dt):
        g = cv2.cvtColor(cv2.resize(cadru, None, fx=self.scara, fy=self.scara), cv2.COLOR_BGR2GRAY)
        g0, self.anterior = self.anterior, g
        if g0 is None:
            return None
        f = cv2.calcOpticalFlowFarneback(g0, g, None, 0.5, 3, 21, 3, 5, 1.1, 0) / self.scara
        s = self.px * self.scara
        f = cv2.remap(f.astype(np.float32), s[..., 0], s[..., 1], cv2.INTER_LINEAR)
        v = (proiecteaza(self.H, self.px + f) - proiecteaza(self.H, self.px)) / dt
        v[~self.vizibil] = np.nan
        ny, nx = self.forma
        v = v.reshape(ny, self.sub, nx, self.sub, 2)
        n = np.isfinite(v).sum((1, 3))
        return np.where(n > 0, np.nansum(v, (1, 3)) / np.maximum(n, 1), np.nan)


def deschide(cale):
    cap = cv2.VideoCapture(cale)
    if not cap.isOpened():
        raise SystemExit(f"nu pot deschide {cale}")
    return cap, cap.get(cv2.CAP_PROP_FPS) or 25.0


def sursa_video(a, H, forma):
    """Clip fara Redis: vitezele le calculez aici, punctele lipsesc (vin de la modelul Annei)."""
    cap, fps = deschide(a.video)
    # fluxul se ia la ~10 Hz: intre doua cadre de 30 fps oamenii se misca sub un pixel
    sar = max(1, round(fps / a.hz))
    flux, i = None, 0
    while True:
        ok, cadru = cap.read()
        if not ok:
            if i == 0:
                raise SystemExit(f"{a.video} nu are cadre")
            if a.salveaza:
                return
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            flux, i = None, 0
            continue
        if i % sar == 0:
            flux = flux or Farneback(H, forma, (cadru.shape[1], cadru.shape[0]))
            v = flux(cadru, sar / fps)
            yield i / fps, cadru, None, None if v is None else (v[..., 0], v[..., 1])
        i += 1


def sursa_redis(a):
    """points si flow din Redis; cadrul din clip e cel de la momentul t al punctelor."""
    sub = conectare(a.redis or None).pubsub(ignore_subscribe_messages=True)
    sub.subscribe("points", "flow")
    cap, fps = deschide(a.video) if a.video else (None, 1)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap else 0
    pozitie, cadru, t0 = -1, None, None
    while True:
        msg = sub.get_message(timeout=0.2)
        if not msg:
            yield None
            continue
        d = json.loads(msg["data"])
        if d.get("feed") != a.feed:
            continue
        if msg["channel"] == b"flow":
            yield d["t"], None, None, (d["vx"], d["vy"])
            continue
        if cap:
            # t e secunda din clip; daca e ora ceasului, primul mesaj e inceputul clipului
            t0 = t0 if t0 is not None else (d["t"] if d["t"] > 1e8 else 0.0)
            tinta = int((d["t"] - t0) * fps) % max(n, 1)
            if tinta < pozitie or tinta > pozitie + 100:
                cap.set(cv2.CAP_PROP_POS_FRAMES, tinta)
                pozitie = tinta - 1
            while pozitie < tinta:
                ok, c = cap.read()
                pozitie += 1
                cadru = c if ok else cadru
        yield d["t"], cadru, puncte_din(d), None


# ---------------------------------------------------------------- desenul

class Desen:
    def __init__(self, H, marime):
        self.w, self.h = marime
        self.Hi = np.linalg.inv(H)
        self.strat, self.puncte, self.sageti, self.plasa = "2", True, True, 1
        self.fonturi = {}

    def font(self, m, gros=False):
        if (m, gros) not in self.fonturi:
            for f in (("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if gros
                      else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")):
                try:
                    self.fonturi[m, gros] = ImageFont.truetype(f, m)
                    break
                except OSError:
                    pass
            else:
                self.fonturi[m, gros] = ImageFont.load_default(m)
        return self.fonturi[m, gros]

    def culoare(self, val, vmax):
        """val -> BGR; scara incepe de la mov inchis ca sa se vada peste imagine."""
        i = np.uint8(50 + 190 * np.clip(val / vmax, 0, 1))
        return cv2.applyColorMap(i.reshape(-1, 1), cv2.COLORMAP_INFERNO).reshape(*np.shape(val), 3)

    def harta(self, img, val, vmax):
        ny, nx = val.shape
        k = 8                                            # px pe celula inainte de proiectie
        mare = np.clip(cv2.resize(val.astype(np.float32), (nx * k, ny * k),
                                  interpolation=cv2.INTER_NEAREST if self.strat == "3"
                                  else cv2.INTER_LINEAR), 0, None)
        if self.strat == "3":
            bgr = np.zeros((*mare.shape, 3), np.uint8)
            for s, c in CULORI_RISC.items():
                bgr[mare == s] = c
            alfa = np.where(mare > 0, 0.45, 0)
        else:
            bgr = self.culoare(mare, vmax)
            alfa = 0.62 * np.clip(mare / vmax * 2.5, 0, 1)
        M = self.Hi @ np.diag([CELULA / k, CELULA / k, 1])   # px de harta -> metri -> px de imagine
        bgr = cv2.warpPerspective(bgr, M, (self.w, self.h))
        alfa = cv2.warpPerspective(alfa.astype(np.float32), M, (self.w, self.h))[..., None]
        return (img * (1 - alfa) + bgr * alfa).astype(np.uint8)

    def deseneaza_plasa(self, img, val, vmax, rho):
        """Plasa prin centrele celulelor; in relief, inaltimea e valoarea hartii."""
        ny, nx = val.shape
        g = np.stack(np.meshgrid((np.arange(nx) + .5) * CELULA, (np.arange(ny) + .5) * CELULA), -1)
        px = proiecteaza(self.Hi, g)
        if self.plasa == 2:
            px[..., 1] -= np.clip(val / vmax, 0, 1.2) * 0.22 * self.h
        col, q = self.culoare(val, vmax), np.round(px).astype(int)
        strat = img.copy()
        for iy in range(ny):
            for ix in range(nx):
                if rho[iy, ix] < 0.5:
                    continue
                c = tuple(int(x) for x in col[iy, ix]) if self.plasa == 2 else (190, 190, 190)
                for jy, jx in ((iy, ix + 1), (iy + 1, ix)):
                    if jy < ny and jx < nx and rho[jy, jx] >= 0.5:
                        cv2.line(strat, tuple(q[iy, ix].tolist()), tuple(q[jy, jx].tolist()), c, 1, cv2.LINE_AA)
        a = 0.9 if self.plasa == 2 else 0.35
        return cv2.addWeighted(strat, a, img, 1 - a, 0)

    def deseneaza_sageti(self, img, v, rho):
        ny, nx = v.shape[1:]
        for iy in range(0, ny, 2):                       # o sageata la 1 m
            for ix in range(0, nx, 2):
                vv = v[:, iy, ix]
                if not np.isfinite(vv).all() or np.hypot(*vv) < 0.02 or (rho is not None and rho[iy, ix] < 0.5):
                    continue
                p = np.array([(ix + .5) * CELULA, (iy + .5) * CELULA])
                a, b = proiecteaza(self.Hi, np.stack([p, p + vv * SAGEATA]))
                if np.abs([a, b]).max() > 1e4:
                    continue
                a, b = tuple(a.astype(int).tolist()), tuple(b.astype(int).tolist())
                cv2.arrowedLine(img, a, b, (0, 0, 0), 4, cv2.LINE_AA, tipLength=0.3)
                cv2.arrowedLine(img, a, b, (255, 255, 255), 2, cv2.LINE_AA, tipLength=0.3)

    def __call__(self, cadru, pts, m, camp, jurnal):
        img = cadru.copy() if cadru is not None else np.full((self.h, self.w, 3), 24, np.uint8)
        _, _, vmax = STRATURI[self.strat]
        v = m.fluxuri[-1][1] if m.fluxuri else None
        rho = camp[0] if camp else None
        if camp:
            val = {"1": camp[0], "2": camp[2], "3": camp[3].astype(float), "0": np.zeros(m.forma)}[self.strat]
            if self.strat != "0" and self.plasa != 2:
                img = self.harta(img, val, vmax)
            if self.plasa:
                img = self.deseneaza_plasa(img, val, vmax, rho)
        if self.puncte and pts is not None and len(pts):
            for x, y in proiecteaza(self.Hi, pts).astype(int).tolist():
                cv2.circle(img, (x, y), 4, (0, 0, 0), -1, cv2.LINE_AA)
                cv2.circle(img, (x, y), 3, (255, 230, 80), -1, cv2.LINE_AA)
        if self.sageti and v is not None:
            self.deseneaza_sageti(img, v, rho)

        etichete = []
        for a in m.active:
            if not a["sev"]:
                continue
            u = np.linspace(0, 2 * np.pi, 60)
            cerc = np.stack([a["x"] + a["r"] * np.cos(u), a["y"] + a["r"] * np.sin(u)], 1)
            q = proiecteaza(self.Hi, cerc).astype(np.int32)
            cv2.polylines(img, [q], True, CULORI_RISC[a["sev"]], 4, cv2.LINE_AA)
            etichete.append((int(q[:, 0].mean()), int(q[:, 1].min()), a["sev"]))
        return self.panou(img, pts, m, camp, jurnal, etichete)

    def panou(self, img, pts, m, camp, jurnal, etichete):
        # textul cu Pillow, fiindca OpenCV nu stie diacritice
        tot = np.full((self.h, self.w + PANOU, 3), 20, np.uint8)
        tot[:, :self.w] = img
        nume, unit, vmax = STRATURI[self.strat]
        x0 = self.w + 20
        if self.strat in "12":
            lat = PANOU - 40
            tot[250:264, x0:x0 + lat] = self.culoare(np.linspace(0, vmax, lat), vmax)[None]
        pil = Image.fromarray(tot[..., ::-1])
        d = ImageDraw.Draw(pil)
        alb, gri = (235, 238, 245), (150, 158, 178)
        for x, y, s in etichete:
            txt, f = NUME_RISC[s], self.font(20, True)
            w = d.textlength(txt, font=f)
            y = max(32, y)
            d.rectangle((x - w / 2 - 8, y - 32, x + w / 2 + 8, y - 4), fill=CULORI_RISC[s][::-1])
            d.text((x - w / 2, y - 32), txt, font=f, fill=(0, 0, 0) if s < 3 else (255, 255, 255))

        oameni = "fără puncte" if pts is None else f"{len(pts)} oameni"
        timp = time.strftime("%H:%M:%S", time.localtime(m.t)) if m.t > 1e8 else f"t = {m.t:.1f} s"
        d.text((x0, 16), f"{timp}   {oameni}", font=self.font(18), fill=gri)
        pr = m.pr
        for k, (et, val, prag, zec, u) in enumerate((
                ("Densitate maximă", camp[0].max() if camp else None, pr.rho, 1, "oameni/m²"),
                ("Presiune maximă", camp[2].max() if camp and len(m.fluxuri) > 1 else None, pr.p, 3, "1/s²"))):
            y = 50 + k * 82
            d.text((x0, y), et, font=self.font(16), fill=gri)
            peste = val is not None and val >= prag
            d.text((x0, y + 18), "—" if val is None else ro(val, zec), font=self.font(36, True),
                   fill=CULORI_RISC[3][::-1] if peste else alb)
            d.text((x0 + 130, y + 36), f"{u}, prag {ro(prag, 0 if prag >= 1 else 2)}", font=self.font(15), fill=gri)
        d.text((x0, 224), f"Harta: {nume}" + (f" ({unit})" if unit else ""), font=self.font(16), fill=alb)
        if self.strat in "12":
            d.text((x0, 266), "0", font=self.font(14), fill=gri)
            s = ro(vmax, 0 if vmax >= 1 else 2)
            d.text((x0 + PANOU - 40 - d.textlength(s, font=self.font(14)), 266), s, font=self.font(14), fill=gri)
        elif self.strat == "3":
            for k in (1, 2, 3):
                d.rectangle((x0 + (k - 1) * 112, 252, x0 + (k - 1) * 112 + 12, 264), fill=CULORI_RISC[k][::-1])
                d.text((x0 + (k - 1) * 112 + 18, 247), NUME_RISC[k].lower(), font=self.font(15), fill=gri)

        d.text((x0, 300), "Alerte", font=self.font(18, True), fill=alb)
        y, jos = 330, self.h - 62
        if not jurnal:
            mesaj = "Nicio zonă peste prag." if camp else "Aștept puncte: fără ele nu există densitate."
            d.text((x0, y), mesaj, font=self.font(15), fill=gri)
        for al in reversed(jurnal):
            linii, linie = [], ""
            for cuv in al["mesaj"].split():
                if d.textlength(f"{linie} {cuv}", font=self.font(14)) > PANOU - 52:
                    linii.append(linie)
                    linie = cuv
                else:
                    linie = f"{linie} {cuv}".strip()
            linii.append(linie)
            inalt = 24 + 19 * len(linii)
            if y + inalt > jos:
                break
            sev = next(s for s, n in NIVELURI.items() if n == al["nivel"])
            c = CULORI_RISC[sev][::-1]
            d.rectangle((x0, y, x0 + 4, y + inalt - 4), fill=c)
            d.text((x0 + 12, y - 2), f"{NUME_RISC[sev]}  acum {m.t - al['t']:.0f} s",
                   font=self.font(15, True), fill=c)
            for k, s in enumerate(linii):
                d.text((x0 + 12, y + 18 + 19 * k), s, font=self.font(14), fill=alb)
            y += inalt + 10
        d.text((x0, self.h - 50), "1 densitate  2 presiune  3 risc  0 fără", font=self.font(13), fill=gri)
        d.text((x0, self.h - 30), "P puncte  S săgeți  M plasă  spațiu pauză  Q", font=self.font(13), fill=gri)
        return np.asarray(pil)[..., ::-1].copy()

    def tasta(self, c):
        if c in STRATURI:
            self.strat = c
        elif c == "p":
            self.puncte = not self.puncte
        elif c == "s":
            self.sageti = not self.sageti
        elif c == "m":
            self.plasa = (self.plasa + 1) % 3


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--video", help="clipul peste care desenez")
    a.add_argument("--calib", help="calib.json {img_pts, sol_m}")
    a.add_argument("--redis", nargs="?", const="", help="ia points si flow din Redis (optional adresa)")
    a.add_argument("--feed", default="sim", help="feed-ul citit din Redis")
    a.add_argument("--de-la", type=float, default=0, help="secunda de start a simularii")
    a.add_argument("--zgomot", type=float, default=0.03)
    a.add_argument("--hz", type=float, default=10)
    a.add_argument("--harta", choices=list(STRATURI), default="2")
    a.add_argument("--plasa", type=int, choices=(0, 1, 2), default=1, help="0 fara, 1 plata, 2 relief")
    a.add_argument("--salveaza", help="scrie ecranul intr-un .mp4")
    a.add_argument("--durata", type=float, help="se opreste dupa atatea secunde")
    a.add_argument("--fara-fereastra", action="store_true", help="doar inregistreaza")
    a.add_argument("--brut", action="store_true", help="salveaza imaginea fara desen, plus calibrarea ei")
    a = a.parse_args()
    if a.video and not a.calib:
        raise SystemExit("--video are nevoie de --calib calib.json")

    calib = CALIB_SIM
    if a.calib:
        calib = alege_calib(a.calib, a.feed)
    H, forma = citeste_calib(calib)
    marime = (1280, 720)
    if a.video:
        cap, _ = deschide(a.video)
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        # totul se deseneaza la 720 px inaltime, oricare ar fi clipul
        k = 720 / h
        marime = (round(w * k), 720)
        H_desen = H @ np.diag([w / marime[0], h / marime[1], 1])
    else:
        H_desen = H

    if a.redis is not None:
        sursa = sursa_redis(a)
    elif a.video:
        sursa = sursa_video(a, H, forma)
    else:
        sursa = sursa_simulare(a, H)

    m, desen, jurnal = Motor(forma=forma, feed=a.feed), Desen(H_desen, marime), deque(maxlen=8)
    desen.strat, desen.plasa = a.harta, a.plasa
    titlu, iesire, pauza, t0, ceas = "Motor multime", None, False, None, time.time()
    if not a.fara_fereastra:
        cv2.namedWindow(titlu, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(titlu, marime[0] + PANOU, marime[1])
    pachet = ecran = None
    while True:
        if not pauza:
            try:
                pachet = next(sursa)
            except StopIteration:
                break
            if pachet:
                t, cadru, pts, flux = pachet
                if m.t is not None and t < m.t - 1:
                    jurnal.clear()
                if flux is not None:
                    m.flux(t, *flux)
                # din Redis, flow si points vin separat: desenez cand vin punctele
                if pts is not None:
                    m.puncte(t, pts)
                if cadru is not None or pts is not None:
                    m._timp(t)
                    camp = m.camp()
                    if camp:
                        jurnal.extend(m.alerte(*camp))
                    if cadru is not None and cadru.shape[1::-1] != marime:
                        cadru = cv2.resize(cadru, marime)
                    ultim = (cadru, pts, m, camp, jurnal)
                    ecran = cadru if a.brut else desen(*ultim)
                    t0 = t if t0 is None else t0
                    if a.salveaza:
                        if iesire is None:
                            iesire = cv2.VideoWriter(a.salveaza, cv2.VideoWriter_fourcc(*"mp4v"),
                                                     a.hz, ecran.shape[1::-1])
                        iesire.write(ecran)
                    if a.durata and t - t0 >= a.durata:
                        break
        if a.fara_fereastra:
            continue
        if ecran is not None:
            cv2.imshow(titlu, ecran)
        # sursele locale merg la viteza reala; Redis isi da singur ritmul
        ceas = max(ceas + 1 / a.hz, time.time()) if a.redis is None else time.time()
        k = cv2.waitKey(max(1, int((ceas - time.time()) * 1000))) & 0xFF
        if k in (ord("q"), 27) or cv2.getWindowProperty(titlu, cv2.WND_PROP_VISIBLE) < 1:
            break
        if k == ord(" "):
            pauza = not pauza
        elif k != 255:
            desen.tasta(chr(k).lower())
            if ecran is not None and not a.brut:
                ecran = desen(*ultim)
    if iesire is not None:
        iesire.release()
        if a.brut and not a.video:
            with open(a.salveaza + ".calib.json", "w", encoding="utf-8") as f:
                json.dump(CALIB_SIM, f)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
