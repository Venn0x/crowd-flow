# Datele Lyon în motor (Sebi)

Traiectorii reale de la Fête des Lumières, Lyon, decembrie 2022, redate pe `flow` și `points` ca și cum ar veni de la o cameră, după regulile din [DATE_NOI.md](DATE_NOI.md).

**Sursa:** Dufour et al., „Dense Crowd Dynamics and Pedestrian Trajectories: A Multiscale Field Dataset from the Festival of Lights in Lyon”, *Scientific Data* (2025), DOI 10.1038/s41597-025-04732-3. Fișierele: Zenodo, DOI 10.5281/zenodo.13830435, `Data_Madras.zip` (33,6 MB, md5 `2ad3436fb8c6b25ebc72d51eacfa1abb`), licență CC BY 4.0, deci le putem arăta în demo cu sursa citată.

## Pornire

Datele nu sunt în repo. Descarci `Data_Madras.zip` de pe Zenodo și îl dezarhivezi lângă repo, în `../lyon/date/`, sau dai calea cu `--date`.

```
python motor.py                                   # în alt terminal
python lyon.py                                    # LargeView_zoom_O, timp real, în buclă
python lyon.py --secventa TopView_2B              # secvența cea mai densă
python lyon.py --viteza 4                         # de 4 ori mai repede: pornește motorul cu --hz 40
python lyon.py --o-data                           # o singură trecere, pentru evaluare
```

`feed` e `lyon`. `t` e secunda de la începutul secvenței; la reluarea buclei sare înapoi și motorul o ia de la zero.

## Ce face cu datele

- Fișierele au coloanele `id frame x/m y/m z/m [id_global] t/s x_RGF y_RGF`. Folosesc `x/m`, `y/m` (metri, sistemul local al camerei) și `t/s`.
- TopView sunt filmate de sus la 30 de cadre/s; LargeView vin de la o cameră CCTV, interpolate de autori la 10 cadre/s.
- Fiecare om e adus pe un pas fix de 0,1 s, prin interpolare liniară.
- Viteza = deplasarea pe 0,5 s, înapoi; la începutul unui traseu, înainte.
- Colțul setului e mutat în (0, 0) o singură dată; mărimea zonei vine din date și ajunge la motor prin `flow`.
- `tracks` are toți oamenii din cadru (`--fara-trasee` le scoate).

## Secvențele

Densitatea e calculată cu `comun.densitate`, aceeași funcție ca în motor, o dată pe secundă.

| Secvență | Durată | Oameni | Maxim deodată | Zona (m) | ρ max | Secunda vârfului |
|---|---|---|---|---|---|---|
| TopView_1A | 211 s | 965 | 73 | 9,5 × 5,5 | 3,88/m² | 188 |
| TopView_1B | 160 s | 685 | 68 | 10,0 × 5,5 | 3,12/m² | 87 |
| TopView_1C | 204 s | 673 | 50 | 9,5 × 5,0 | 2,23/m² | 174 |
| TopView_2A | 161 s | 711 | 110 | 9,0 × 6,0 | 3,68/m² | 68 |
| **TopView_2B** | 136 s | 612 | 122 | 9,5 × 6,0 | **5,04/m²** | 104 |
| TopView_2C | 182 s | 693 | 63 | 9,5 × 5,5 | 3,11/m² | 26 |
| TopView_2D | 161 s | 529 | 49 | 9,0 × 5,5 | 2,20/m² | 85 |
| TopView_2E | 73 s | 218 | 48 | 9,0 × 5,5 | 2,44/m² | 51 |
| TopView_2F | 80 s | 183 | 30 | 9,0 × 5,0 | 2,14/m² | 77 |
| LargeView_zoom_A | 74 s | 740 | 567 | 15,5 × 30,5 | 3,72/m² | 16 |
| LargeView_zoom_O | 120 s | 741 | 595 | 15,0 × 24,5 | 3,55/m² | 28 |

**Pentru demo:** `LargeView_zoom_O` arată cel mai bine (~600 de oameni, zonă apropiată de cea implicită a motorului). `TopView_2B` e cea mai densă.

## Primele rezultate prin motor

Rulate pe 13.12, cu `redis_local.py`, `motor.py --hz 40` și `lyon.py --viteza 4 --o-data`. De refăcut în timp real înainte să intre pe slide.

| Secvență | ρ max pe `field` | P max | risc max | Alerte |
|---|---|---|---|---|
| LargeView_zoom_O | 3,44/m² | 0,37 1/s² | 0 | 3 × `valuri`, atenție (s 12,8, 18,3, 20,8) |
| TopView_2B | 4,32/m² | 0,66 1/s² | 3 | 12 × `valuri`, atenție (prima la s 72,4) |

**De ce TopView_2B are risc 3 fără alertă de presiune** (verificat cu `diagnoza.py --feed lyon`, în timp real, `motor.py` la 10 Hz):

```
Regula: pata de minimum 1 m², tinuta 1 s.
  info     cea mai mare pata  0.25 m² (s 103.1), peste arie cel mult  0.0 s  ->  pata prea mica
  atentie  cea mai mare pata  0.25 m² (s 103.1), peste arie cel mult  0.0 s  ->  pata prea mica
  critic   cea mai mare pata  0.25 m² (s 103.1), peste arie cel mult  0.0 s  ->  pata prea mica
Alerte primite: 12 x valuri atentie
```

Riscul a fost într-o singură celulă (0,25 m²), sub minimul de 1 m², deci regula de arie a oprit alerta, cum trebuie. În timp real au ieșit aceleași 12 mesaje `valuri` ca la 4×. Ele sunt 5 episoade (o alertă și retrimiterile ei la 5 s), numărate în [EVALUARE.md](EVALUARE.md).
