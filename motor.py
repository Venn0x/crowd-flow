"""Motorul fizic: citeste "points" si "flow", publica "field", "presiune" si "alerts".

  points    {feed, t, points: [[x, y], ...]}                     metri
  flow      {feed, t, celula: 0.5, vx: [[...]], vy: [[...]]}     m/s
  field     {feed, t, celula: 0.5, densitate: [[...]]}           oameni/m2
  presiune  {feed, t, celula: 0.5, presiune: [[...]], risc: [[0..3]]}   1/s2
  alerts    {t, feed, nivel: info|atentie|critic, tip, celula: [i, j], valoare, mesaj}
            celula e locul cel mai grav: densitate[i][j], deci i = rand (y), j = coloana (x)

Formulele, pentru fiecare celula de 0,5 m:
  densitatea   rho = suma oamenilor din jur, ponderati gaussian, pe m2             [1/m2]
  varianta     Var = <|v|^2> - |<v>|^2, media <> pe vecini (~1 m) si pe ultimele 2 s [m2/s2]
  presiunea    P   = rho * Var   (Helbing, Johansson, Al-Abideen 2007)              [1/s2]

  python motor.py                     # redis local
  python motor.py --redis redis://IP:6379/0
"""
import argparse
import json
import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np
import redis
from scipy.ndimage import label

from comun import CELULA, conectare, densitate, netezire, puncte_din, text


@dataclass
class Praguri:
    rho: float = 4.0         # peste ~4/m2 multimea incepe sa se miste ca un fluid (Gu et al. 2025)
    rho_mare: float = 7.0    # Fruin: ~7/m2, masa aproape fluida, omul nu mai controleaza miscarea
    rho_extrem: float = 9.0  # alegerea noastra
    p: float = 0.02          # Helbing 2007: de aici incepe turbulenta multimii
    p_mare: float = 0.04     # alegerea noastra: dublul pragului


FEREASTRA = 2.0       # s, pentru varianta vitezei
CELULE_MIN = 4        # o zona de alerta are cel putin 1 m2
CONFIRMARE = 1.0      # s, cat trebuie sa tina pragul inainte de alerta
REPETARE = 5.0        # s, la cat se retrimite o alerta care continua
UITARE = 3.0          # s, dupa cat timp sub prag se inchide o alerta
FORMA_IMPLICITA = (26, 48)
NIVELURI = {1: "info", 2: "atentie", 3: "critic"}


def ro(x, zecimale):
    return f"{x:.{zecimale}f}".replace(".", ",")


def nivel_risc(rho, p, pr):
    """0 normal, 1 info, 2 atentie, 3 critic."""
    dens = rho >= pr.rho
    risc = dens.astype(int)
    risc[(dens & (p >= pr.p)) | (rho >= pr.rho_mare)] = 2
    risc[(dens & (p >= pr.p_mare)) | (rho >= pr.rho_extrem)] = 3
    return risc


