"""Serverul paginilor. Trimite mesajele prin WebSocket, exact ca in contract.

  http://localhost:8766/       lichidul 3D, camera libera     (/?curat = fara panouri, pentru iframe)
  http://localhost:8766/clip   stanga clipul cu capete si plasa, dreapta fluidul din ACELASI unghi
  http://localhost:8766/unghi  doar fluidul, din unghiul clipului: pentru ecranul lui Rares (?vedere3d=)
  http://localhost:8766/alerte pentru manageri: fiecare alerta explicata (prag, trend, formula, articol)

  python server3d.py --de-la 20                                      simularea, fara Redis
  python server3d.py --de-la 20 --publica                            simularea trimite si points + flow in Redis;
                                                                     motor.py raspunde cu field, presiune, alerts
  python server3d.py --redis --feed cam1 --video clip.mp4 --calib calib.json
        points de la Anne + clipul; ruleaza si motor.py
        --flux   calculeaza chiar el vitezele din clip si le publica pe "flow" (daca Anne trimite doar puncte)
"""
import argparse
import asyncio
import json
import struct
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from aiohttp import WSMsgType, web

from comun import CELULA, REDIS, text
from generator import Multime, mesaje
from motor import Motor
from vizual import CALIB_SIM, CameraSim, Farneback, alege_calib, citeste_calib, deschide

WEB = Path(__file__).parent / "web"
CANALE = ("points", "flow", "field", "presiune", "alerts")
AVANS = 0.35        # s: datele pleaca inaintea cadrului, cat ii ia paginii sa le netezeasca
clienti = {}        # websocket -> (coada lui, vrea si clipul)
calibrare = None    # mesajul "calib", trimis primul fiecarui client nou
_BAZA = time.time() - time.perf_counter()


def moment():
    """Secunde de la 1970, cu rezolutia lui perf_counter: time.time() din Python 3.12 pe Windows sare cate 15,6 ms."""
    return _BAZA + time.perf_counter()


def pune(q, mesaj):
    """Pentru coada spre Redis (--publica): cand e plina, pleaca cel mai vechi."""
    if q.full():
        q.get_nowait()
    q.put_nowait(mesaj)


# Momentele etapelor (moment()), in ordinea in care pleaca spre pagina la ?masoara; dupa ele vin intrarea in
# asteptare, iesirea din ea si cate mesaje asteptau.
ETAPE = ("c0", "c1", "cd", "c2", "c3", "c4", "j0", "j1")
#  c0 incepe citirea cadrului   c1 cadrul e citit   cd detectia si vitezele gata   c2 motorul gata
#  c3 JPEG-ul gata   c4 bucla a primit rezultatul de pe fir   j0..j1 transformarea in text sau octeti
#
# Mesajele binare au acelasi antet: tip (4 octeti, "JPEG" sau "GRIL"), n (uint32), t (float64), n momente
# (float64, doar la ?masoara), apoi continutul. Fara ?masoara n = 0.
LATIME_VIDEO = 1280     # px: imaginea pleaca spre pagina la cel mult atat; panoul video e cam de 1000 px pe ecran
CALITATE_JPEG = 80
INLOCUIBILE = {"cadru", "field", "presiune", "flow", "points", "suspecti"}   # din acestea conteaza doar ultimul
# Pagina managerilor (/alerte) primeste doar canalele astea, plus ultimele alerte cand se conecteaza,
# ca sa nu fie goala daca e deschisa dupa ce a inceput alerta.
CANALE_ALERTE = {"alerts", "calib", "reincarca", "field", "presiune"}
alerte_recente = deque(maxlen=40)     # (moment(), alerta ca text JSON)
LIPSA = {"u8": 255, "u16": 65535, "i16": -32768}                             # valoarea care inseamna NaN


def binar(tip, t, continut):
    return tip + struct.pack("<Id", 0, t) + continut


