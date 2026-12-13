> Copiat din repo-ul Annei, `annelisemp15/hackstage-anne`, commitul 300c389 (`eval/REZULTATE_CONFLICT.md`), neschimbat.
>
> **Atenție:** cifrele sunt pentru detectoarele Annei (`tools/agresiv.py` și `conflicts.py` din repo-ul ei), nu pentru `agresiv.py` de aici, care desenează pătratele roșii în demo. Acela are alte reguli și praguri și nu a fost evaluat.

# Conflict vs moshpit: detectorul de agresivitate din postură (`tools/agresiv.py`)

- **doar postură**: mână ≥ 1.0 înălțimi de corp/s care ajunge în altcineva sau trunchi împins ≥ 0.15 h, de ≥ 1 ori în 0.5 s; ignorat când peste 4 oameni se mișcă repede deodată. Pe acord: precizie 67%, recall 63%.
- **postură + context**: mână ≥ 1.0 înălțimi de corp/s care ajunge în altcineva sau trunchi împins ≥ 0.15 h, de ≥ 1 ori în 0.5 s; ignorat când peste 4 oameni se mișcă repede deodată; plus contextul: ignorat dacă în ±2,5 s contactul ține peste 45% din cadre sau se mișcă anormal peste 6% din imagine. Pe acord: precizie 68%, recall 57%.
- **postură + context, prudent**: mână ≥ 2.5 înălțimi de corp/s care ajunge în altcineva sau trunchi împins ≥ 0.15 h, de ≥ 2 ori în 1.5 s; ignorat când peste 4 oameni se mișcă repede deodată; plus contextul: ignorat dacă în ±2,5 s contactul ține peste 45% din cadre sau se mișcă anormal peste 6% din imagine. Pe acord: precizie 78%, recall 33%.

Praguri alese doar pe jumătatea de acord din SCFD (75 + 75 de clipuri); tabelul e pe restul.

| Clipuri (test) | Nr. | Doar postură | Postură + context | Postură + context, prudent |
|---|---|---|---|---|
| Bătăi reale, camere de supraveghere (SCFD, test) | 75 | 48/75 prinse (64%) | 44/75 prinse (59%) | 22/75 prinse (29%) |
| Încăierare de arhivă, anii '20 (conflict_01) | 1 | 1/1 prinse (100%) | 1/1 prinse (100%) | 1/1 prinse (100%) |
| Fără bătaie, aceleași camere (SCFD, test) | 75 | 20/75 cu alarmă falsă (27%) | 20/75 cu alarmă falsă (27%) | 9/75 cu alarmă falsă (12%) |
| Moshpit / concert, oameni care sar (Pexels) | 9 | 5/9 cu alarmă falsă; 9.0/min (1.8 min) | 2/9 cu alarmă falsă; 1.7/min (1.8 min) | 2/9 cu alarmă falsă; 1.7/min (1.8 min) |
| Mulțimi dense care merg (HT21) | 6 | 2/6 cu alarmă falsă; 1.4/min (4.3 min) | 2/6 cu alarmă falsă; 0.5/min (4.3 min) | 0/6 cu alarmă falsă; 0.0/min (4.3 min) |

**Doar postură:** pe SCFD test (75 bătăi + 75 normale) precizie 71%, recall 64%, F1 0.67; pe moshpit + mulțimi normale 3.6 alarme false pe minut.
**Postură + context:** pe SCFD test (75 bătăi + 75 normale) precizie 69%, recall 59%, F1 0.63; pe moshpit + mulțimi normale 0.8 alarme false pe minut.
**Postură + context, prudent:** pe SCFD test (75 bătăi + 75 normale) precizie 71%, recall 29%, F1 0.42; pe moshpit + mulțimi normale 0.5 alarme false pe minut.

Cum se citește: un clip „prins” are cel puțin o alarmă; clipurile SCFD au 2 s. Precizia depinde de cât de rare sunt bătăile. Pe un festival real, unde ele sunt foarte rare, cifra care contează e alarmele false pe minut de mulțime normală.
Contextul: pragul de durată (45%) e p95 pe bătăile din acord, ales fără moshpit-uri. Pragul de mișcare colectivă (6%) e cel din `conflicts.py`, ales înainte privind două moshpit-uri de la Mada (06 și 08), deci pe moshpit-uri cifra e puțin optimistă. Pe clipurile SCFD (2 s) fluxul nu apucă să învețe mișcarea normală, așa că acolo contează doar durata contactului.
Surse: SCFD = Surveillance Camera Fight Dataset (Aktı et al., 2019, 300 de clipuri de 2 s, licență MIT); moshpit și conflict_01 de pe Pexels (lista Madei); HT21 = CroHD (Sundararaman et al., CVPR 2021).

## Detectorul din mișcarea mulțimii (`conflicts.py`), pe clipurile lungi

Același set, fără SCFD: detectorul are nevoie de ~10 s după eveniment (cine rămâne jos, cine fuge, cât din mulțime se mișcă). Pragurile sunt cele din demo, nereglate pe aceste clipuri, în afară de regula de mișcare colectivă (vezi README).

| Clipuri | Nr. | Rezultat | Alarme false | Doar „info” |
|---|---|---|---|---|
| Încăierare de arhivă, anii '20 (conflict_01) | 1 | 0/1 prinse | – | 0 |
| Moshpit / concert, oameni care sar (Pexels) | 9 | 1/9 cu alarmă falsă | 0.6 pe minut (1.8 min) | 4 |
| Mulțimi dense care merg (HT21) | 6 | 0/6 cu alarmă falsă | 0.0 pe minut (4.3 min) | 0 |
