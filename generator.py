"""Multime sintetica in fata unei scene (y = 0). Publica pe "points" si "flow".

Un ciclu: 40 s se densifica, 45 s ramane densa si oscileaza, 15 s se raspandeste, apoi reia.
Oscilatia nu e pornita de un cronometru: amplitudinea fiecarui om creste cand
densitatea din jurul lui trece de 4 oameni/m2.

  python generator.py                 # ciclul intreg
  python generator.py --de-la 30      # sare peste inceput, pentru demo
"""
import argparse
import time

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from comun import CELULA, conectare, densitate, text

LATIME, ADANCIME = 50.0, 27.0                     # m, zona simulata
FORMA = (int(ADANCIME / CELULA), int(LATIME / CELULA))
T_URCARE, T_DENS, T_COBORARE = 40.0, 45.0, 15.0   # s
RHO_CRITIC = 4.0                                  # oameni/m2

# Unde scurte (amplitudine m, perioada s, lungime de unda m, directie rad): dau varianta vitezei.
UNDE = [(0.045, 3.1, 3.6, 0.4), (0.040, 2.6, 2.9, 2.1), (0.035, 3.9, 4.3, 4.0)]
# Balansul lent al intregii multimi (~18 s, Gu et al. 2025). E coerent, deci aproape nu da presiune.
LENT_A, LENT_T = 0.25, 18.0


