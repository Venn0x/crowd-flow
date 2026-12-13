# Unde se pierde timpul: măsurători

Deschide pagina cu `?masoara`: <http://localhost:8768/clip?masoara>. În colțul din dreapta jos apare un panou cu fiecare etapă (p50, p95, max în ms, pe ultimele 10 s). Tasta **M** ascunde panoul. **Copiază raportul** pune tot raportul ca JSON în clipboard. **Descarcă CSV** salvează fiecare cadru, etapă cu etapă. Din consolă: `masuratori.raport()`.

Fără `?masoara` nu se schimbă nimic: serverul trimite exact mesajele de dinainte.

## Cum se măsoară

Serverul notează momentul fiecărei etape (`server3d.moment()`, ceas cu rezoluție de microsecunde). La clienții care măsoară, momentele pleacă odată cu mesajul:

- **la cadre**: în antetul binar, după `t`, cu `CFM1`, `n`, apoi `n` valori float64;
- **la text**: în câmpul `"m"` al plicului.

Pagina adaugă momentele ei: primirea, decodarea, desenarea și afișarea. Ceasul serverului se aliniază cu al paginii prin ping-uri o dată pe secundă. Contează ping-ul cu drumul cel mai scurt, ca la NTP, deci merge și când pagina rulează pe alt calculator.

| Etapă | De unde până unde |
|---|---|
| Citire cadru | `video.read()` |
| Detecție + viteze | capetele (GPU sau `detectii/`) și Urmaritor |
| Motor | densitate, presiune, alerte |
| Encodare JPEG | `S.jpeg()`, calitate 85, maxim 1080p |
| Fir → buclă | până când bucla asyncio preia rezultatul |
| Avans | cât stă imaginea pe loc după date (`AVANS`, intenționat) |
| Coada serverului | coada clientului din `ws()`, 60 de locuri |
| Transport + coada paginii | rețeaua plus cât așteaptă mesajul să fie preluat de firul principal al paginii |
| Decodare JPEG | `createImageBitmap` |
| Așteptare, desenare, pe ecran | până la cadrul de desenare, încărcarea texturii și render, până la cadrul următor |

## Ce am măsurat (13 decembrie, laptopul lui Rareș)

Condiții:
- placa Intel UHD integrată (browserul nu a folosit RTX 2050);
- detecțiile citite din `detectii/`;
- fereastra de 1920×1080, la 130%.

**Pe placa video a lui Mihai cifrele de randare vor fi altele: trebuie măsurat și acolo.**

Clipul „Piață văzută de sus” (în ms):

| Etapă | p50 | p95 |
|---|---|---|
| Server: citire + detecție + motor + JPEG | 22 | 33 |
| Avans (intenționat) | 361 | 389 |
| Coada serverului | 0,2 | 0,4 |
| Transport + coada paginii | 10 | 88 |
| Decodare JPEG | 20 | 92 |
| Așteptare + desenare + pe ecran | 91 | 219 |
| **Total, de la citire la ecran** | **498** | **594** |
| Total fără avans | 143 | 237 |

Desenare și date:
- Desenarea ține 12 cadre pe secundă, cu un cadru la 83 ms.
- GPU: fluidul ia 68 ms pe cadru, panoul video 14 ms.
- CPU: 25 ms pe cadru, din care 18 ms încărcarea imaginii 1080p în textură.
- Firul principal al paginii stă blocat 315 ms pe secundă.
- Sosesc 25 de cadre JPEG pe secundă, de 197 kB fiecare, adică 5 MB/s. Se desenează doar 9: restul sunt decodate degeaba.
- Datele ajung în pagină în 35 ms (p50). Apoi fluidul le netezește încă ~440 ms, cu două filtre de 0,22 s.
- Pe JSON trec ~580 kB/s pe clipul real și ~2 MB/s în simulare. `JSON.parse` durează sub 0,5 ms.

Simularea arată la fel: GPU 64 ms pe cadru, 12 fps, total 505 ms (154 ms fără avans).

## Concluzia

1. **Randarea e cea mai lentă.** Shader-ul fluidului (MSAA ×4, bloom, B-spline pe fiecare pixel) ia 64–70 ms pe placa integrată. Asta înseamnă 12 fps, iar imaginea pare că sacadează.
2. **Întârzierea pusă intenționat se simte.** Imaginea stă 0,36 s după date, iar fluidul netezește încă 0,44 s.
3. **Pagina face multă muncă degeaba.** Decodează 25 de cadre 1080p pe secundă și desenează 9. Încărcarea fiecărei imagini în textură blochează firul principal.
4. **Encodarea, coada și transportul nu sunt problema în regim normal:** sub 10 ms. Coada are însă 60 de locuri și nu păstrează doar ultimul cadru. Când pagina îngheață (la pornire, la schimbarea tab-ului) se umple: am văzut 59 din 60, adică +544 ms, și se golește greu.