class Motor:
    """Starea unui singur feed."""

    def __init__(self, praguri=None, forma=FORMA_IMPLICITA, feed="sim"):
        self.feed = feed
        self.pr, self.forma = praguri or Praguri(), forma
        self.reset()

    def reset(self):
        self.t = None
        self.rhos, self.fluxuri, self.active = deque(), deque(), []
        self.in_afara = 0.0

    def _timp(self, t):
        if self.t is not None and (t < self.t - 1 or t > self.t + 10):
            self.reset()                 # clipul a luat-o de la capat sau sursa a fost repornita
        self.t = t if self.t is None else max(self.t, t)

    def puncte(self, t, pts):
        self._timp(t)
        pts = np.asarray(pts, float).reshape(-1, 2)
        ny, nx = self.forma
        afara = ((pts < 0) | (pts >= [nx * CELULA, ny * CELULA])).any(1)
        self.in_afara = afara.mean() if len(pts) else 0.0
        self.rhos.append((t, densitate(pts, self.forma)))

    def flux(self, t, vx, vy):
        self._timp(t)
        v = np.array([vx, vy], float)    # null din JSON devine NaN
        if v.shape[1:] != self.forma:    # gridul il da fluxul, ca sa mearga pe orice clip
            self.forma = v.shape[1:]
            self.rhos.clear()
            self.fluxuri.clear()
        self.fluxuri.append((t, v))

    def camp(self):
        """(rho, varianta, presiune, risc) sau None daca inca nu sunt puncte."""
        for q in (self.rhos, self.fluxuri):
            while q and q[0][0] < self.t - FEREASTRA:
                q.popleft()
        if not self.rhos:
            return None
        # media pe ultima secunda: un cap ratat intr-un cadru nu face harta sa palpaie
        ultim = self.rhos[-1][0]
        rho = np.mean([m for t, m in self.rhos if t >= ultim - 1], axis=0)
        var = np.zeros(self.forma)
        if len(self.fluxuri) > 1:
            v = np.stack([v for _, v in self.fluxuri])          # timp x 2 x ny x nx
            bun = np.isfinite(v).all(1)
            v = np.where(bun[:, None], v, 0)
            # ponderea e rho: celulele goale nu au viteza, deci nu trebuie sa creeze varianta
            w = np.where(rho > 0.5, rho, 0) * bun
            s0 = netezire(w.sum(0))
            s1 = np.stack([netezire((w * v[:, k]).sum(0)) for k in (0, 1)])
            s2 = netezire((w * (v**2).sum(1)).sum(0))
            ok = (s0 > 1e-6) & (rho > 0.5)
            s0 = np.where(ok, s0, 1)
            var = np.where(ok, np.maximum(s2 / s0 - ((s1 / s0) ** 2).sum(0), 0), 0)
        p = rho * var
        return rho, var, p, nivel_risc(rho, p, self.pr)

    def zone(self, rho, var, p, risc):
        """Petele de celule alaturate peste prag; severitatea = cel mai mare nivel cu >= 1 m2."""
        pete, n = label(risc >= 1, structure=np.ones((3, 3)))
        for k in range(1, n + 1):
            pata = pete == k
            sev = next((s for s in (3, 2, 1) if (pata & (risc >= s)).sum() >= CELULE_MIN), 0)
            if not sev:
                continue
            z = pata & (risc >= sev)
            iy, ix = np.nonzero(z)
            arie = len(ix) * CELULA**2
            # cifrele vin toate din aceeasi celula, ca P = rho * Var sa se verifice din mesaj
            din_presiune = p[z].max() >= self.pr.p
            vf = np.unravel_index(np.argmax(np.where(z, p if din_presiune else rho, -1)), p.shape)
            yield {"x": (ix.mean() + .5) * CELULA, "y": (iy.mean() + .5) * CELULA,
                   "r": np.sqrt(arie / np.pi), "sev": sev, "arie": arie,
                   "tip": "presiune" if din_presiune else "densitate", "celula": [int(vf[0]), int(vf[1])],
                   "rho": rho[vf], "var": var[vf], "p": p[vf]}

    def motiv(self, z):
        pr = self.pr
        prag = max(x for x in (pr.rho, pr.rho_mare, pr.rho_extrem) if x <= max(z["rho"], pr.rho))
        s = f"densitate {ro(z['rho'], 1)}/m² (prag {ro(prag, 0)})"
        if len(self.fluxuri) < 2:
            s += ", presiune necunoscută (lipsesc vitezele)"
        else:
            prag = pr.p_mare if z["p"] >= pr.p_mare else pr.p
            s += (f", presiune {ro(z['p'], 3)} 1/s² ({'peste' if z['p'] >= prag else 'sub'} pragul "
                  f"{ro(prag, 2)}) = densitate × varianța vitezei {ro(z['var'], 4)} m²/s²")
        return s + f", pe {ro(z['arie'], 1)} m²"

    def alerte(self, *camp):
        """Alertele noi: cand pragul tine CONFIRMARE s, cand severitatea creste, apoi la REPETARE s."""
        out = []
        for z in self.zone(*camp):
            a = next((a for a in self.active if np.hypot(a["x"] - z["x"], a["y"] - z["y"])
                      < max(a["r"], z["r"]) + 1), None)
            if a is None:
                a = {"din": {}, "trimis": -np.inf, "sev": 0}
                self.active.append(a)
            a.update(x=z["x"], y=z["y"], r=z["r"], vazut=self.t)
            a["din"] = {s: a["din"].get(s, self.t) for s in range(1, z["sev"] + 1)}
            sev = max((s for s, t0 in a["din"].items() if self.t - t0 >= CONFIRMARE), default=0)
            if sev and sev == z["sev"] and (sev > a["sev"] or self.t - a["trimis"] >= REPETARE):
                a.update(sev=sev, trimis=self.t)
                valoare = round(float(z["p"]), 4) if z["tip"] == "presiune" else round(float(z["rho"]), 2)
                out.append({"t": self.t, "feed": self.feed, "nivel": NIVELURI[sev], "tip": z["tip"],
                            "celula": z["celula"], "valoare": valoare, "mesaj": self.motiv(z)})
        self.active = [a for a in self.active if self.t - a["vazut"] < UITARE]
        return out