def treapta(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class Multime:
    def __init__(self, seed=7, rho_start=2.6, rho_varf=6.5, raza=24.0, miez=10.5):
        self.rng = np.random.default_rng(seed)
        self.centru = np.array([LATIME / 2, 0.3])
        # pozitii rare: retea hexagonala cu abateri, intr-un semicerc in fata scenei
        d = np.sqrt(2 / (np.sqrt(3) * rho_start))
        h = d * np.sqrt(3) / 2
        p = np.array([((i + 0.5 * (j % 2)) * d, j * h)
                      for j in range(int(raza / h) + 1)
                      for i in range(-int(raza / d) - 1, int(raza / d) + 2)])
        p = p[np.hypot(*p.T) < raza] + 0.0
        p += self.rng.normal(0, 0.12 * d, p.shape)
        p[:, 1] = np.abs(p[:, 1])
        r0 = np.hypot(*p.T)
        # pozitii dense: fiecare om se apropie de scena pana unde incap toti cei din fata lui
        # (conservarea numarului de oameni), dupa profilul rho(r): varf in centru, rar la margine
        r = np.linspace(0, raza, 2000)
        rho = rho_start * 0.6 + (rho_varf - rho_start * 0.6) * np.exp(-(r / miez) ** 4)
        n_cumulat = np.cumsum(np.pi * r * rho) * (r[1] - r[0])
        r1 = np.interp(rho_start * np.pi * r0**2 / 2, n_cumulat, r)
        self.rar, self.dens = p, p * (r1 / np.maximum(r0, 1e-9))[:, None]
        self.poarta = np.zeros(len(p))      # 0 = nu oscileaza, 1 = amplitudine maxima
        self.leganat = np.zeros_like(p)     # miscarea proprie a fiecarui om
        self.v_leganat = np.zeros_like(p)
        self.anterior = None
        # capetele urmarite, pentru trasee: 20 de oameni raspanditi prin partea care devine densa
        alesi = np.flatnonzero(np.hypot(*self.dens.T) < miez * 1.2)
        self.urmariti = alesi[np.linspace(0, len(alesi) - 1, 20).astype(int)]

    def pas(self, t, dt):
        """Pozitiile la momentul t din scenariu si vitezele (deplasare / dt)."""
        f = t % (T_URCARE + T_DENS + T_COBORARE)
        s = treapta(f / T_URCARE) if f < T_URCARE + T_DENS else \
            1 - treapta((f - T_URCARE - T_DENS) / T_COBORARE)
        baza = self.centru + self.rar + s * (self.dens - self.rar)

        rho = map_coordinates(densitate(baza, FORMA), (baza[:, ::-1] / CELULA - 0.5).T,
                              order=1, mode="nearest")
        tinta = treapta((rho - RHO_CRITIC) / 1.5)
        self.poarta += (tinta - self.poarta) * min(1, dt / 2.0)

        u = np.zeros_like(baza)
        for a, T, lam, dir_ in UNDE:
            faza = 2 * np.pi * (t / T - (baza @ [np.cos(dir_), np.sin(dir_)]) / lam)
            u += a * np.stack([np.cos(faza), np.sin(faza)], 1)
        faza = 2 * np.pi * t / LENT_T
        u += LENT_A * np.array([np.cos(faza), np.sin(faza)])

        self.v_leganat += -self.v_leganat * dt / 1.0 \
            + 0.04 * np.sqrt(2 * dt) * self.rng.normal(size=baza.shape)
        self.leganat += (self.v_leganat - self.leganat / 3.0) * dt

        p = baza + self.poarta[:, None] * u + self.leganat
        v = np.zeros_like(p) if self.anterior is None else (p - self.anterior) / dt
        self.anterior = p
        return p, v


def flux_pe_grid(p, v, forma=FORMA):
    """Viteza medie pe celula, ca la fluxul optic. Golurile dintre oameni iau media vecinilor. forma = (randuri y, coloane x)"""
    ny, nx = forma
    zona = ((0, ny * CELULA), (0, nx * CELULA))
    suma = lambda w: np.histogram2d(p[:, 1], p[:, 0], bins=(ny, nx), range=zona, weights=w)[0]
    n = suma(None)
    gn = gaussian_filter(n, 1.0, mode="constant")
    out = []
    for k in (0, 1):
        sv = suma(v[:, k])
        vecini = np.divide(gaussian_filter(sv, 1.0, mode="constant"), gn,
                           out=np.zeros(forma), where=gn > 1e-3)
        out.append(np.where(n > 0, sv / np.maximum(n, 1), vecini))
    return out


def mesaje(m, t_scenariu, dt, t, feed, zgomot):
    p, v = m.pas(t_scenariu, dt)
    vx, vy = flux_pe_grid(p, v)
    vazut = p + m.rng.normal(0, zgomot, p.shape)     # eroarea de detectie a capetelor
    return ({"feed": feed, "t": t, "points": vazut.round(3).tolist(),
             "tracks": [{"id": int(i), "x": round(float(p[i, 0]), 3), "y": round(float(p[i, 1]), 3)}
                        for i in m.urmariti]},
            {"feed": feed, "t": t, "celula": CELULA,
             "vx": vx.round(3).tolist(), "vy": vy.round(3).tolist()})


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--redis", help="implicit Redis-ul echipei (comun.REDIS)")
    a.add_argument("--feed", default="sim")
    a.add_argument("--hz", type=float, default=10)
    a.add_argument("--de-la", type=float, default=0, help="secunda din scenariu de la care incepe")
    a.add_argument("--zgomot", type=float, default=0.03, help="m, eroarea punctelor publicate")
    a = a.parse_args()

    r, m, dt = conectare(a.redis), Multime(), 1 / a.hz
    # incalzire: 5 s nepublicate, ca --de-la sa nu porneasca cu o saritura
    for i in range(int(5 * a.hz), 0, -1):
        m.pas(max(0, a.de_la - i * dt), dt)
    print(f"{len(m.rar)} oameni, {a.hz:g} Hz, feed '{a.feed}'. Ctrl+C opreste.")
    start, i = time.time(), 0
    while True:
        pts, flux = mesaje(m, a.de_la + i * dt, dt, round(start + i * dt, 3), a.feed, a.zgomot)
        p = r.pipeline(transaction=False)
        p.publish("flow", text(flux))
        p.publish("points", text(pts))
        p.execute()
        if i % int(5 * a.hz) == 0:
            rho = densitate(pts["points"], FORMA).max()
            print(f"scenariu {a.de_la + i * dt:5.0f} s   densitate maxima {rho:.1f}/m2   "
                  f"oscileaza {np.mean(m.poarta > 0.5):.0%} din oameni", flush=True)
        i += 1
        time.sleep(max(0, start + i * dt - time.time()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
