# Unde e lag-ul

Măsurat pe PC-ul lui Mihai (RTX 5070), 13 decembrie, ora 02:45–03:00, pagina 1920×1080 în Chrome fără fereastră, câte 15 s pe filmare. În același timp rulau încă două instanțe ale aplicației, deci cifrele live sunt mai proaste decât pe un PC liber.

„Rămâne în urmă” = cât se adună între ceasul filmării și ceasul real în cele 15 s (mediana / p95), nu latența absolută.

| Filmare | Mod | Cadre/s trimise | Rămâne în urmă | Video | JSON | Decodare JPEG | JS pe cadru | Afișare |
|---|---|---|---|---|---|---|---|---|
| Shibuya, ora de vârf | live, înainte | 16,6 din 25 | 2,5 s / 4,7 s | 4,6 MB/s | 0,8 MB/s | 22 ms | 7 ms | 56 fps |
| Shibuya, ora de vârf | live, după reparație | 19,9 din 25 | 1,3 s / 3,0 s | 5,7 MB/s | 1,0 MB/s | 20 ms | 7 ms | 55 fps |
| Shibuya, ora de vârf | `--din-fisier` | **25 din 25** | **32 / 57 ms** | 7,2 MB/s | 1,2 MB/s | 19 ms | 8 ms | 55 fps |
| Piață, noaptea | `--din-fisier` | 25 din 25 | 18 / 38 ms | 5,3 MB/s | 0,65 MB/s | 14 ms | 6 ms | 55 fps |
| Simulare | oricare | 20 din 20 | 72 / 164 ms | 2,7 MB/s | 2,0 MB/s | 35 ms | **18 ms** | **35 fps** |
| Concert | `--din-fisier` | 12 din 30 | 4,3 s / 8,2 s | 2,6 MB/s | 0,8 MB/s | 16 ms | 3 ms | 55 fps |

## Ce înseamnă

1. **Pe filmările de sus, lag-ul e în backend, nu în browser.** Un cadru cu detecție durează ~74 ms, unul fără ~12 ms. Media trece de cele 40 ms disponibile la 25 fps.
2. **Reparat:** `asyncio.sleep(0.001)` din `probe.py` dura ~7,5 ms pe Windows, la fiecare cadru.
3. **Pentru demo:** `python probe.py --din-fisier`. Pagina scrie „detecții calculate dinainte”.
4. **Rămas, simularea:** pagina desenează doar la ~35 fps; JS-ul ia 18 ms pe cadru, iar JSON-ul e cel mai mare (2 MB/s).
5. **Rămas, concertul:** 12 cadre/s chiar și fără detecție live. Cauza nu e măsurată; suspect e fluxul optic din `FluxMobil`.

`?masoara` nu e în repo la ora asta, deci cifrele vin dintr-un script separat, nu din el.
