"""Redare Lyon (Sebi): traiectorii reale de la Fête des Lumières 2022, trimise pe "flow" și
"points" ca și cum ar veni de la o cameră. Regulile sunt cele din docs/DATE_NOI.md.

Datele: Dufour et al., „Dense Crowd Dynamics and Pedestrian Trajectories: A Multiscale Field
Dataset from the Festival of Lights in Lyon”, Scientific Data (2025), DOI 10.1038/s41597-025-04732-3.
Fișierele: Zenodo 10.5281/zenodo.13830435, Data_Madras.zip (33,6 MB), licență CC BY 4.0.
Nu sunt în repo: descarci arhiva, o dezarhivezi și dai folderul Data_Madras la --date.

  python lyon.py --date ..\\lyon\\date\\Data_Madras                     LargeView_zoom_O, timp real, în buclă
  python lyon.py --date ... --secventa TopView_2B                      altă secvență
  python lyon.py --date ... --viteza 2                                 de 2 ori mai repede (motor.py --hz 20)
  python lyon.py --date ... --o-data                                   o singură trecere, pentru evaluare

Ce face:
  - aduce fiecare om pe un pas fix de 0,1 s (10 mesaje pe secundă de date), prin interpolare;
  - viteza = deplasarea pe 0,5 s (înapoi; la începutul unui traseu, înainte), ca zgomotul
    dintre cadre vecine să nu umfle varianța;
  - mută colțul setului în (0, 0) o singură dată și ia mărimea zonei din date;
  - t = secunda de la începutul secvenței (crescător; la reluarea buclei motorul o ia de la zero).
"""
import argparse
import time
from pathlib import Path

import numpy as np

from comun import CELULA, conectare, densitate, text
from generator import flux_pe_grid

PAS = 0.1          # s între două mesaje de date
DECALAJ = 5        # pași: viteza pe 5 × 0,1 = 0,5 s


def citeste(fisier: Path):
    """Coloanele din antet (ultimul rând cu #): id, frame, x/m, y/m, z/m, [id_global], t/s, x_RGF, y_RGF."""
    antet = [l for l in fisier.open(encoding="utf-8") if l.startswith("#")]
    col = {n: i for i, n in enumerate(antet[-1].lstrip("# ").split())}
    a = np.loadtxt(fisier, comments="#", ndmin=2)
    return a[:, col["id"]].astype(np.int64), a[:, col["t/s"]], a[:, col["x/m"]], a[:, col["y/m"]]


def pe_pas_fix(ids, t, x, y):
    """Matricile X, Y (pași × oameni), NaN unde omul nu e în cadru."""
    t0 = t.min()
    pasi = np.arange(0, t.max() - t0 + 1e-6, PAS)
    unici, inv = np.unique(ids, return_inverse=True)
    X = np.full((len(pasi), len(unici)), np.nan)
    Y = np.full_like(X, np.nan)
    ordine = np.lexsort((t, inv))
    inv, t, x, y = inv[ordine], t[ordine] - t0, x[ordine], y[ordine]
    margini = np.flatnonzero(np.diff(inv)) + 1
    for k, (a, b) in enumerate(zip(np.r_[0, margini], np.r_[margini, len(inv)])):
        tt = t[a:b]
        m = (pasi >= tt[0] - 1e-6) & (pasi <= tt[-1] + 1e-6)
        X[m, inv[a]] = np.interp(pasi[m], tt, x[a:b])
        Y[m, inv[a]] = np.interp(pasi[m], tt, y[a:b])
    return pasi, unici, X, Y


def viteze(X, Y):
    """Deplasarea pe 0,5 s: înapoi unde se poate, altfel înainte, altfel 0."""
    V = np.zeros(X.shape + (2,))
    for k, M in enumerate((X, Y)):
        inapoi = np.full_like(M, np.nan)
        inapoi[DECALAJ:] = (M[DECALAJ:] - M[:-DECALAJ]) / (DECALAJ * PAS)
        inainte = np.full_like(M, np.nan)
        inainte[:-DECALAJ] = (M[DECALAJ:] - M[:-DECALAJ]) / (DECALAJ * PAS)
        V[..., k] = np.where(np.isnan(inapoi), np.nan_to_num(inainte), inapoi)
    return V