def grile(canal, antet, *grile_):
    """Campurile pe grid ca octeti in loc de JSON: (nume, matrice, tip, pas), cu valoarea = intreg x pas.

    Pasul e rotunjirea pe care o aveau si in JSON, deci nu se pierde nimic; NaN pleaca drept LIPSA[tip].
    Dupa antetul binar: lungimea L (uint32), antetul JSON pe L octeti, apoi grilele, fiecare de la un multiplu de 4.
    """
    ny, nx = np.shape(grile_[0][1])
    parti, desc = [], []
    for nume, a, tip, pas in grile_:
        a = np.asarray(a, float)
        dt, lipsa = np.dtype("<" + {"u8": "u1", "u16": "u2", "i16": "i2"}[tip]), LIPSA[tip]
        info = np.iinfo(dt)
        q = np.clip(np.round(np.nan_to_num(a, nan=0.0) / pas), info.min + (lipsa == info.min), info.max - (lipsa == info.max))
        b = np.where(np.isfinite(a), q, lipsa).astype(dt).tobytes()
        parti.append(b + b"\0" * (-len(b) % 4))
        desc.append([nume, tip, pas])
    j = json.dumps({**antet, "canal": canal, "ny": ny, "nx": nx, "grile": desc}, ensure_ascii=False).encode()
    j += b" " * (-len(j) % 4)
    return binar(b"GRIL", antet["t"], struct.pack("<I", len(j)) + j + b"".join(parti))


def grile_camp(m, camp):
    """Ca motor.mesaje_camp, dar binar: densitatea pe "field", presiunea si riscul pe "presiune"."""
    rho, _, p, risc = camp
    antet = {"feed": m.feed, "t": m.t, "celula": CELULA}
    return [("field", grile("field", antet, ("densitate", rho, "u16", 0.01))),
            ("presiune", grile("presiune", antet, ("presiune", p, "i16", 0.0001), ("risc", risc, "u8", 1)))]


def grile_flux(antet, vx, vy):
    return grile("flow", antet, ("vx", vx, "i16", 0.001), ("vy", vy, "i16", 0.001))


class Client:
    """Ce asteapta sa plece spre o pagina.

    Din cadre si campuri asteapta doar ultimul: unul nou il inlocuieste pe cel vechi, deci o pagina lenta sare peste
    cadre in loc sa le primeasca pe toate cu intarziere. Alertele, calibrarea si "reincarca" pleaca toate, in ordine.
    """

    def __init__(self, clip, masoara, doar=None):
        self.clip, self.masoara, self.doar = clip, masoara, doar
        self.ultime, self.coada, self.semn = {}, deque(maxlen=500), asyncio.Event()
        self.inlocuite = 0

    def pune(self, canal, mesaj, m=None):
        if self.doar and canal not in self.doar:
            return
        x = (mesaj, moment(), m)
        if canal in INLOCUIBILE:
            if self.ultime.pop(canal, None) is not None:
                self.inlocuite += 1
            self.ultime[canal] = x                    # la coada: pleaca in ordinea in care au venit
        else:
            self.coada.append(x)
        self.semn.set()

    def __len__(self):
        return len(self.coada) + len(self.ultime)

    async def urmatorul(self):
        while not (self.coada or self.ultime):
            self.semn.clear()
            await self.semn.wait()
        return self.coada.popleft() if self.coada else self.ultime.pop(next(iter(self.ultime)))


def trimite(canal, date, m=None):
    """date e text JSON sau octeti (grile())."""
    s = date if isinstance(date, bytes) else '{"canal":"%s","date":%s}' % (canal, date)
    if canal == "alerts":
        alerte_recente.append((moment(), date))
    elif canal == "reincarca":
        alerte_recente.clear()                           # alt clip: alertele vechi nu mai sunt despre ce se vede
    for c in clienti.values():
        c.pune(canal, s, m)


def vrea_clip():
    return any(c.clip for c in clienti.values())


def trimite_cadru(t, jpg, m=None):
    b = binar(b"JPEG", t, jpg)
    for c in clienti.values():
        if c.clip:
            c.pune("cadru", b, m)


def cu_momente(x, q0, q1, n, m):
    """Mesajul cu momentele etapelor: in antetul binar (n > 0), ca "m" in plicul JSON la text."""
    v = [(m or {}).get(k, 0.0) for k in ETAPE] + [q0, q1, float(n)]
    if isinstance(x, bytes):
        return x[:4] + struct.pack("<I", len(v)) + x[8:16] + struct.pack(f"<{len(v)}d", *v) + x[16:]
    return x[:-1] + ',"m":[%s]}' % ",".join("%.6f" % a for a in v)


