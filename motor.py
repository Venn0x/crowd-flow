"""Motorul fizic: citeste "points" si "flow", publica "field", "presiune" si "alerts".

  points    {feed, t, points: [[x, y], ...]}                     metri
  flow      {feed, t, celula: 0.5, vx: [[...]], vy: [[...]]}     m/s
  field     {feed, t, celula: 0.5, densitate: [[...]]}           oameni/m2
  presiune  {feed, t, celula: 0.5, presiune: [[...]], risc: [[0..3]]}   1/s2
  alerts    {t, feed, nivel: info|atentie|critic, tip: densitate|valuri|presiune, celula: [i, j], valoare, mesaj,
             zona, rho, J, Var, P, prag, trend, formula, sursa}          campurile noi: docs/ALERTE.md
            celula e locul cel mai grav: densitate[i][j], deci i = rand (y), j = coloana (x)

Formulele, pentru fiecare celula de 0,5 m:
  densitatea   rho = suma oamenilor din jur, ponderati gaussian, pe m2             [1/m2]
  varianta     Var = <|v|^2> - |<v>|^2, media <> pe vecini (~1 m) si pe ultimele 2 s [m2/s2]
  presiunea    P   = rho * Var   (Helbing, Johansson, Al-Abideen 2007)              [1/s2]
  debitul      J   = rho * |<v>|, aceeasi medie <>                                  [oameni/(m s)]
  valuri       rho creste in timp ce J scade si ajunge sub 0,8: primul semn, inainte de presiune (acelasi articol)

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
    j: float = 0.8           # oameni/(m s), Helbing 2007: sub atat au aparut valurile stop-and-go
    rho_valuri: float = 2.0  # alegerea noastra: sub 2/m2 un debit mic inseamna doar ca e loc


FEREASTRA = 2.0       # s, pentru varianta vitezei
CELULE_MIN = 4        # o zona de alerta are cel putin 1 m2
CONFIRMARE = 1.0      # s, cat trebuie sa tina pragul inainte de alerta
REPETARE = 5.0        # s, la cat se retrimite o alerta care continua
UITARE = 3.0          # s, dupa cat timp sub prag se inchide o alerta
TREND = 15.0          # s, fereastra pe care se masoara trendul lui rho, J si P
TREND_MIN = 8.0       # s, sub atat nu avem destul istoric
PANTA_RHO = 0.02      # oameni/m2 pe secunda, cat trebuie sa creasca ca sa nu fie zgomot
FORMA_IMPLICITA = (26, 48)
HELBING = "Helbing, Johansson, Al-Abideen, Phys. Rev. E 75, 046109 (2007)"
GU = "Gu et al., Nature 638 (2025)"
FRUIN = "Fruin (1993)"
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
        self.rhos, self.fluxuri, self.active, self.valuri = deque(), deque(), [], []
        self.istoric, self.J = deque(), np.zeros(self.forma)      # (t, rho, J, P) la 0,5 s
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
            self.istoric.clear()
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
        var, self.J = np.zeros(self.forma), np.zeros(self.forma)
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
            self.J = np.where(ok, rho * np.hypot(*(s1 / s0)), 0)
        p = rho * var
        if len(self.fluxuri) > 1 and (not self.istoric or self.t - self.istoric[-1][0] >= 0.5):
            self.istoric.append((self.t, rho, self.J, p))
            while self.istoric[0][0] < self.t - TREND:
                self.istoric.popleft()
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

    def pante(self):
        """Panta lui rho, J si P pe celula, pe secunda (regresie liniara pe TREND s), sau None daca istoricul e scurt."""
        if len(self.istoric) < 5 or self.istoric[-1][0] - self.istoric[0][0] < TREND_MIN:
            return None
        t = np.array([x[0] for x in self.istoric])
        t = t - t.mean()
        return [np.tensordot(t, np.stack([x[k] for x in self.istoric]), 1) / (t @ t) for k in (1, 2, 3)]

    def zone_valuri(self, rho, var, p, _):
        """Primul semn: vin tot mai multi (rho creste) si trec tot mai putini (J a scazut sub prag)."""
        pante = self.pante()
        if pante is None:
            return
        varf = np.max([x[2] for x in self.istoric], axis=0)
        m = ((rho >= self.pr.rho_valuri) & (self.J < self.pr.j) & (varf >= self.pr.j)
             & (pante[0] > PANTA_RHO) & (pante[1] < 0))
        pete, n = label(m, structure=np.ones((3, 3)))
        for k in range(1, n + 1):
            z = pete == k
            iy, ix = np.nonzero(z)
            if len(ix) < CELULE_MIN:
                continue
            vf = np.unravel_index(np.argmin(np.where(z, pante[1], np.inf)), z.shape)     # unde scade J cel mai repede
            arie = len(ix) * CELULA**2
            yield {"x": (ix.mean() + .5) * CELULA, "y": (iy.mean() + .5) * CELULA, "r": np.sqrt(arie / np.pi), "sev": 2,
                   "arie": arie, "tip": "valuri", "celula": [int(vf[0]), int(vf[1])], "rho": rho[vf], "var": var[vf], "p": p[vf]}

    def mesaj(self, z, sev):
        """Alerta asa cum pleaca pe "alerts": tot ce trebuie ca sa fie refacuta cu pixul, din numerele din ea."""
        pr, c = self.pr, tuple(z["celula"])
        rho, var, p, J = float(z["rho"]), float(z["var"]), float(z["p"]), float(self.J[c])
        viteza = J / rho if rho else 0.0
        if z["tip"] == "valuri":
            valoare, prag, sursa = round(J, 2), ("J", "<", pr.j, "oameni/(m·s)"), HELBING
            formula = f"J = ρ · |⟨v⟩| = {ro(rho, 2)} × {ro(viteza, 2)} = {ro(J, 2)} oameni/(m·s)"
        elif z["tip"] == "presiune":
            valoare, prag, sursa = round(p, 4), ("P", ">=", pr.p_mare if p >= pr.p_mare else pr.p, "1/s²"), HELBING
            formula = f"P = ρ · Var = {ro(rho, 2)} × {ro(var, 4)} = {ro(p, 3)} 1/s²"
        else:
            nivel = max(x for x in (pr.rho, pr.rho_mare, pr.rho_extrem) if x <= max(rho, pr.rho))
            valoare, prag, sursa = round(rho, 2), ("rho", ">=", nivel, "oameni/m²"), GU if nivel == pr.rho else FRUIN
            formula = f"ρ = {ro(rho, 2)} oameni/m², media pe ~1 m în jur"
        trend, pante = None, self.pante()
        if pante:
            trend = {"secunde": round(self.istoric[-1][0] - self.istoric[0][0], 1),
                     "rho_pe_s": round(float(pante[0][c]), 4), "J_pe_s": round(float(pante[1][c]), 4), "P_pe_s": round(float(pante[2][c]), 5)}
        # aceeasi celula, la fiecare 0,5 s din ultimele TREND s, ca graficul din pagina sa arate de unde vine panta
        puncte = [(x[0], x[1][c], x[2][c], x[3][c]) for x in self.istoric]
        if not puncte or puncte[-1][0] < self.t:
            puncte.append((self.t, rho, J, p))
        serie = {k: [round(float(x[i]), zec) for x in puncte]
                 for k, i, zec in (("t", 0, 2), ("rho", 1, 2), ("J", 2, 2), ("P", 3, 4))}
        text_ = self.motiv(z) if z["tip"] != "valuri" else (
            f"densitatea crește cu {ro(60 * trend['rho_pe_s'], 1)} oameni/m² pe minut, iar debitul a scăzut la "
            f"{ro(J, 2)} oameni/(m·s) (sub pragul {ro(pr.j, 1)}), pe {ro(z['arie'], 1)} m²")
        return {"t": self.t, "feed": self.feed, "nivel": NIVELURI[sev], "tip": z["tip"], "celula": z["celula"],
                "valoare": valoare, "mesaj": text_,
                "zona": {"x": round(float(z["x"]), 2), "y": round(float(z["y"]), 2), "raza": round(float(z["r"]), 2), "arie": round(float(z["arie"]), 2)},
                "rho": round(rho, 2), "J": round(J, 2), "Var": round(var, 4), "P": round(p, 4),
                "prag": dict(zip(("marime", "semn", "valoare", "unitate"), prag)), "trend": trend, "serie": serie, "formula": formula, "sursa": sursa}

    def alerte(self, *camp):
        """Toate alertele noi: densitatea si presiunea, apoi valurile."""
        out = self._alerte(list(self.zone(*camp)), "active")
        grave = [a for a in self.active if a["sev"] >= 2]       # unde e deja turbulenta, semnul timpuriu nu mai spune nimic
        noi = [z for z in self.zone_valuri(*camp) if all(np.hypot(a["x"] - z["x"], a["y"] - z["y"]) > a["r"] for a in grave)]
        return out + self._alerte(noi, "valuri")

    def _alerte(self, zone, lista):
        """Cand pragul tine CONFIRMARE s, cand severitatea creste, apoi la REPETARE s."""
        out, active = [], getattr(self, lista)
        for z in zone:
            a = next((a for a in active if np.hypot(a["x"] - z["x"], a["y"] - z["y"])
                      < max(a["r"], z["r"]) + 1), None)
            if a is None:
                a = {"din": {}, "trimis": -np.inf, "sev": 0}
                active.append(a)
            a.update(x=z["x"], y=z["y"], r=z["r"], vazut=self.t)
            a["din"] = {s: a["din"].get(s, self.t) for s in range(1, z["sev"] + 1)}
            sev = max((s for s, t0 in a["din"].items() if self.t - t0 >= CONFIRMARE), default=0)
            if sev and sev == z["sev"] and (sev > a["sev"] or self.t - a["trimis"] >= REPETARE):
                a.update(sev=sev, trimis=self.t)
                out.append(self.mesaj(z, sev))
        setattr(self, lista, [a for a in active if self.t - a["vazut"] < UITARE])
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
