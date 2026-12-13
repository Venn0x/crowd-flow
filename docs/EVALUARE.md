# Evaluare (Sebi)

Generat de `python evaluare.py` pe 2026-12-13T03:34, commit `707ff36`. Alertele brute sunt în `docs/evaluare_alerte.jsonl`. Toate cifrele se refac rulând din nou scriptul.

## Avansul alertei pe simulare

| Alertă | Prima dată (s din scenariu), median și interval | Înainte de secunda 40 | Seed-uri cu alerta |
|---|---|---|---|
| densitate, info | 20,2 (20,1–20,7) | 19,8 s | 10 din 10 |
| presiune, info | 25,1 (25,1–25,1) | 14,9 s | 1 din 10 |
| presiune, atentie | 25,8 (25,3–26,4) | 14,2 s | 10 din 10 |
| presiune, critic | 28,1 (27,5–28,6) | 11,9 s | 10 din 10 |

Sursa: `generator.py` fără `--de-la` (seed-urile 7, 11, 23, 1, 2, 3, 4, 5, 6, 8), prin `motor.Motor`, commit `707ff36`. Momentul critic e secunda 40, când se termină strângerea: e ales de noi, nu e un accident simulat. Pe slide: „în simulare, alerta critică vine cu ~N s înainte ca mulțimea să ajungă la strângerea maximă”.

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

## Conflict vs moshpit (Anne)

De completat cu rezultatele Annei (la 04:00), cu sursa lor.
