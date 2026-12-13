"""Evaluarea (Sebi): alarme false pe oră pe filmări fără incident și avansul alertei pe simulare,
cu sursa fiecărei cifre. Scrie docs/EVALUARE.md și docs/evaluare_alerte.jsonl (toate alertele brute).

Rulează motor.Motor direct, pe timpul din date: la fiecare cadru, flux → puncte → camp → alerte, exact
ce face motor.py la fiecare mesaj pe "points" (și probe.py pe clipuri). Nu depinde de Redis, de rețea sau
de ceas, deci e reproductibil și merge mai repede decât timpul real. Pe simulare trebuie să iasă ce a măsurat
Mihai prin Redis (docs/DATE_NOI.md): critic la ~28 s, pe seed 7, 11, 23.

  python evaluare.py                         tot (≈ 5 minute)
  python evaluare.py --doar sim              doar simularea
  python evaluare.py --doar ht21 lyon        doar filmările
  python evaluare.py --seeds 7 11 23         alte seed-uri pentru simulare

Ce numim alarmă falsă: o alertă de nivel „atentie” sau „critic” pe o filmare în care nu s-a întâmplat nimic.
Nici HT21, nici Lyon 2022 nu au incidente raportate. Alertele „info” (densitate peste 4/m²) sunt numărate
separat: ele descriu densitatea, nu anunță un pericol. O alertă care continuă se retrimite la 5 s; aici
mesajele repetate pentru aceeași zonă se numără ca un singur episod.
"""
import argparse
import json
import subprocess
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.optimize import linear_sum_assignment
from scipy.stats import chi2

import detectii
from comun import CELULA, densitate
from generator import Multime, flux_pe_grid, mesaje
from lyon import citeste, gaseste, pe_pas_fix, viteze
from motor import REPETARE, Motor
from vizual import citeste_calib, proiecteaza

AICI = Path(__file__).parent
HT21 = ["HT21-02_stabilizat", "HT21-03", "HT21-13_stabilizat", "HT21-15_stabilizat"]   # „sus” din probe.py
LYON = ["TopView_1A", "TopView_1B", "TopView_1C", "TopView_2A", "TopView_2B", "TopView_2C", "TopView_2D",
        "TopView_2E", "TopView_2F", "LargeView_zoom_A", "LargeView_zoom_O"]
MOMENT_CRITIC = 40.0     # s din scenariu: se termină strângerea (ales de noi, docs/DATE_NOI.md)
EPISOD = 6.0             # s: mesajele aceleiași zone mai apropiate de atât sunt un singur episod (REPETARE 5 s + marjă)


class Urmaritor:
    """Copiat din probe.py (Urmaritor), ca să nu import probe.py, care cere ultralytics și torch.
    Vitezele din capetele urmărite: panta poziției pe ~0,8 s."""

    def __init__(self, H, forma):
        self.H, self.forma, self.urme = H, forma, []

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


def pas_motor(mot, t, vx, vy, pts, alerte, rho_max):
    """Un mesaj pe flow, apoi unul pe points, apoi câmpul și alertele, ca în motor.ruleaza."""
    mot.flux(t, vx, vy)
    mot.puncte(t, pts)
    camp = mot.camp()
    if camp is None:
        return rho_max
    alerte += mot.alerte(*camp)
    return max(rho_max, float(camp[0].max()))


def sim(seed, durata=60.0, hz=10.0, zgomot=0.03):
    """generator.py fără --de-la, ca în main(): 5 s de încălzire nepublicate, apoi t = secunda din scenariu."""
    m, dt = Multime(seed=seed), 1 / hz
    for i in range(int(5 * hz), 0, -1):
        m.pas(max(0, -i * dt), dt)
    mot, alerte, rho = Motor(feed="sim"), [], 0.0
    for i in range(int(durata * hz)):
        ts = round(i * dt, 3)
        pts, flux = mesaje(m, ts, dt, ts, "sim", zgomot)
        rho = pas_motor(mot, ts, flux["vx"], flux["vy"], pts["points"], alerte, rho)
    return alerte, durata, rho


