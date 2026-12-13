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

Cifrele de mai sus vin dintr-un script separat. `?masoara` (mai jos) e pe branch-ul `rares`.

## `?masoara`: fiecare etapă, în pagină

Deschide pagina cu `?masoara`, de exemplu <http://localhost:8768/clip?masoara>. În colțul din dreapta jos apare un panou cu fiecare etapă (p50, p95, max în ms, pe ultimele 10 s). Tasta **M** ascunde panoul. **Copiază raportul** pune tot raportul ca JSON în clipboard. **Descarcă CSV** salvează fiecare cadru, etapă cu etapă. Din consolă: `masuratori.raport()`.

Fără `?masoara` nu apare panoul, iar mesajele pleacă fără momente.

Serverul notează momentul fiecărei etape (`server3d.moment()`, ceas cu rezoluție de microsecunde; `time.time()` pe Windows sare din 15,6 în 15,6 ms). La clienții care măsoară, momentele pleacă odată cu mesajul: la mesajele binare în antet, la cele text în câmpul `"m"`. Ceasul serverului se aliniază cu al paginii prin ping-uri o dată pe secundă. Contează ping-ul cu drumul cel mai scurt, ca la NTP, deci merge și când pagina rulează pe alt calculator.

| Etapă | De unde până unde |
|---|---|
| Citire cadru | `video.read()` |
| Detecție + viteze | capetele (GPU sau `detectii/`), `Urmaritor`, fluxul optic |
| Motor | densitate, presiune, alerte |
| Encodare JPEG | `S.jpeg()`: 1280 px lățime, calitate 80 |
| Fir → buclă | până când bucla asyncio preia rezultatul |
| Avans | cât stă imaginea pe loc după date (`AVANS`, intenționat) |
| Așteptare la server | cât stă mesajul în cutia clientului |
| Transport | rețeaua, până la firul separat al paginii (`web/legatura.js`) |
| Decodare | JPEG sau grile, în firul separat |
| Fir separat → pagină | până când firul principal primește rezultatul |
| Așteptare până la desenare / aplicare | până la următorul cadru desenat |
| Desenare, pe ecran | textura și render, apoi până la cadrul următor |

## Ce s-a schimbat pe branch-ul `rares` (punctul 2)

- **Doar ultimul mesaj.** Fiecare client are o cutie cu un loc pe canal (cadru, field, presiune, flow, points, suspecti). Ce n-a plecat încă e înlocuit, nu pus la coadă, deci o pagină care îngheață nu mai adună secunde de întârziere. Alertele, calibrarea și `reincarca` pleacă toate, în ordine.
- **Video mai mic.** JPEG la 1280 px lățime, calitate 80, adică ~100 kB pe cadru în loc de ~200 kB. Se schimbă cu `--latime-video`.
- **Câmpurile pleacă binar.** Densitate, presiune, risc și viteze, cuantizate (u16, i16, u8), de ~3,5 ori mai mici decât JSON-ul. Codarea se face în firul lui `probe`, nu în bucla asyncio.
- **Un fir separat în pagină** (`web/legatura.js`) ține WebSocket-ul și decodează JPEG-ul (unul odată, doar ultimul) și grilele. Firul principal doar desenează.
- **Desenarea e decuplată de sosire.** Mesajele așteaptă următorul cadru desenat; se aplică doar ultimele grile și ultima imagine.
- **Calitatea se adaptează.** Când un cadru durează peste ~24 ms din cauza plăcii video, scade o treaptă: întâi mai puține vârfuri în suprafața lichidului, apoi mai puțini pixeli. Când JS-ul e cel care nu ține pasul, nu scade. `?varfuri=50000&rezolutie=0.7` fixează calitatea.

### Laptopul lui Rareș, înainte și după (Intel UHD, 1920×1080 la 130%, `detectii/`)

Piață, noaptea:

| | Înainte | După |
|---|---|---|
| Total citire → ecran, p50 / p95 | 498 / 594 ms | 449 / 504 ms |
| Același total fără avans | 143 / 237 ms | 98 / 152 ms |
| Date: citire → aplicate în pagină, p50 | 35 ms (doar până la primire) | 24–60 ms (până la aplicare) |
| Transport, p95 | 88 ms (cu coada paginii) | 1,2 ms |
| Decodare JPEG | 20 ms pe firul principal | 8 ms în firul separat |
| Video | 197 kB/cadru, 5 MB/s | 98 kB/cadru, 2,5 MB/s |
| Cadre desenate din 25 | 9 | 15 (la rezoluție 45%) |
| JS pe cadru | 25 ms | 10 ms |
| Fir principal blocat | 315 ms/s | 0 |

Simularea: JS-ul ia 35 ms pe cadru (perle și valuri 17 ms, aplicarea grilelor și a punctelor 12 ms), deci pe laptop rămâne la 16 fps. Asta e punctul 4 al lui Mihai și urmează.

Concertul: pe server, etapa „detecție + viteze” ia 148 ms pe cadru chiar cu detecțiile din fișier, deci ~10 cadre/s. Confirmă bănuiala de la punctul 5: fluxul optic.
