"""Aplicatia:  python probe.py   ->  http://localhost:8768/clip   (fara NVIDIA foloseste detectiile din detectii/)

Multimi vazute de sus: capetele Annei (cap.pt) -> motor.py -> plasa in stanga, fluidul in dreapta.
Clipuri apropiate:     schelete (agresiv.py) -> patrat rosu in stanga, decupajele live jos.
Clipul se schimba din butonul paginii sau cu sageata dreapta / stanga. Nu foloseste Redis, deci nu incurca demo-ul.
"""
import argparse
import asyncio
import json
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from aiohttp import web
from scipy.ndimage import gaussian_filter
from scipy.optimize import linear_sum_assignment

import detectii
import server3d as S
from agresiv import PRAG, Agresivi
from comun import CELULA
from motor import Motor
from vizual import CALIB_SIM, Farneback, citeste_calib, proiecteaza

AICI = Path(__file__).parent
ANNE = AICI / "detector"
sys.path.insert(0, str(ANNE))
EXTRA = "anne_extra/moshpit/"
SIM_DE_LA = 30          # s: multimea incepe sa se stranga; alerta critica vine dupa cateva secunde
CLIPURI = [  # nume pe buton, fisier, calibrare ("sus" = calib_clipuri.json, None = clip apropiat, "sim")
    ("Piață văzută de sus, noaptea", "HT21-02_stabilizat", "sus"),
    ("Shibuya, trecerea mare", "HT21-13_stabilizat", "sus"),
    ("Shibuya, ora de vârf", "HT21-03", "sus"),
    ("Stradă cu terase", "HT21-15_stabilizat", "sus"),
    ("Simulare, momentul critic", None, "sim"),
    ("Îmbrânceli, concert", EXTRA + "moshpit_05", None),
]


MARIRE, CALM = 2.4, 0.16       # doar pentru clipurile de aproape: plasa mai deasa si culori relative, nu metri reali



def calib_aproape(video, om):
    """Clip filmat din multime: orizontul e presupus la 14% din inaltime, scara vine din trunchiuri (~0,5 m)."""
    W, H = (video.get(k) for k in (3, 4))
    n, P, vh, f = video.get(7), [], 0.14 * H, 1.1 * W
    for k in np.linspace(0.05, 0.9, 8):
        video.set(cv2.CAP_PROP_POS_FRAMES, int(n * k))
        ok, c = video.read()
        om.goleste()
        for o in om.pas(0, c) if ok else ():
            if o.u:
                P.append(o.u / 0.5 / max(cap_px(o)[1] - vh, 0.05 * H))
    om.goleste()
    k = float(np.clip(np.median(P) if P else 0.9, 0.5, 1.1))
    th = np.arctan((H / 2 - vh) / f)
    hc = np.cos(th) / k

    def sol(u, v):
        sc = k * (v - vh)
        return [(u - W / 2) / sc, (f / sc - np.sin(th) * hc) / np.cos(th)]
    sus, jos = 0.25 * H, 0.98 * H
    img = [[0.0, jos], [W, jos], [W, sus], [0.0, sus]]
    m = np.array([sol(*p) for p in img])
    m = (m - m.min(0)) * MARIRE
    print(f"calibrare din mers: {len(P)} oameni, zona {m.max(0).round(1)} m", flush=True)
    return {"img_pts": img, "sol_m": m.round(3).tolist(), "img_size": [W, H]}


class FluxMobil(Farneback):
    """Camera tinuta in mana: scade miscarea comuna a imaginii inainte de trecerea in metri."""

    def __call__(self, cadru, dt):
        g = cv2.cvtColor(cv2.resize(cadru, None, fx=self.scara, fy=self.scara), cv2.COLOR_BGR2GRAY)
        g0, self.anterior = self.anterior, g
        if g0 is None:
            return None
        f = cv2.calcOpticalFlowFarneback(g0, g, None, 0.5, 3, 21, 3, 5, 1.1, 0)
        f = (f - np.median(f[::8, ::8].reshape(-1, 2), 0)) / self.scara
        s = self.px * self.scara
        f = cv2.remap(f.astype(np.float32), s[..., 0], s[..., 1], cv2.INTER_LINEAR)
        v = (proiecteaza(self.H, self.px + f) - proiecteaza(self.H, self.px)) / dt
        v[~self.vizibil] = np.nan
        ny, nx = self.forma
        v = np.clip(v * CALM, -0.6, 0.6).reshape(ny, self.sub, nx, self.sub, 2)
        n = np.isfinite(v).sum((1, 3))
        return np.where(n > 0, np.nansum(v, (1, 3)) / np.maximum(n, 1), np.nan)


FIR_FLUX = ThreadPoolExecutor(1, thread_name_prefix="flux")