def ht21(fisier):
    """Ca probe.py pe clipurile „sus”, cu detecțiile salvate: un cadru din sar, capete → metri → Urmaritor."""
    det = detectii.deschide(fisier)
    if det is None:
        raise SystemExit(f"lipsesc detectiile pentru {fisier}")
    video = cv2.VideoCapture(str(AICI / "clipuri" / f"{fisier}.mp4"))
    fps = video.get(cv2.CAP_PROP_FPS) or 25
    video.release()
    cadre = len(det.d["cap_u"]) - 1
    cb = json.loads((AICI / "calib_clipuri.json").read_text(encoding="utf-8"))[fisier]
    H, forma = citeste_calib(cb)
    mot, urm, alerte, rho = Motor(forma=forma, feed=fisier), Urmaritor(H, forma), [], 0.0
    sar = max(1, round(fps / 12.5))
    ny, nx = forma
    for k in range(0, cadre, sar):
        t = k / fps
        det.cadru = k
        px = np.asarray(det.detect(), float).reshape(-1, 2)
        v = urm(t, px)
        p = proiecteaza(H, px) if len(px) else px
        p = p[((p >= 0) & (p < [nx * CELULA, ny * CELULA])).all(1)] if len(p) else p
        rho = pas_motor(mot, t, v[..., 0], v[..., 1], p.tolist(), alerte, rho)
    return alerte, cadre / fps, rho


def lyon(secventa, date):
    """Ca lyon.py: pas fix de 0,1 s, viteza pe 0,5 s, colțul în (0, 0), zona din date."""
    pasi, unici, X, Y = pe_pas_fix(*citeste(gaseste(date, secventa)))
    V = viteze(X, Y)
    colt = np.array([np.nanmin(X), np.nanmin(Y)])
    forma = tuple(int(np.ceil(m / CELULA)) for m in (np.array([np.nanmax(X), np.nanmax(Y)]) - colt)[::-1])
    mot, alerte, rho = Motor(feed=secventa), [], 0.0
    for k in range(len(pasi)):
        m = ~np.isnan(X[k])
        p = np.stack([X[k, m], Y[k, m]], 1) - colt
        vx, vy = flux_pe_grid(p, V[k, m], forma)
        rho = pas_motor(mot, round(float(pasi[k]), 2), vx.round(3).tolist(), vy.round(3).tolist(),
                        p.round(3).tolist(), alerte, rho)
    return alerte, float(pasi[-1]), rho


def episoade(alerte):
    """Un episod = o alertă și retrimiterile ei. Motorul retrimite o alertă care continuă la REPETARE (5 s), iar
    zona ei se mută puțin între timp; deci un mesaj de același tip și nivel, venit la 5 s după altul și la
    câțiva metri de el, e o retrimitere. Altfel, același tip și nivel, centre apropiate, la sub EPISOD s."""
    ep = []

    def aceeasi(e, a, z):
        dt, d = a["t"] - e["ultim"], np.hypot(e["x"] - z["x"], e["y"] - z["y"])
        r = max(e["raza"], z["raza"])
        return e["tip"] == a["tip"] and e["nivel"] == a["nivel"] and (
            (REPETARE - 0.1 <= dt <= REPETARE + 0.6 and d < r + 2.5) or (0 <= dt <= EPISOD and d < r + 1))

    for a in alerte:
        z = a["zona"]
        e = next((e for e in ep if aceeasi(e, a, z)), None)
        if e is None:
            ep.append({"tip": a["tip"], "nivel": a["nivel"], "inceput": a["t"], "ultim": a["t"],
                       "x": z["x"], "y": z["y"], "raza": z["raza"], "mesaje": 1})
        else:
            e.update(ultim=a["t"], x=z["x"], y=z["y"], raza=z["raza"], mesaje=e["mesaje"] + 1)
    return ep


def pe_ora(n, secunde):
    """Rata pe oră și intervalul de încredere 95% (Poisson exact, Garwood)."""
    h = secunde / 3600
    jos = chi2.ppf(0.025, 2 * n) / 2 if n else 0.0
    sus = chi2.ppf(0.975, 2 * n + 2) / 2
    return n / h, jos / h, sus / h


