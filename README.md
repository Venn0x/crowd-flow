# Crowd Flow: mulțimea ca fluid

Echipa Mițili Pițili, HACKSTAGE 2026. Din filmarea unei camere obișnuite calculăm densitatea, vitezele și presiunea unei mulțimi.

## Pornire

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python probe.py
```

**Pentru demo, cel mai fluid:** `python probe.py --din-fisier` (25 cadre/s și cu NVIDIA). Cifrele: [docs/MASURATORI.md](docs/MASURATORI.md).

Deschide <http://localhost:8768/clip>. Săgeata dreapta schimbă filmarea. Alt port: `--port 8770`. Direct pe o filmare: `--clip 4` (simularea).

Pentru manageri: <http://localhost:8768/alerte>, fiecare alertă explicată (prag, trend, formula, articolul). Vezi [docs/ALERTE.md](docs/ALERTE.md).

**Nu ai nevoie de placă video.** Fără NVIDIA, pozițiile oamenilor vin din `detectii/`, calculate dinainte cu același model. Restul (viteze, densitate, presiune, alerte, 3D) se calculează pe loc. Pagina scrie în ce mod rulează. Cu NVIDIA și `requirements-live.txt`, detecția e live.

## Drumul unui cadru

```
probe.py            citește clipul, detectează, calculează            ~53 ms pe RTX 5070
  detector/         capetele (YOLO11n, cap.pt), de la Anne            37 ms
  Urmaritor         viteza fiecărui cap, din ultimele ~0,8 s           6 ms
  motor.py          densitate, varianță, presiune, alerte              3 ms
  S.jpeg()          cadrul ca JPEG, calitate 85, maxim 1080p           4 ms
server3d.py         coada fiecărui client și WebSocket-ul /ws
web/fluid.js        pagina: filmarea, fluidul (three.js), planul, graficul
```

Cât durează fiecare etapă, pe calculatorul tău: deschide `/clip?masoara` (vezi `docs/MASURATORI.md`).

## Ce trece prin WebSocket (`/ws?clip=1`)

- **Binar**: 8 octeți `float64` little endian cu `t` (secunda), apoi JPEG-ul.
- **Text**: `{"canal": "...", "date": {...}}`, cu canalele `calib`, `points`, `flow`, `field`, `presiune`, `alerts`, `suspecti`, `reincarca`.
- Fiecare client are coada lui (`Client` în `server3d.py`): din cadre și grile pleacă doar ultimul, alertele și restul pleacă toate, în ordine.
- Datele pleacă cu 0,35 s înaintea cadrului (`AVANS`), ca pagina să aibă timp să le netezească.
- `/ws?alerte=1` (pagina `/alerte`): fără cadre, doar alertele, calibrarea și densitatea cu presiunea, plus ultimele alerte la conectare.

## Fișiere

| Fișier | Rol |
|---|---|
| `probe.py` | aplicația și lista de filmări (`CLIPURI`) |
| `server3d.py` | WebSocket, JPEG, simularea, varianta pe Redis (port 8766) |
| `web/` | pagina și fluidul 3D; `alerte.html` / `alerte.js`, pagina managerilor |
| `motor.py` | densitatea, debitul, presiunea (Helbing 2007), alertele. Schema lor: [docs/ALERTE.md](docs/ALERTE.md) |
| `agresiv.py` | schelete și regula pentru îmbrânceli |
| `generator.py` | mulțimea simulată. Date noi (Lyon, Jülich): [docs/DATE_NOI.md](docs/DATE_NOI.md) |
| `calibreaza.py`, `calib_clipuri.json` | scara în metri, din dungile trecerii de pietoni |
| `detectii.py`, `detectii/` | detecțiile calculate dinainte |
| `test_motor.py` | testul motorului |
| `diagnoza.py` | de ce nu pleacă o alertă deși grila arată risc |
| `lyon.py` | traiectoriile reale de la Lyon 2022, redate pe `flow` și `points` ca o cameră: [docs/LYON.md](docs/LYON.md) |
| `evaluare.py` | alarmele false pe filmări reale și avansul alertei pe simulare, cu sursa fiecărei cifre: [docs/EVALUARE.md](docs/EVALUARE.md) |

## Pe Redis-ul echipei (cu WireGuard pornit)

```
python generator.py --de-la 20
python motor.py
python server3d.py --redis
```

Local, fără VPN: `python redis_local.py`, apoi `set REDIS_URL=redis://127.0.0.1:6379/0`.

## De știut

- Pe filmările reale am măsurat cel mult 1,8 oameni/m². Alerta critică apare doar în simulare.
- Pătratul roșu înseamnă mișcare bruscă lângă cineva, de verificat de un om.
- **Repo-ul rămâne privat**: în clipuri apar oameni reali. Clipurile HT21 sunt din setul CroHD, moshpit_05 e de pe Pexels.