class FluxInFundal:
    """FluxMobil pe un fir al lui. Farneback-ul la 960 px ia ~100 ms; pasul cadrului nu-l mai asteapta, altfel
    concertul (30 fps) mergea cu 13 cadre/s. Se calculeaza un singur cadru odata; cand e gata, vitezele pleaca la
    pasul urmator, iar firul ia cadrul de atunci. Vitezele sunt aceleasi, doar se actualizeaza cat de des tine firul
    (~8 ori pe secunda pe RTX), intre cadrele pe care le-a apucat. Datele pleaca oricum cu S.AVANS inaintea imaginii."""

    def __init__(self, flux):
        self.flux, self.lucru, self.t0 = flux, None, None

    def __call__(self, cadru, t):
        v = None
        if self.lucru is not None and self.lucru.done():
            v, self.lucru = self.lucru.result(), None
        if self.lucru is None:
            dt, self.t0 = (t - self.t0 if self.t0 is not None else 1.0), t
            self.lucru = FIR_FLUX.submit(self.flux, cadru, dt)
        return v

    def goleste(self):                                   # clipul a luat-o de la capat
        if self.lucru is not None:
            self.lucru.result()
        self.lucru, self.t0 = None, None
        self.flux.anterior = None


class Urmaritor:
    """Vitezele din capetele urmarite. Camera e departe si filmeaza aproape razant: acolo un pixel de eroare in
    fluxul optic inseamna metri pe secunda, iar panta pe ~0,8 s a pozitiei unui cap ramane curata."""

    def __init__(self, H, forma):
        self.H, self.forma, self.urme = H, forma, []          # o urma: deque de (t, u, v)
        self.anterior = None

    def __call__(self, t, px):
        urme = [u for u in self.urme if t - u[-1][0] < 0.35]
        if urme and len(px):
            vechi = np.array([u[-1][1:] for u in urme])
            D = np.hypot(*(vechi[:, None] - px[None]).transpose(2, 0, 1))
            i, j = linear_sum_assignment(np.minimum(D, 60))
            bune = D[i, j] < 24
            for a, b in zip(i[bune], j[bune]):
                urme[a].append((t, *px[b]))
            liberi = np.setdiff1d(np.arange(len(px)), j[bune])
        else:
            liberi = np.arange(len(px))
        self.urme = urme + [deque([(t, *px[b])], maxlen=10) for b in liberi]
        m, v = [], []
        for u in self.urme:
            if u[-1][0] == t and len(u) >= 5:
                a = np.array(u)
                q, dt = proiecteaza(self.H, a[:, 1:]), a[:, 0] - a[:, 0].mean()
                v.append((dt @ q) / (dt @ dt))
                m.append(q[-1])
        ny, nx = self.forma
        camp = np.full((ny, nx, 2), np.nan)
        if not m:
            return camp
        m, v = np.array(m), np.array(v)
        ok = (np.hypot(*v.T) < 3) & (m >= 0).all(1) & (m < [nx * CELULA, ny * CELULA]).all(1)
        m, v = m[ok], v[ok]
        suma = lambda w: gaussian_filter(np.histogram2d(m[:, 1], m[:, 0], bins=(ny, nx),
                                         range=((0, ny * CELULA), (0, nx * CELULA)), weights=w)[0], 1.0)
        n = suma(None)
        for k in (0, 1):
            camp[..., k] = np.where(n > 0.02, suma(v[:, k]) / np.maximum(n, 1e-6), np.nan)
        return camp