def anne(rez):
    """Tabelul din docs/REZULTATE_CONFLICT.json (rezultatele Annei, copiate de Mihai din repo-ul ei).
    Ratele și intervalele sunt refăcute aici din numărul de alarme și minute."""
    cale = AICI / "docs" / "REZULTATE_CONFLICT.json"
    if not cale.exists():
        return ["Lipsește `docs/REZULTATE_CONFLICT.json`."], ""
    d = json.loads(cale.read_text(encoding="utf-8"))
    scfd, mosh, ht = ("Bătăi reale, camere de supraveghere (SCFD, test)", "Moshpit / concert, oameni care sar (Pexels)",
                      "Mulțimi dense care merg (HT21)")
    lung = d.get("conflicts_py", {})
    min_mosh = lung.get("moshpit", {}).get("min")        # aceleași 9 clipuri; minutele aici nu sunt rotunjite

    def pe_minut(n, minute):
        r, jos, sus = pe_ora(n, minute * 60)
        return f"{ro(r / 60)} ({ro(jos / 60)}–{ro(sus / 60)})"

    tab = ["| Varianta | Bătăi reale prinse (SCFD test) | Precizie (SCFD test) | Alarme false pe minut: moshpit și concert | "
           "Alarme false pe minut: mulțimi dense care merg (HT21) |", "|---|---|---|---|---|"]
    for v in ("doar postură", "postură + context", "postură + context, prudent"):
        x = d[v]
        s, m, h = x[scfd], x[mosh], x[ht]
        mm = min_mosh or m["minute"]
        tab.append(f"| {v} | {s['cu_alarma']}/{s['n']} ({s['cu_alarma'] / s['n']:.0%}) | {x['scfd_test']['prec']:.0%} | "
                   f"{pe_minut(m['alarme'], mm)}, {m['alarme']} în {ro(mm)} min | {pe_minut(h['alarme'], h['minute'])}, "
                   f"{h['alarme']} în {ro(h['minute'])} min |")
        rez[f"anne {v}"] = {"scfd_prinse": [s["cu_alarma"], s["n"]], "precizie": x["scfd_test"]["prec"],
                            "moshpit_pe_minut": m["alarme"] / mm, "ht21_pe_minut": h["alarme"] / h["minute"]}
    if lung:
        tab.append(f"| din mișcarea mulțimii (`conflicts.py`) | – (are nevoie de ~10 s după eveniment) | – | "
                   f"{pe_minut(lung['moshpit']['alarme'], lung['moshpit']['min'])}, {lung['moshpit']['alarme']} în "
                   f"{ro(lung['moshpit']['min'])} min | {pe_minut(lung['HT21']['alarme'], lung['HT21']['min'])}, "
                   f"{lung['HT21']['alarme']} în {ro(lung['HT21']['min'])} min |")
    p = d["postură + context"]
    tab += ["", f"**Pe slide (postură + context):** {p[scfd]['cu_alarma']} din {p[scfd]['n']} bătăi reale prinse "
            f"({p[scfd]['cu_alarma'] / p[scfd]['n']:.0%}), precizie {p['scfd_test']['prec']:.0%}. "
            f"{ro(p[mosh]['alarme'] / (min_mosh or p[mosh]['minute']))} alarme false pe minut pe moshpit și concert, "
            f"față de {ro(d['doar postură'][mosh]['alarme'] / (min_mosh or p[mosh]['minute']))} doar cu postura. "
            f"{ro(p[ht]['alarme'] / p[ht]['minute'])} pe minut pe mulțimi dense care merg."]
    nota = ("Sursa: `docs/REZULTATE_CONFLICT.json` și `.md`, copiate de Mihai, neschimbate, din repo-ul Annei "
            "(`annelisemp15/hackstage-anne`, commit 300c389, `eval/`). Ratele pe minut și intervalele de 95% (Poisson exact) "
            "sunt refăcute aici din numărul de alarme și minute. Clipurile: SCFD = Surveillance Camera Fight Dataset "
            "(Aktı et al., 2019, clipuri de 2 s, licență MIT), cu pragurile alese pe jumătatea de acord și tabelul pe jumătatea "
            "de test (75 de bătăi + 75 normale). Moshpit-urile sunt de pe Pexels (lista Madei). HT21 = CroHD (Sundararaman et al., "
            "CVPR 2021). Un clip SCFD „prins” are cel puțin o alarmă. Precizia depinde de cât de des apar bătăile; la un festival "
            "ele sunt rare, deci cifra care contează acolo e alarmele false pe minut.\n\n"
            "**De scris cinstit pe slide:**\n\n"
            "1. Cifrele sunt pentru detectorul Annei (`tools/agresiv.py` și `conflicts.py` din repo-ul ei). Pătratele roșii din demo "
            "vin din `agresiv.py` de aici, care are alte praguri și **nu a fost evaluat**. Nu le punem una lângă alta ca și cum "
            "ar fi același detector.\n"
            "2. Pe moshpit cifra e puțin optimistă: pragul de mișcare colectivă (6%) a fost ales privind două dintre clipuri "
            "(moshpit_06 și moshpit_08). Iar cu doar 1,8 minute de moshpit, intervalul de încredere e larg.")
    return tab, nota


