# Raportul `?masoara` de pe PC-ul lui Mihai

RTX 5070, branch-ul `rares` la commitul a3e87b6, 13 decembrie, ~03:10. Chrome fără fereastră, 1920×1080, 22 s pe filmare, statistici pe ultimele 10 s. Mai rulau două instanțe ale aplicației. Valorile sunt p50 / p95, în ms. Datele brute din JSON sunt de la runda a doua.

## `--din-fisier`

| Filmare | Primite/s | Desenate/s | Fps pagină | JS pe cadru | Video MB/s | Detecție + viteze | JPEG | Decodare | Total fără avans |
|---|---|---|---|---|---|---|---|---|---|
| Piata noaptea | 25.0 | 24.3 | 56 | 5 / 10 | 2.6 | 5 / 9 | 5 / 11 | 6 / 12 | 50 / 65 |
| Shibuya trecerea mare | 25.0 | 24.3 | 56 | 8 / 13 | 4.0 | 6 / 9 | 6 / 12 | 7 / 12 | 53 / 70 |
| Shibuya ora de varf | 25.0 | 23.1 | 56 | 8 / 12 | 3.6 | 10 / 16 | 6 / 11 | 7 / 15 | 56 / 75 |
| Strada cu terase | 25.0 | 24.5 | 56 | 6 / 12 | 2.7 | 5 / 9 | 4 / 9 | 5 / 9 | 47 / 62 |
| Simulare | 16.0 | 15.6 | 53 | 20 / 31 | 1.7 | – / – | 2 / 4 | 7 / 17 | 86 / 121 |
| Concert | 13.1 | 9.8 | 56 | 3 / 7 | 1.3 | 118 / 138 | 5 / 10 | 8 / 15 | 165 / 198 |

## Detecție live pe GPU

| Filmare | Primite/s | Desenate/s | Fps pagină | JS pe cadru | Video MB/s | Detecție + viteze | JPEG | Decodare | Total fără avans |
|---|---|---|---|---|---|---|---|---|---|
| Piata noaptea | 21.0 | 18.8 | 56 | 5 / 9 | 2.2 | 41 / 125 | 10 / 16 | 7 / 10 | 79 / 163 |
| Shibuya trecerea mare | 20.0 | 18.5 | 56 | 7 / 11 | 3.1 | 52 / 115 | 10 / 16 | 8 / 14 | 86 / 163 |
| Shibuya ora de varf | 17.3 | 15.7 | 56 | 7 / 11 | 2.5 | 68 / 129 | 11 / 19 | 8 / 14 | 97 / 190 |
| Strada cu terase | 22.2 | 18.5 | 56 | 6 / 9 | 2.4 | 50 / 121 | 7 / 11 | 6 / 11 | 85 / 165 |
| Simulare | 16.1 | 16.0 | 56 | 19 / 32 | 1.7 | – / – | 2 / 4 | 8 / 16 | 95 / 130 |
| Concert | 8.6 | 7.7 | 56 | 3 / 6 | 0.9 | 171 / 290 | 11 / 18 | 7 / 11 | 205 / 308 |

## Ce a rămas

- **Concertul:** Farneback-ul din `FluxMobil` durează ~100 ms la 960×540 (tot `FluxMobil`: 112 ms, scheletele din fișier: sub 1 ms). La 480×270 durează ~24 ms. Reducerea trebuie verificată vizual; n-am schimbat nimic în cod.
- **Simularea:** pagina a urcat la 53–56 fps, dar serverul trimite doar ~16 cadre/s din 20. În pagină, „perle + valuri” ia 11 ms din cele 20.

# A doua rundă: commitul 9e31fac

Aceleași condiții, 13 decembrie, ~03:35.

## `--din-fisier`

| Filmare | Primite/s | Desenate/s | Fps pagină | JS pe cadru | Detecție + viteze | Total fără avans |
|---|---|---|---|---|---|---|
| Piata noaptea | 24.8 | 24.0 | 56 | 4 / 7 | 4 / 8 | 51 / 67 |
| Shibuya trecerea mare | 25.0 | 23.8 | 56 | 5 / 10 | 6 / 10 | 53 / 74 |
| Shibuya ora de varf | 24.9 | 23.8 | 56 | 6 / 9 | 10 / 15 | 55 / 76 |
| Strada cu terase | 25.0 | 24.5 | 56 | 4 / 8 | 5 / 8 | 47 / 63 |
| Simulare | 15.6 | 15.4 | 56 | 8 / 13 | – / – | 68 / 104 |
| Concert | 30.0 | 27.5 | 56 | 4 / 10 | 2 / 5 | 52 / 73 |

## Detecție live pe GPU

| Filmare | Primite/s | Desenate/s | Fps pagină | JS pe cadru | Detecție + viteze | Total fără avans |
|---|---|---|---|---|---|---|
| Piata noaptea | 20.5 | 18.7 | 56 | 4 / 8 | 52 / 140 | 85 / 179 |
| Shibuya trecerea mare | 20.9 | 18.6 | 56 | 5 / 10 | 45 / 122 | 83 / 177 |
| Shibuya ora de varf | 18.5 | 17.7 | 56 | 5 / 9 | 56 / 149 | 86 / 197 |
| Strada cu terase | 22.4 | 18.9 | 56 | 4 / 8 | 49 / 125 | 83 / 168 |
| Simulare | 14.9 | 14.7 | 56 | 8 / 14 | – / – | 68 / 102 |
| Concert | 18.2 | 16.8 | 56 | 3 / 11 | 57 / 151 | 89 / 203 |

- **Concertul e rezolvat:** 13 → 30 cadre/s din 30 cu `--din-fisier`.
- **Simularea, în pagină:** JS-ul a scăzut de la 20 la 8 ms pe cadru, 56 fps.
- **Simularea, pe server, e la fel:** ~15 cadre/s din 20. Rulat singur, fără server și pagină, un pas durează 26–33 ms din cele 50 disponibile (imaginea: 21 ms), deci calculul încape. În timpul măsurătorii PC-ul avea procesorul încărcat la ~74% și încă două instanțe ale aplicației pornite. De remăsurat pe PC liber înainte de altă optimizare.
- Testele motorului trec pe branch. `rares` și `sebi/lyon` se unesc fiecare cu `main` fără conflicte.