class Proba:
    def __init__(self, k, live=False, din_fisier=False):
        self.ales, self.generatie, self.gata = k, 0, {}
        gpu = detectii.are_cuda() and not din_fisier
        self.live = live or gpu
        self.mod = "gpu" if gpu else "cpu" if live else "fisier"
        if self.live:
            from anne.heads import TrainedHeads
            self.cap = TrainedHeads()
            self.cap.model.to("cuda" if gpu else "cpu")
            self.om = Agresivi(str(ANNE / "models" / "yolo11m-pose.pt"), device=0 if gpu else "cpu")
        print(detectii.ETICHETE[self.mod], flush=True)
        self.deschide()

    def deschide(self):
        nume, fisier, cal = CLIPURI[self.ales]
        self.sim = cal == "sim"
        if self.sim:
            S.calibrare = json.dumps({"canal": "calib", "date": {
                "latime": 1280, "inaltime": 720, "clipuri": [n for n, *_ in CLIPURI], "ales": self.ales, "sim": True,
                "img_pts": CALIB_SIM["img_pts"], "sol_m": CALIB_SIM["sol_m"]}})
            return
        self.video = cv2.VideoCapture(str(AICI / "clipuri" / f"{fisier}.mp4"))
        ok, c = self.video.read()
        if not ok:
            raise SystemExit(f"nu pot citi {fisier}")
        self.fps, self.k, self.poz = self.video.get(cv2.CAP_PROP_FPS) or 25, 0, 0
        self.sar = max(1, round(self.fps / 12.5))
        marime = c.shape[1::-1]
        date = {"latime": marime[0], "inaltime": marime[1], "clipuri": [n for n, *_ in CLIPURI], "ales": self.ales, "zoom": cal is None, "sus": cal == "sus", "detectie": detectii.ETICHETE[self.mod]}
        self.motor, self.det = None, None
        if not self.live:
            self.det = detectii.deschide(fisier)
            if self.det is None:
                raise SystemExit(f"lipsesc detectiile pentru {fisier}: ruleaza detectii.py pe un PC cu NVIDIA sau porneste cu --live")
            self.cap, self.om = self.det, Agresivi(self.det)
        self.om.goleste()
        self.zoom = cal is None
        if self.zoom:
            cb = self.gata.get(fisier) or (self.det.calib if self.det else calib_aproape(self.video, self.om))
            self.gata[fisier] = cb
        else:
            cb = json.loads((AICI / "calib_clipuri.json").read_text(encoding="utf-8"))[fisier]
        self.calib = cb
        self.H, self.forma = citeste_calib(cb)
        self.motor = Motor(forma=self.forma, feed="cam1")
        self.flux = FluxInFundal(FluxMobil(self.H, self.forma, marime)) if self.zoom else Urmaritor(self.H, self.forma)
        date |= {"img_pts": cb["img_pts"], "sol_m": cb["sol_m"]}
        self.video.set(cv2.CAP_PROP_POS_FRAMES, 0)
        S.calibrare = json.dumps({"canal": "calib", "date": date})

    def pas(self):
        """Un cadru. Intoarce t, jpeg, mesajele care pleaca imediat, cele legate de cadru si momentele etapelor
        (S.moment(), cheile din server3d.ETAPE)."""
        mom = {"c0": S.moment()}
        ok, c = self.video.read()
        if not ok:                                       # de la capat; timpul creste mai departe
            self.video.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, c = self.video.read()
            self.poz = 0
            self.om.goleste()
            if self.zoom:
                self.flux.goleste()
            else:
                self.flux.anterior, self.flux.urme = None, []
        mom["c1"] = S.moment()
        t, iute, cu_cadrul = self.k / self.fps, [], []
        if self.det:
            self.det.cadru = self.poz
        if self.k % self.sar == 0:
            if self.zoom:
                v = self.flux(c, t)                      # None cat timp firul inca lucreaza: ramane viteza de dinainte
                L = self.om.pas(t, c)
                capete = [cap_px(o) for o in L]
                px = np.array([k[:2] for k in capete], float).reshape(-1, 2)
                cu_cadrul.append(("suspecti", {"t": t, "tc": round(self.poz / self.fps, 2), "capete": capete, "oameni": [
                    {"nr": o.ordin, "cutie": o.cutie.round().tolist(), "cap": cap_px(o), "scor": round(o.scor, 2), "motiv": o.motiv}
                    for o in sorted(L, key=lambda o: -o.scor) if o.scor >= (PRAG / 2 if o.ordin else PRAG)]}))
            else:
                px = np.asarray(self.cap.detect(c), float).reshape(-1, 2)
                v = self.flux(t, px)
            mom["cd"] = S.moment()
            p = proiecteaza(self.H, px) if len(px) else px
            ny, nx = self.forma
            p = p[((p >= 0) & (p < [nx * CELULA, ny * CELULA])).all(1)] if len(p) else p
            iute.append(("points", {"feed": "cam1", "t": t, "points": p.round(2).tolist()}))
            if v is not None:
                self.motor.flux(t, v[..., 0], v[..., 1])
                iute.append(("flow", S.grile_flux({"feed": "cam1", "t": t, "celula": CELULA}, v[..., 0], v[..., 1])))
            corp = p
            if self.zoom and len(L):                     # de aproape un om ocupa mult loc: cap, umeri, coate, solduri
                k = np.concatenate([o.ist[-1][1][[0, 5, 6, 7, 8, 11, 12]] for o in L if o.ist and o.ist[-1][0] == t] or [np.zeros((0, 3))])
                k = k[k[:, 2] > 0.4][:, :2]
                k = k[k[:, 1] > 0.25 * c.shape[0]]
                corp = proiecteaza(self.H, k) if len(k) else p
                corp = corp[((corp >= 0) & (corp < [nx * CELULA, ny * CELULA])).all(1)]
            self.motor.puncte(t, corp.tolist())
            camp = self.motor.camp()
            if camp is not None:
                iute += S.grile_camp(self.motor, camp)
                if not self.zoom:                        # densitatea de aproape e doar orientativa: fara alerte din ea
                    iute += [("alerts", a) for a in self.motor.alerte(*camp)]
            mom["c2"] = S.moment()
            # tot aici, pe fir, se fac si textele: bucla asyncio doar le trimite
            mom["j0"] = S.moment()
            iute, cu_cadrul = ([(k, d if isinstance(d, bytes) else json.dumps(d, ensure_ascii=False)) for k, d in lista]
                               for lista in (iute, cu_cadrul))
            mom["j1"] = S.moment()
        jpg = S.jpeg(c)
        mom["c3"] = S.moment()
        self.k, self.poz = self.k + 1, self.poz + 1
        return t, jpg, iute, cu_cadrul, mom