def gaseste(date: Path, secventa: str) -> Path:
    gasite = list(date.rglob(f"{secventa}.txt"))
    if not gasite:
        disponibile = sorted(f.stem for f in date.rglob("*View*.txt"))
        raise SystemExit(f"Nu găsesc {secventa}.txt în {date}. Sunt: {', '.join(disponibile)}")
    return gasite[0]


def main():
    a = argparse.ArgumentParser(description="Traiectoriile Lyon pe Redis, ca de la o cameră")
    a.add_argument("--date", type=Path, default=Path("../lyon/date/Data_Madras"), help="folderul Data_Madras dezarhivat")
    a.add_argument("--secventa", default="LargeView_zoom_O", help="LargeView_zoom_O, LargeView_zoom_A, TopView_1A … TopView_2F")
    a.add_argument("--redis", help="implicit Redis-ul echipei (comun.REDIS)")
    a.add_argument("--feed", default="lyon")
    a.add_argument("--viteza", type=float, default=1.0, help="de câte ori mai repede; pornește motor.py cu --hz 10 × viteza")
    a.add_argument("--de-la", type=float, default=0.0, help="secunda din secvență de la care începe")
    a.add_argument("--o-data", action="store_true", help="o singură trecere, fără buclă")
    a.add_argument("--fara-trasee", action="store_true", help="nu trimite tracks (mesaje mai mici)")
    a = a.parse_args()

    f = gaseste(a.date, a.secventa)
    print(f"Citesc {f.name}…", flush=True)
    pasi, unici, X, Y = pe_pas_fix(*citeste(f))
    V = viteze(X, Y)
    colt = np.array([np.nanmin(X), np.nanmin(Y)])
    forma = tuple(int(np.ceil(m / CELULA)) for m in (np.array([np.nanmax(X), np.nanmax(Y)]) - colt)[::-1])
    simultan = (~np.isnan(X)).sum(1)
    print(f"{a.secventa}: {pasi[-1]:.0f} s, {len(unici)} oameni (maxim {simultan.max()} deodată), "
          f"zona {forma[1] * CELULA:.1f} × {forma[0] * CELULA:.1f} m, grid {forma[0]}×{forma[1]}", flush=True)

    r = conectare(a.redis)
    dt = PAS / a.viteza
    k0 = int(round(a.de_la / PAS))
    print(f"Trimit pe flow și points, feed '{a.feed}', {10 * a.viteza:g} mesaje/s"
          f"{'' if a.viteza == 1 else f' (motor.py --hz {10 * a.viteza:g})'}. Ctrl+C oprește.", flush=True)
    while True:
        start = time.time()
        for i, k in enumerate(range(k0, len(pasi))):
            m = ~np.isnan(X[k])
            p = np.stack([X[k, m], Y[k, m]], 1) - colt
            v = V[k, m]
            vx, vy = flux_pe_grid(p, v, forma)
            t = round(float(pasi[k]), 2)
            pts = {"feed": a.feed, "t": t, "points": p.round(3).tolist()}
            if not a.fara_trasee:
                pts["tracks"] = [{"id": int(j), "x": round(float(x), 3), "y": round(float(y), 3)}
                                 for j, (x, y) in zip(unici[m], p)]
            pipe = r.pipeline(transaction=False)
            pipe.publish("flow", text({"feed": a.feed, "t": t, "celula": CELULA,
                                       "vx": vx.round(3).tolist(), "vy": vy.round(3).tolist()}))
            pipe.publish("points", text(pts))
            pipe.execute()
            if k % 50 == 0:
                print(f"secunda {t:6.1f}   {m.sum():4d} oameni   densitate maximă {densitate(p, forma).max():.1f}/m²", flush=True)
            time.sleep(max(0, start + (i + 1) * dt - time.time()))
        if a.o_data:
            break
        k0 = 0
        print("Reiau de la început.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
