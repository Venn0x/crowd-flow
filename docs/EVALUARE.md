# Evaluare (Sebi)

Generat de `python evaluare.py` pe 2026-12-13T04:05, commit `fe3d4d8`. Alertele brute sunt în `docs/evaluare_alerte.jsonl`. Toate cifrele se refac rulând din nou scriptul.

## Avansul alertei pe simulare

| Alertă | Prima dată (s din scenariu), median și interval | Înainte de secunda 40 | Seed-uri cu alerta |
|---|---|---|---|
| densitate, info | 20,2 (20,1–20,7) | 19,8 s | 10 din 10 |
| presiune, info | 25,1 (25,1–25,1) | 14,9 s | 1 din 10 |
| presiune, atentie | 25,8 (25,3–26,4) | 14,2 s | 10 din 10 |
| presiune, critic | 28,1 (27,5–28,6) | 11,9 s | 10 din 10 |

Sursa: `generator.py` fără `--de-la` (seed-urile 7, 11, 23, 1, 2, 3, 4, 5, 6, 8), prin `motor.Motor`, commit `fe3d4d8`. Momentul critic e secunda 40, când se termină strângerea: e ales de noi, nu e un accident simulat. Pe slide: „în simulare, alerta critică vine cu ~N s înainte ca mulțimea să ajungă la strângerea maximă”.

## Alarme false pe filmări fără incident

| Set | Filmare | Durată | ρ max | Episoade info | Episoade atenție | Episoade critic | Alarme false |
|---|---|---|---|---|---|---|---|
| HT21 | HT21-02_stabilizat | 40 s | 1,70/m² | 0 | 0 | 0 | 0 |
| HT21 | HT21-03 | 40 s | 1,77/m² | 0 | 0 | 0 | 0 |
| HT21 | HT21-13_stabilizat | 40 s | 1,12/m² | 0 | 0 | 0 | 0 |
| HT21 | HT21-15_stabilizat | 34 s | 0,97/m² | 0 | 0 | 0 | 0 |
| Lyon | TopView_1A | 211 s | 3,42/m² | 0 | 2 | 0 | 2 |
| Lyon | TopView_1B | 160 s | 3,09/m² | 0 | 1 | 0 | 1 |
| Lyon | TopView_1C | 204 s | 2,26/m² | 0 | 0 | 0 | 0 |
| Lyon | TopView_2A | 161 s | 3,68/m² | 0 | 6 | 0 | 6 |
| Lyon | TopView_2B | 136 s | 4,50/m² | 0 | 5 | 0 | 5 |
| Lyon | TopView_2C | 182 s | 2,98/m² | 0 | 1 | 0 | 1 |
| Lyon | TopView_2D | 161 s | 2,07/m² | 0 | 0 | 0 | 0 |
| Lyon | TopView_2E | 73 s | 2,47/m² | 0 | 0 | 0 | 0 |
| Lyon | TopView_2F | 80 s | 1,95/m² | 0 | 0 | 0 | 0 |
| Lyon | LargeView_zoom_A | 74 s | 3,71/m² | 0 | 1 | 0 | 1 |
| Lyon | LargeView_zoom_O | 120 s | 3,47/m² | 0 | 3 | 0 | 3 |

**Pe scurt, pe toate filmările reale (HT21 + Lyon):**

| Ce | Timp filmat | Episoade | Pe oră (interval 95%) |
|---|---|---|---|
| Alerte critice | 28,6 min | 0 | 0,0 (0,0–7,7) |
| Alerte de presiune sau densitate, atenție sau critic | 28,6 min | 0 | 0,0 (0,0–7,7) |
| Semnul timpuriu „valuri”, filmări dense (ρ max ≥ 3/m²) | 14,3 min | 18 | 75,3 (44,6–119,0) |
| Semnul timpuriu „valuri”, filmări rare (ρ max < 3/m²) | 14,2 min | 1 | 4,2 (0,1–23,5) |