def cap_px(o):
    """Centrul capului si raza, din ochi, nas, urechi."""
    b = o.cutie
    k = o.ist[-1][1][:5] if o.ist and o.ist[-1][0] == o.t else np.zeros((0, 3))
    k = k[k[:, 2] > 0.5] if len(k) else k
    lat = b[2] - b[0]
    if len(k) >= 2:
        return [*k[:, :2].mean(0).round(1).tolist(), round(float(max(np.ptp(k[:, 0]) * 0.95, lat * 0.2)), 1)]
    return [round(float(b[0] + lat / 2), 1), round(float(b[1] + lat * 0.3), 1), round(float(lat * 0.28), 1)]


async def ruleaza(p):
    ceas = asyncio.get_running_loop()
    coada, gen, start, sim = deque(), p.generatie, ceas.time(), None
    while True:
        if p.generatie != gen:
            gen = p.generatie
            if sim:
                sim.cancel()
                sim = None
            await asyncio.to_thread(p.deschide)
            coada.clear()
            S.trimite("reincarca", "1")
            start = ceas.time()
        if p.sim:
            sim = sim or asyncio.create_task(S.simulare(argparse.Namespace(de_la=SIM_DE_LA, publica=False)))
            await asyncio.sleep(0.1)
            continue
        t, jpg, iute, cu_cadrul, mom = await asyncio.to_thread(p.pas)
        mom["c4"] = S.moment()
        for canal, d in iute:
            S.trimite(canal, d, mom)
        coada.append((t, jpg, cu_cadrul, mom))
        while coada and coada[0][0] <= t - (S.AVANS if p.motor else 0):
            t1, j, m, mom1 = coada.popleft()
            for canal, d in m:
                S.trimite(canal, d)
            S.trimite_cadru(t1, j, mom1)
        intarziere = ceas.time() - start - p.k / p.fps
        if intarziere > 0.5:
            start += intarziere                          # placa nu tine pasul: nu fugim dupa ceas
        await asyncio.sleep(max(0, -intarziere))         # 0, nu 0.001: pe Windows un somn de 1 ms tine ~8 ms


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", type=int, default=8768)
    a.add_argument("--clip", type=int, default=0)
    a.add_argument("--live", action="store_true", help="detectie live si fara NVIDIA (incet)")
    a.add_argument("--din-fisier", action="store_true", help="detectiile salvate, chiar daca ai NVIDIA: 25 cadre/s stabil")
    a.add_argument("--latime-video", type=int, default=S.LATIME_VIDEO, help="px, cat de lata pleaca imaginea spre pagina")
    a = a.parse_args()
    S.LATIME_VIDEO = a.latime_video
    p = Proba(a.clip, a.live, a.din_fisier)

    async def alege(cerere):
        k = int(cerere.match_info["k"])
        if not 0 <= k < len(CLIPURI):
            raise web.HTTPNotFound()
        p.ales, p.generatie = k, p.generatie + 1
        return web.Response(text="ok")

    async def porneste(app):
        app["treaba"] = asyncio.create_task(ruleaza(p))
        app["treaba"].add_done_callback(lambda s: s.cancelled() or s.result())

    async def acasa(_):
        raise web.HTTPFound("/clip")

    async def pagina(_):
        return web.FileResponse(S.WEB / "index.html")

    async def alerte(_):
        return web.FileResponse(S.WEB / "alerte.html")

    async def fara_cache(_, r):
        r.headers["Cache-Control"] = "no-cache"

    app = web.Application()
    app.on_response_prepare.append(fara_cache)
    app.on_startup.append(porneste)
    app.add_routes([web.get("/clip", pagina), web.get("/", acasa), web.get("/alerte", alerte), web.get("/ws", S.ws),
                    web.post("/alege/{k}", alege), web.static("/", S.WEB)])
    print(f"http://localhost:{a.port}/clip   alertele explicate: http://localhost:{a.port}/alerte", flush=True)
    web.run_app(app, host="127.0.0.1", port=a.port, print=None)


if __name__ == "__main__":
    main()
