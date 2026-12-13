# Raportul `?masoara` de pe PC-ul lui Mihai

RTX 5070, branch-ul `rares` la commitul a3e87b6, 13 decembrie, ~03:10. Chrome fără fereastră, 1920×1080, 22 s pe filmare, statistici pe ultimele 10 s. Mai rulau două instanțe ale aplicației. Valorile sunt p50 / p95, în ms. Datele brute: `masoara_pc_mihai_fisier.json` și `masoara_pc_mihai_live.json`.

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