def ro(x, z=1):
    return f"{x:.{z}f}".replace(".", ",")


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=AICI, capture_output=True, text=True).stdout.strip()
    except OSError:
        return "?"


def main():
    a = argparse.ArgumentParser(description="Alarme false pe oră și avansul alertei, cu sursa fiecărei cifre")
    a.add_argument("--doar", nargs="*", default=["sim", "ht21", "lyon"])
    a.add_argument("--seeds", nargs="*", type=int, default=[7, 11, 23, 1, 2, 3, 4, 5, 6, 8])
    a.add_argument("--date", type=Path, default=Path("../lyon/date/Data_Madras"), help="folderul Data_Madras")
    a.add_argument("--iesire", type=Path, default=AICI / "docs" / "EVALUARE.md")
    a = a.parse_args()

    brute, sectiuni, rez = [], [], {"commit": commit(), "data": datetime.now().isoformat(timespec="minutes")}

    def noteaza(sursa, alerte):
        brute.extend({**al, "filmare": sursa} for al in alerte)     # "sursa" din alertă e articolul; filmarea are câmpul ei

    if "sim" in a.doar:
        rand = []
        for s in a.seeds:
            al, _, rho = sim(s)
            noteaza(f"sim seed {s}", al)
            prima = {}
            for x in al:
                prima.setdefault((x["tip"], x["nivel"]), x["t"])
            rand.append((s, prima, rho))
            print(f"simulare seed {s}: " + ", ".join(f"{t} {n} la {v:.1f} s" for (t, n), v in sorted(prima.items(), key=lambda i: i[1])), flush=True)
        chei = sorted({k for _, p, _ in rand for k in p}, key=lambda k: np.median([p[k] for _, p, _ in rand if k in p]))
        tab = ["| Alertă | Prima dată (s din scenariu), median și interval | Înainte de secunda 40 | Seed-uri cu alerta |",
               "|---|---|---|---|"]
        for k in chei:
            v = np.array([p[k] for _, p, _ in rand if k in p])
            tab.append(f"| {k[0]}, {k[1]} | {ro(np.median(v))} ({ro(v.min())}–{ro(v.max())}) | "
                       f"{ro(MOMENT_CRITIC - np.median(v))} s | {len(v)} din {len(rand)} |")
            rez[f"sim {k[0]} {k[1]}"] = {"median_s": float(np.median(v)), "min_s": float(v.min()), "max_s": float(v.max()),
                                         "avans_median_s": float(MOMENT_CRITIC - np.median(v)), "seeds": len(v)}
        sectiuni.append(("Avansul alertei pe simulare", tab, (
            f"Sursa: `generator.py` fără `--de-la` (seed-urile {', '.join(map(str, a.seeds))}), prin `motor.Motor`, "
            f"commit `{rez['commit']}`. Momentul critic e secunda {MOMENT_CRITIC:.0f}, când se termină strângerea: "
            "e ales de noi, nu e un accident simulat. Pe slide: „în simulare, alerta critică vine cu ~N s înainte ca "
            "mulțimea să ajungă la strângerea maximă”.")))

    filmari = []
    if "ht21" in a.doar:
        filmari += [("HT21", f, lambda f=f: ht21(f)) for f in HT21]
    if "lyon" in a.doar:
        filmari += [("Lyon", s, lambda s=s: lyon(s, a.date)) for s in LYON]
    if filmari:
        tab = ["| Set | Filmare | Durată | ρ max | Episoade info | Episoade atenție | Episoade critic | Alarme false |",
               "|---|---|---|---|---|---|---|---|"]
        tot, toate = {}, {"secunde": 0.0, "critic": 0, "pd": 0, "valuri": 0, "valuri_dens": 0, "s_dens": 0.0}
        for set_, f, fn in filmari:
            al, durata, rho = fn()
            noteaza(f, al)
            ep = episoade(al)
            toate["secunde"] += durata
            toate["critic"] += sum(e["nivel"] == "critic" for e in ep)
            toate["pd"] += sum(e["nivel"] != "info" and e["tip"] in ("presiune", "densitate") for e in ep)
            nv = sum(e["tip"] == "valuri" for e in ep)
            toate["valuri"] += nv
            if rho >= 3:
                toate["valuri_dens"] += nv
                toate["s_dens"] += durata
            n = {niv: sum(e["nivel"] == niv for e in ep) for niv in ("info", "atentie", "critic")}
            false = n["atentie"] + n["critic"]
            grup = "Lyon, densitate mică (ρ max < 3/m²)" if set_ == "Lyon" and rho < 3 else \
                "Lyon, densitate mare" if set_ == "Lyon" else "HT21"
            g = tot.setdefault(grup, {"secunde": 0.0, "false": 0, "info": 0, "tipuri": {}})
            g["secunde"] += durata
            g["false"] += false
            g["info"] += n["info"]
            for e in ep:
                if e["nivel"] != "info":
                    g["tipuri"][f"{e['tip']} {e['nivel']}"] = g["tipuri"].get(f"{e['tip']} {e['nivel']}", 0) + 1
            tab.append(f"| {set_} | {f} | {ro(durata, 0)} s | {ro(rho, 2)}/m² | {n['info']} | {n['atentie']} | {n['critic']} | {false} |")
            print(f"{f}: {durata:.0f} s, ρ max {rho:.2f}, episoade {n}", flush=True)
        def rand_(ce, n, secunde):
            r, jos, sus = pe_ora(n, secunde)
            rez[f"total {ce}"] = {"minute": secunde / 60, "episoade": n, "pe_ora": r, "ic95": [jos, sus]}
            return f"| {ce} | {ro(secunde / 60)} min | {n} | {ro(r)} ({ro(jos)}–{ro(sus)}) |"
        s_mic = toate["secunde"] - toate["s_dens"]
        tab += ["", "**Pe scurt, pe toate filmările reale (HT21 + Lyon):**", "",
                "| Ce | Timp filmat | Episoade | Pe oră (interval 95%) |", "|---|---|---|---|",
                rand_("Alerte critice", toate["critic"], toate["secunde"]),
                rand_("Alerte de presiune sau densitate, atenție sau critic", toate["pd"], toate["secunde"]),
                rand_("Semnul timpuriu „valuri”, filmări dense (ρ max ≥ 3/m²)", toate["valuri_dens"], toate["s_dens"]),
                rand_("Semnul timpuriu „valuri”, filmări rare (ρ max < 3/m²)", toate["valuri"] - toate["valuri_dens"], s_mic)]
        tab += ["", "| Grup | Timp filmat | Alarme false | Pe oră (interval 95%) | Din ce | Alerte info pe oră |", "|---|---|---|---|---|---|"]
        for grup, g in tot.items():
            r, jos, sus = pe_ora(g["false"], g["secunde"])
            tipuri = ", ".join(f"{v} × {k}" for k, v in g["tipuri"].items()) or "-"
            tab.append(f"| {grup} | {ro(g['secunde'] / 60)} min | {g['false']} | {ro(r)} ({ro(jos)}–{ro(sus)}) | {tipuri} | "
                       f"{ro(pe_ora(g['info'], g['secunde'])[0])} |")
            rez[f"false {grup}"] = {"minute": g["secunde"] / 60, "alarme": g["false"], "pe_ora": r, "ic95": [jos, sus], "tipuri": g["tipuri"]}
        sectiuni.append(("Alarme false pe filmări fără incident", tab, (
            "Sursa: HT21 = clipurile din `clipuri/` cu detecțiile salvate din `detectii/` (detectorul Annei) și calibrarea din "
            "`calib_clipuri.json`, prin același drum ca `probe.py --din-fisier`. Lyon = Dufour et al., Scientific Data (2025), "
            "DOI 10.1038/s41597-025-04732-3, Zenodo 10.5281/zenodo.13830435, redat ca în `lyon.py`. "
            "Alarmă falsă = episod „atentie” sau „critic” pe o filmare fără incident; „info” e numărat separat. "
            "Intervalul e Poisson exact: cu puține minute filmate e larg, deci pe slide spunem și câte minute am verificat.")))

    sectiuni.append(("Conflict vs moshpit (detectorul Annei)", *anne(rez)))

    md = [f"# Evaluare (Sebi)", "",
          f"Generat de `python evaluare.py` pe {rez['data']}, commit `{rez['commit']}`. Alertele brute sunt în "
          "`docs/evaluare_alerte.jsonl`. Toate cifrele se refac rulând din nou scriptul.", ""]
    for titlu, tab, nota in sectiuni:
        md += [f"## {titlu}", "", *tab, ""] + ([nota, ""] if nota else [])
    a.iesire.write_text("\n".join(md), encoding="utf-8")
    with open(a.iesire.with_name("evaluare_alerte.jsonl"), "w", encoding="utf-8") as f:
        for x in brute:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    a.iesire.with_name("evaluare.json").write_text(json.dumps(rez, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Scris: {a.iesire}", flush=True)


if __name__ == "__main__":
    main()