def mesaje_camp(m, camp):
    """Perechi (canal, mesaj): densitatea pe "field", presiunea si riscul pe "presiune"."""
    rho, _, p, risc = camp
    antet = {"feed": m.feed, "t": m.t, "celula": CELULA}
    return [("field", {**antet, "densitate": rho.round(2).tolist()}),
            ("presiune", {**antet, "presiune": p.round(4).tolist(), "risc": risc.tolist()})]


class Iesire(threading.Thread):
    """Trimite pe alt fir: drumul pana la Redis dureaza ~30 ms, timp in care motorul trebuie sa citeasca.

    Daca reteaua nu tine pasul, hartile vechi sunt inlocuite de cele noi; alertele nu se pierd.
    """

    def __init__(self, r):
        super().__init__(daemon=True)
        self.r, self.harti, self.alerte, self.eroare = r, {}, [], None
        self.semn = threading.Condition()
        self.start()

    def pune(self, feed, harti, alerte):
        if self.eroare:
            raise self.eroare
        with self.semn:
            self.harti.update({(feed, canal): d for canal, d in harti})
            self.alerte += alerte
            self.semn.notify()

    def run(self):
        while True:
            with self.semn:
                while not self.harti and not self.alerte:
                    self.semn.wait()
                harti, self.harti, alerte, self.alerte = self.harti, {}, self.alerte, []
            try:
                p = self.r.pipeline(transaction=False)
                for (_, canal), d in harti.items():
                    p.publish(canal, text(d))
                for al in alerte:
                    p.publish("alerts", text(al))
                p.execute()
            except (redis.RedisError, OSError) as e:
                self.eroare = e
                return


def ruleaza(r, hz, praguri, motoare, publicat, fara):
    sub = r.pubsub(ignore_subscribe_messages=True)
    sub.subscribe("points", "flow")
    iesire, raport = Iesire(r), time.time()
    while True:
        msg = sub.get_message(timeout=0.05)
        if msg:
            try:
                d = json.loads(msg["data"])
                feed = d.get("feed", "")
                if feed in fara:
                    continue
                m = motoare.setdefault(feed, Motor(praguri, feed=feed))
                if msg["channel"] == b"points":
                    m.puncte(d["t"], puncte_din(d))
                else:
                    if d.get("celula", CELULA) != CELULA:
                        raise ValueError(f"celula {d['celula']}, astept {CELULA}")
                    m.flux(d["t"], d["vx"], d["vy"])
            except (ValueError, KeyError, TypeError) as e:
                print(f"mesaj gresit pe {msg['channel'].decode()}: {e!r}", flush=True)
                continue
            if msg["channel"] == b"points" and time.time() - publicat.get(feed, 0) >= 0.9 / hz:
                publicat[feed] = time.time()
                camp = m.camp()
                if camp:
                    alerte = m.alerte(*camp)
                    iesire.pune(feed, mesaje_camp(m, camp), alerte)
                    for al in alerte:
                        print(f"[{feed}] {al['nivel'].upper()} {al['mesaj']}", flush=True)
        if time.time() - raport > 5:
            raport = time.time()
            for feed, m in motoare.items():
                if not m.fluxuri:
                    print(f"[{feed}] nu vine nimic pe flow: presiunea e 0, riscul doar din densitate", flush=True)
                if m.in_afara > 0.05:
                    print(f"[{feed}] {m.in_afara:.0%} din puncte sunt in afara gridului: verifica originea din calib.json", flush=True)


def main():
    d = Praguri()
    a = argparse.ArgumentParser()
    a.add_argument("--redis", help="implicit Redis-ul echipei (comun.REDIS)")
    a.add_argument("--hz", type=float, default=10, help="cat de des publica pe field")
    a.add_argument("--fara", nargs="*", default=["fals"], help="feed-uri ignorate (cineva le publica deja field)")
    a.add_argument("--prag-rho", type=float, default=d.rho)
    a.add_argument("--prag-p", type=float, default=d.p, help="pragul critic e dublul lui")
    a = a.parse_args()
    praguri = Praguri(rho=a.prag_rho, p=a.prag_p, p_mare=2 * a.prag_p)

    motoare, publicat = {}, {}
    print("Motor pornit, astept points si flow. Ctrl+C opreste.", flush=True)
    while True:
        try:
            r = conectare(a.redis)
            print("conectat la Redis", flush=True)
            ruleaza(r, a.hz, praguri, motoare, publicat, a.fara)
        except (redis.RedisError, OSError) as e:
            print(f"Redis: {e}. Reincerc in 2 s.", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