| Grup | Timp filmat | Alarme false | Pe oră (interval 95%) | Din ce | Alerte info pe oră |
|---|---|---|---|---|---|
| HT21 | 2,6 min | 0 | 0,0 (0,0–86,2) | - | 0,0 |
| Lyon, densitate mare | 14,3 min | 18 | 75,3 (44,6–119,0) | 18 × valuri atentie | 0,0 |
| Lyon, densitate mică (ρ max < 3/m²) | 11,7 min | 1 | 5,1 (0,1–28,7) | 1 × valuri atentie | 0,0 |

Sursa: HT21 = clipurile din `clipuri/` cu detecțiile salvate din `detectii/` (detectorul Annei) și calibrarea din `calib_clipuri.json`, prin același drum ca `probe.py --din-fisier`. Lyon = Dufour et al., Scientific Data (2025), DOI 10.1038/s41597-025-04732-3, Zenodo 10.5281/zenodo.13830435, redat ca în `lyon.py`. Alarmă falsă = episod „atentie” sau „critic” pe o filmare fără incident; „info” e numărat separat. Intervalul e Poisson exact: cu puține minute filmate e larg, deci pe slide spunem și câte minute am verificat.

## Conflict vs moshpit (detectorul Annei)

| Varianta | Bătăi reale prinse (SCFD test) | Precizie (SCFD test) | Alarme false pe minut: moshpit și concert | Alarme false pe minut: mulțimi dense care merg (HT21) |
|---|---|---|---|---|
| doar postură | 48/75 (64%) | 71% | 9,0 (5,1–14,5), 16 în 1,8 min | 1,4 (0,5–3,1), 6 în 4,3 min |
| postură + context | 44/75 (59%) | 69% | 1,7 (0,3–4,9), 3 în 1,8 min | 0,5 (0,1–1,7), 2 în 4,3 min |
| postură + context, prudent | 22/75 (29%) | 71% | 1,7 (0,3–4,9), 3 în 1,8 min | 0,0 (0,0–0,9), 0 în 4,3 min |
| din mișcarea mulțimii (`conflicts.py`) | – (are nevoie de ~10 s după eveniment) | – | 0,6 (0,0–3,1), 1 în 1,8 min | 0,0 (0,0–0,9), 0 în 4,3 min |

**Pe slide (postură + context):** 44 din 75 bătăi reale prinse (59%), precizie 69%. 1,7 alarme false pe minut pe moshpit și concert, față de 9,0 doar cu postura. 0,5 pe minut pe mulțimi dense care merg.

Sursa: `docs/REZULTATE_CONFLICT.json` și `.md`, copiate de Mihai, neschimbate, din repo-ul Annei (`annelisemp15/hackstage-anne`, commit 300c389, `eval/`). Ratele pe minut și intervalele de 95% (Poisson exact) sunt refăcute aici din numărul de alarme și minute. Clipurile: SCFD = Surveillance Camera Fight Dataset (Aktı et al., 2019, clipuri de 2 s, licență MIT), cu pragurile alese pe jumătatea de acord și tabelul pe jumătatea de test (75 de bătăi + 75 normale). Moshpit-urile sunt de pe Pexels (lista Madei). HT21 = CroHD (Sundararaman et al., CVPR 2021). Un clip SCFD „prins” are cel puțin o alarmă. Precizia depinde de cât de des apar bătăile; la un festival ele sunt rare, deci cifra care contează acolo e alarmele false pe minut.

**De scris cinstit pe slide:**

1. Cifrele sunt pentru detectorul Annei (`tools/agresiv.py` și `conflicts.py` din repo-ul ei). Pătratele roșii din demo vin din `agresiv.py` de aici, care are alte praguri și **nu a fost evaluat**. Nu le punem una lângă alta ca și cum ar fi același detector.
2. Pe moshpit cifra e puțin optimistă: pragul de mișcare colectivă (6%) a fost ales privind două dintre clipuri (moshpit_06 și moshpit_08). Iar cu doar 1,8 minute de moshpit, intervalul de încredere e larg.