class Statistici:
    """Ce vede serverul pentru un client care masoara, pe ultima secunda."""

    def __init__(self, c):
        self.c, self.inlocuite = c, 0
        self.goleste()

    def goleste(self):
        self.trimiteri, self.octeti, self.cadre, self.coada_max = [], 0, 0, 0

    def trimis(self, x, n, durata):
        self.trimiteri.append(durata)
        self.octeti += len(x)
        self.cadre += x[:4] == b"JPEG"
        self.coada_max = max(self.coada_max, n)

    def raport(self, intarziere_bucla):
        t = sorted(self.trimiteri) or [0.0]
        d = {"coada": len(self.c), "coada_max": self.coada_max, "inlocuite": self.c.inlocuite - self.inlocuite,
             "mesaje": len(self.trimiteri), "cadre": self.cadre, "kb": round(self.octeti / 1024),
             "trimitere_ms": [round(1000 * t[len(t) // 2], 2), round(1000 * t[-1], 2)],
             "bucla_ms": round(1000 * intarziere_bucla, 1)}
        self.inlocuite = self.c.inlocuite
        self.goleste()
        return d


def jpeg(cadru):
    """Cadrul pentru pagina: micsorat la LATIME_VIDEO (detectia a lucrat deja pe cel intreg)."""
    if cadru.shape[1] > LATIME_VIDEO:
        k = LATIME_VIDEO / cadru.shape[1]
        cadru = cv2.resize(cadru, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", cadru, [cv2.IMWRITE_JPEG_QUALITY, CALITATE_JPEG])[1].tobytes()


async def simulare(a):
    """20 de pasi pe secunda pentru imagine, datele la fiecare al doilea (10 Hz)."""
    g, m, dt = Multime(), Motor(), 0.05
    for k in range(100, 0, -1):
        g.pas(max(0, a.de_la - k * dt), dt)
    camera = CameraSim(citeste_calib(CALIB_SIM)[0], len(g.rar))
    ceas, intarziate = asyncio.get_running_loop(), deque()

    def imagine(poz):
        m = {"c0": moment()}
        c = camera(poz)
        m["c2"] = moment()
        return jpeg(c), m | {"c3": moment()}

    # Imaginea (~25 ms la 2400 de oameni) se deseneaza pe fir in timp ce bucla face pasul urmator; cel mult una
    # odata. Inainte bucla o astepta, iar pasul trecea de 50 ms: pleca 16 cadre/s din 20. Cand firul termina si
    # intre timp a venit un pas nou, il ia pe acela pe loc; altfel il ia la urmatorul pas.
    lucru, desenat, ultim = None, None, None             # desenat: t-ul ultimei imagini pornite; ultim: al ultimului pas

    def porneste(t):
        nonlocal lucru, desenat
        lucru, desenat = asyncio.ensure_future(asyncio.to_thread(imagine, g.anterior.copy())), t
        lucru.add_done_callback(lambda v: gata(t, v))

    def gata(t, viitor):
        nonlocal lucru
        lucru = None
        if viitor.cancelled():
            return
        if viitor.exception() is not None:
            print("imaginea simularii:", repr(viitor.exception()), flush=True)
        elif vrea_clip():
            jpg, mom = viitor.result()
            intarziate.append((t, jpg, mom | {"c4": moment()}))
            if ultim != desenat:                         # ruleaza intre pasi, deci g.anterior e chiar pasul `ultim`
                porneste(ultim)

    start, i = ceas.time(), 0
    while True:
        t = round(a.de_la + i * dt, 3)
        p, f = mesaje(g, t, dt, t, "sim", 0.03)
        if i % 2 == 0:
            m.flux(t, f["vx"], f["vy"])
            m.puncte(t, p["points"])
            camp = m.camp()
            antet = {k: f[k] for k in ("feed", "t", "celula")}
            trimite("flow", grile_flux(antet, np.asarray(f["vx"], float), np.asarray(f["vy"], float)))
            trimite("points", json.dumps(p))
            if a.publica:
                pune(a.iesire, (("flow", text(f)), ("points", text(p))))
            for canal, d in grile_camp(m, camp):
                trimite(canal, d)
            for al in m.alerte(*camp):
                trimite("alerts", json.dumps(al, ensure_ascii=False))
        ultim = t
        if vrea_clip():
            if lucru is None:                            # altfel firul inca deseneaza: il ia cand termina
                porneste(t)
            # 1e-6 (Mihai): t - AVANS iese uneori cu un fir sub t-ul cadrului (30,40 - 0,35 = 30,0499...). Cadrul
            # pleca abia la pasul urmator, odata cu urmatorul, care il inlocuia: 15,7 cadre/s din 20 in loc de 19,6.
            while intarziate and intarziate[0][0] <= t - AVANS + 1e-6:
                trimite_cadru(*intarziate.popleft())
        else:
            intarziate.clear()
        i += 1
        await asyncio.sleep(max(0, start + i * dt - ceas.time()))


async def publica(a):
    """Separat de simulare: daca Redis cade sau e lent, imaginea merge mai departe."""
    import redis.asyncio as redis
    r, mers = redis.from_url(a.redis_url, socket_connect_timeout=3, socket_timeout=3), None
    while True:
        p = r.pipeline(transaction=False)
        for canal, mesaj in await a.iesire.get():
            p.publish(canal, mesaj)
        try:
            await p.execute()
            ok = True
        except (redis.RedisError, OSError) as e:
            ok, eroare = False, e
        if ok != mers:
            mers = ok
            print(f"public in {a.redis_url}" if ok else f"Redis nu raspunde: {eroare}", flush=True)


async def asculta(a, la_mesaj):
    import redis.asyncio as redis
    while True:
        try:
            sub = a.r.pubsub(ignore_subscribe_messages=True)
            await sub.subscribe(*CANALE)
            print("conectat la Redis", flush=True)
            async for msg in sub.listen():
                try:
                    d = json.loads(msg["data"])
                    if d.get("feed", a.feed) == a.feed:
                        la_mesaj(msg["channel"].decode(), d)
                except (ValueError, AttributeError, KeyError, TypeError) as e:
                    print(f"mesaj gresit pe {msg['channel'].decode()}: {e!r}", flush=True)
        except (redis.RedisError, OSError) as e:
            print(f"Redis: {e}. Reincerc in 2 s.", flush=True)
            await asyncio.sleep(2)


class Clip:
    """Reda clipul in ritmul in care vin punctele, ca imaginea si datele sa fie de la acelasi moment.

    t din mesaje e secunda din clip. Daca e ora ceasului, primul mesaj e socotit inceputul clipului.
    """

    def __init__(self, a, calib):
        self.a = a
        self.cap, self.fps = deschide(a.video)
        self.n = max(1, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        self.H, self.forma = citeste_calib(calib)
        self.pozitie, self.cadru = -1, None
        self.coada, self.t0, self.ultim, self.cap_redare = deque(), None, None, None
        self.flux, self.t_flux = None, None

    def mesaj(self, canal, d):
        if canal == "points":
            if self.t0 is None:
                self.t0 = d["t"] if d["t"] > 1e8 else 0.0
            t = d["t"] - self.t0
            if self.ultim is not None and not -1 < t - self.ultim < 10:
                self.coada.clear()                       # clipul a luat-o de la capat
                self.cap_redare = None
            self.ultim = t
        if self.t0 is not None:
            # pagina primeste t in secunde de clip, la fel ca al cadrelor
            d = {**d, "t": d["t"] - self.t0}
            self.coada.append((d["t"], canal, json.dumps(d, ensure_ascii=False)))

    def citeste(self, tinta):
        if tinta < self.pozitie or tinta > self.pozitie + 60:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, tinta)
            self.pozitie, self.flux = tinta - 1, None
        while self.pozitie < tinta:
            ok, c = self.cap.read()
            self.pozitie += 1
            self.cadru = c if ok else self.cadru
        return self.cadru

    def pas(self, t):
        """Ruleaza pe alt fir: cadrul de la t ca jpeg si, la ~10 Hz, vitezele din clip."""
        tinta = int(t * self.fps) % self.n
        if tinta == self.pozitie:
            return None, None
        cadru, v = self.citeste(tinta), None
        if cadru is None:
            return None, None
        if self.a.flux:
            if self.flux is None:
                self.flux, self.t_flux = Farneback(self.H, self.forma, cadru.shape[1::-1]), None
            if self.t_flux is None or tinta / self.fps - self.t_flux >= 0.095:
                dt = tinta / self.fps - self.t_flux if self.t_flux is not None else 1.0
                v, self.t_flux = self.flux(cadru, dt), tinta / self.fps
        return jpeg(cadru), v

    async def ruleaza(self):
        ceas = asyncio.get_running_loop()
        inainte = ceas.time()
        while True:
            await asyncio.sleep(1 / min(self.fps, 30))
            acum = ceas.time()
            dt, inainte = acum - inainte, acum
            if self.ultim is None:
                continue
            if self.cap_redare is None or self.ultim - self.cap_redare > 4:
                self.cap_redare = max(0.0, self.ultim - 0.6)
            # ramane cu ~0,6 s in urma ultimelor puncte; daca detectia e lenta, incetineste si clipul
            self.cap_redare += dt * min(max((self.ultim - self.cap_redare) / 0.6, 0), 1.5)
            t = self.cap_redare
            while self.coada and self.coada[0][0] <= t + AVANS:
                _, canal, mesaj = self.coada.popleft()
                trimite(canal, mesaj)
            jpg, v = await asyncio.to_thread(self.pas, t)
            if jpg:
                trimite_cadru(t, jpg)
            if v is not None:
                # null acolo unde camera nu vede solul; NaN nu e JSON valid
                vx, vy = ([[None if x != x else round(x, 3) for x in r] for r in v[..., k].tolist()] for k in (0, 1))
                await self.a.r.publish("flow", text(
                    {"feed": self.a.feed, "t": self.ultim + self.t0, "celula": CELULA, "vx": vx, "vy": vy}))


async def ws(cerere):
    """/ws?clip=1 primeste si cadrele. Cu &masoara=1: momentele etapelor, ping-uri pentru ceas, raport pe secunda.

    /ws?alerte=1 (pagina managerilor): doar CANALE_ALERTE, iar la conectare ultimele alerte, fiecare cu
    "vechime" (secunde de cand a plecat) langa "date".
    """
    s = web.WebSocketResponse(heartbeat=20, compress=False)
    await s.prepare(cerere)
    masoara = "masoara" in cerere.query
    manageri = "alerte" in cerere.query
    c = Client("clip" in cerere.query and not manageri, masoara, CANALE_ALERTE if manageri else None)
    stat = Statistici(c)
    if calibrare:
        c.pune("calib", calibrare)
    if manageri:
        acum = moment()
        for t, a in alerte_recente:
            c.pune("alerts", '{"canal":"alerts","date":%s,"vechime":%.1f}' % (a, acum - t))
    clienti[s] = c

    async def scrie():
        while True:
            x, q0, m = await c.urmatorul()
            if masoara:
                q1 = moment()
                x = cu_momente(x, q0, q1, len(c), m)
            await (s.send_bytes(x) if isinstance(x, bytes) else s.send_str(x))
            if masoara:
                stat.trimis(x, len(c), moment() - q1)

    async def raporteaza():
        """O data pe secunda: ce astepta, ce s-a inlocuit, cat a durat trimiterea, cat de ocupata e bucla asyncio."""
        ceas = asyncio.get_running_loop()
        while True:
            intarziere = 0.0
            for _ in range(20):
                a = ceas.time()
                await asyncio.sleep(0.05)
                intarziere = max(intarziere, ceas.time() - a - 0.05)
            await s.send_str(json.dumps({"canal": "_server", "date": stat.raport(intarziere)}))

    sarcini = [asyncio.create_task(scrie())] + ([asyncio.create_task(raporteaza())] if masoara else [])
    try:
        async for msg in s:
            if msg.type == WSMsgType.ERROR:
                break
            if masoara and msg.type == WSMsgType.TEXT:
                # ping-ul paginii pleaca inapoi imediat, pe langa coada: din el pagina isi aliniaza ceasul cu al serverului
                try:
                    tb = json.loads(msg.data).get("ping")
                except (ValueError, AttributeError):
                    tb = None
                if tb is not None:
                    await s.send_str(json.dumps({"canal": "_pong", "date": {"tb": tb, "ts": moment()}}))
    finally:
        for x in sarcini:
            x.cancel()
        del clienti[s]
    return s


def main():
    global calibrare
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--redis", nargs="?", const="", help="live din Redis (optional adresa)")
    a.add_argument("--feed", default="sim")
    a.add_argument("--video", help="clipul pe care Anne detecteaza capetele")
    a.add_argument("--calib", help="calib.json {img_pts, sol_m}")
    a.add_argument("--calib-feed", help="intrarea din calib.json, daca difera de --feed (ex. ht21-04)")
    a.add_argument("--flux", action="store_true", help="calculeaza vitezele din clip si le publica pe flow")
    a.add_argument("--de-la", type=float, default=0)
    a.add_argument("--port", type=int, default=8766, help="8765 e puntea lui Sebi")
    a.add_argument("--publica", action="store_true", help="simularea trimite points si flow in Redis")
    a.add_argument("--retea", action="store_true", help="accesibil si colegilor din retea")
    a = a.parse_args()
    if a.video and (a.redis is None or not a.calib):
        raise SystemExit("--video are nevoie de --redis si de --calib calib.json")
    if a.publica and a.redis is not None:
        raise SystemExit("--publica e pentru simulare, fara --redis")
    if a.calib and a.redis is None:
        raise SystemExit("--calib are nevoie de --redis")
    if a.flux and not a.video:
        raise SystemExit("--flux are nevoie de --video")

    calib, marime, clip = CALIB_SIM, (1280, 720), None
    if a.video:
        cap = cv2.VideoCapture(a.video)
        marime = [int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)]
        cap.release()
        if not all(marime):
            raise SystemExit(f"nu pot deschide clipul {a.video}")
        calib = alege_calib(a.calib, a.calib_feed or a.feed, marime)
        clip = Clip(a, calib)
    elif a.calib:                       # fara clip: capetele si plasa pe fundal negru, din unghiul camerei
        calib = alege_calib(a.calib, a.calib_feed or a.feed)
        marime = calib.get("img_size", (1920, 1080))
    if a.calib or a.redis is None:
        calibrare = json.dumps({"canal": "calib", "date": {
            "img_pts": calib["img_pts"], "sol_m": calib["sol_m"], "latime": marime[0], "inaltime": marime[1]}})

    async def porneste(app):
        if a.redis is None:
            treburi = [simulare(a)]
            if a.publica:
                a.redis_url, a.iesire = REDIS, asyncio.Queue(3)
                treburi.append(publica(a))
        else:
            import redis.asyncio as redis
            a.r = redis.from_url(a.redis or REDIS)
            treburi = [asculta(a, clip.mesaj if clip else
                               lambda c, d: trimite(c, json.dumps(d, ensure_ascii=False)))]
            if clip:
                treburi.append(clip.ruleaza())
        app["treburi"] = [asyncio.create_task(x) for x in treburi]
        for x in app["treburi"]:
            x.add_done_callback(lambda s: s.cancelled() or s.result())

    async def pagina(_):
        return web.FileResponse(WEB / "index.html")

    async def alerte(_):
        return web.FileResponse(WEB / "alerte.html")

    async def fara_cache(_, raspuns):
        raspuns.headers["Cache-Control"] = "no-cache"      # altfel browserul tine fluid.js vechi dupa o modificare

    app = web.Application()
    app.on_response_prepare.append(fara_cache)
    app.on_startup.append(porneste)
    app.add_routes([web.get("/", pagina), web.get("/clip", pagina), web.get("/unghi", pagina), web.get("/alerte", alerte),
                    web.get("/ws", ws), web.static("/", WEB)])
    print(f"http://localhost:{a.port}   si   http://localhost:{a.port}/clip   alertele explicate: /alerte", flush=True)
    web.run_app(app, host="0.0.0.0" if a.retea else "127.0.0.1", port=a.port, print=None)


if __name__ == "__main__":
    main()
