"""Tot demo-ul pe un singur PC, fara retea. Ctrl+C opreste tot.

  python demo.py                                 inregistrarea Annei (cam1) + simularea (sim)
  python demo.py --video alt.mp4                 alt clip in stanga (implicit clipuri/HT21-14.mp4)
  python demo.py --live                          detectia Annei ruleaza pe bune, pe placa video, in locul inregistrarii
  python demo.py --rezerva                       clipul de rezerva HT21-04

Pagini:  http://localhost:8766/clip    clip + fluid, din acelasi unghi
         http://localhost:8766/unghi   doar fluidul (ecranul lui Rares: ?vedere3d=http://localhost:8766/unghi)
         http://localhost:8767/clip    simularea, cu momentul critic
Redis:   redis://127.0.0.1:6379/0      pentru ecranul colegilor
Puntea lui Sebi: ws://localhost:8765   (--fara-punte daca ecranul lui Rares vine cu puntea lui)
"""
import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

AICI = Path(__file__).parent
ANNE = AICI / "echipa" / "hackstage-anne"
SEBI = AICI / "echipa" / "hackstage-crowd-infra"
PY_ANNE = AICI / ".venv-anne" / "Scripts" / "python.exe"      # separat: ultralytics schimba torch si opencv
REDIS = "redis://127.0.0.1:6379/0"


def ocupat(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--video")
    a.add_argument("--calib", default=str(ANNE / "calib.json"))
    a.add_argument("--live", action="store_true")
    a.add_argument("--rezerva", action="store_true")
    a.add_argument("--fara-sim", action="store_true", help="nu trimite simularea pe Redis")
    a.add_argument("--fara-punte", action="store_true", help="nu porneste puntea lui Sebi")
    a = a.parse_args()
    for port in (6379, 8766, 8767) + (() if a.fara_punte else (8765,)):
        if ocupat(port):
            raise SystemExit(f"Portul {port} e ocupat: demo-ul ruleaza deja sau e pornit alt program pe el.")

    nume = "ht21-04" if a.rezerva else "ht21-14"
    server = ["server3d.py", "--redis", REDIS, "--feed", "cam1", "--calib", a.calib, "--port", "8766"]
    if a.rezerva:
        server += ["--calib-feed", "ht21-04"]
    a.video = a.video or str(AICI / "clipuri" / ("HT21-04.mp4" if a.rezerva else "HT21-14_camera_fixa_30s.mp4"))
    if Path(a.video).exists():
        server += ["--video", a.video]
    else:
        print(f"Nu gasesc {a.video}: stanga ramane fara clip.")
    comenzi = [["redis_local.py"], ["motor.py", "--redis", REDIS], server,
               ["server3d.py", "--de-la", "20", "--port", "8767"] + ([] if a.fara_sim else ["--publica"])]
    if not a.fara_punte:
        comenzi.append([str(SEBI / "ws_bridge.py")])
    if a.live:
        comenzi.append([str(ANNE / "run.py"), "--video", str(Path(a.video).resolve()), "--calib", str(Path(a.calib).resolve()),
                        "--feed", "cam1", "--calib-feed", "ht21-04" if a.rezerva else "cam1", "--loop", "--redis", REDIS])
    else:
        comenzi.append([str(ANNE / "tools" / "replay.py"), str(ANNE / "inregistrari" / f"cam1_{nume}.jsonl"),
                        "--loop", "--redis", REDIS])
    mediu = {**os.environ, "REDIS_URL": REDIS, "REDIS_HOST": "127.0.0.1", "REDIS_PORT": "6379", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    pornite = []

    def porneste(c):
        al_annei = c[0].endswith("run.py")
        return subprocess.Popen([str(PY_ANNE) if al_annei else sys.executable, *c], cwd=ANNE if al_annei else AICI, env=mediu)

    try:
        for c in comenzi:
            pornite.append((porneste(c), c))
            time.sleep(1.5)
        print("\nGata:  http://localhost:8766/clip   si simularea  http://localhost:8767/clip\n", flush=True)
        while True:
            for i, (p, c) in enumerate(pornite):
                if p.poll() is not None:
                    print(f"{Path(c[0]).name} s-a oprit, il repornesc.", flush=True)
                    pornite[i] = (porneste(c), c)
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        for p, _ in pornite:
            p.terminate()


if __name__ == "__main__":
    main()
