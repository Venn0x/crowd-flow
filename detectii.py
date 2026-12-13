"""Detectiile calculate dinainte, ca aplicatia sa mearga in timp real si pe un laptop fara placa NVIDIA.

  python detectii.py            calculeaza ce lipseste pentru clipurile din probe.CLIPURI (are nevoie de CUDA)
  python detectii.py --tot      le recalculeaza pe toate

La rulare:  CUDA -> detectie live;  fara CUDA -> fisierele din detectii/;  --live -> detectie live oricum, si pe procesor.
Doar detectia vine din fisier. Viteza (Farneback), densitatea, presiunea, alertele si fluidul se calculeaza mereu pe loc.
"""
import argparse
import importlib.metadata
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

AICI = Path(__file__).parent
DOSAR = AICI / "detectii"
FIN = 8                 # coordonatele se tin in 1/8 de pixel, pe uint16
ETICHETE = {"gpu": "detecție live, GPU", "cpu": "detecție live, pe procesor", "fisier": "detecții calculate dinainte",
            "simulare": "simulare, fără detecție"}


def are_cuda():
    """Varianta de torch pentru procesor nici nu se mai importa: porneste cu cateva secunde mai repede."""
    try:
        if "+cu" not in importlib.metadata.version("torch"):
            return False
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def cale(fisier):
    return DOSAR / (fisier.replace("/", "__") + ".npz")


def strange(L):
    """Lista de matrici n_i x k -> (o singura matrice, unde incepe fiecare cadru)."""
    return np.concatenate(L) if L else np.zeros((0, 2)), np.cumsum([0] + [len(x) for x in L]).astype(np.int32)


def intreg(x):
    return np.clip(np.round(np.asarray(x) * FIN), 0, 65535).astype(np.uint16)


class Tensor:
    """Cat ii trebuie lui agresiv.py dintr-un tensor torch."""

    def __init__(self, x):
        self.x = x

    def __len__(self):
        return len(self.x)

    def cpu(self):
        return self

    def numpy(self):
        return self.x


class Rezultat:
    def __init__(self, B, K):
        self.boxes = type("Cutii", (), {"xyxy": Tensor(B), "__len__": lambda s: len(B)})()
        self.keypoints = type("Puncte", (), {"data": Tensor(K)})()


class Fisier:
    """Detectiile unui clip. `cadru` = indicele cadrului in mp4, il pune probe.py inainte de fiecare pas.

    detect(c) tine locul detectorului de capete, iar obiectul apelat direct tine locul modelului YOLO pose.
    """

    def __init__(self, fisier):
        with np.load(cale(fisier)) as z:
            self.d = {k: z[k] for k in z.files}
        self.calib = json.loads(str(self.d["calib"]))
        self.cadru = 0

    def _felie(self, nume):
        u = self.d[f"{nume}_u"]
        k = min(max(self.cadru, 0), len(u) - 2)
        return slice(u[k], u[k + 1])

    def detect(self, _=None):
        return self.d["cap"][self._felie("cap")].astype(float) / FIN

    def __call__(self, *_, **__):
        f = self._felie("om")
        K = np.empty((f.stop - f.start, 17, 3))
        K[..., :2] = self.d["om_xy"][f] / FIN
        K[..., 2] = self.d["om_c"][f] / 255
        return [Rezultat(self.d["om"][f].astype(float) / FIN, K)]


def deschide(fisier):
    """Detectiile clipului, sau None daca lipsesc ori sunt facute pe alta varianta a clipului."""
    if not fisier or not cale(fisier).exists():
        return None
    f = Fisier(fisier)
    if int(f.d["octeti"]) != (AICI / "clipuri" / f"{fisier}.mp4").stat().st_size:
        print(f"detectii/{fisier}: clipul s-a schimbat, ruleaza din nou detectii.py", flush=True)
        return None
    return f


def calculeaza(fisier, aproape, calib, capete, schelete):
    """aproape: schelete (clip filmat din multime) sau doar capete (de sus)."""
    sursa = AICI / "clipuri" / f"{fisier}.mp4"
    v, n, t0 = cv2.VideoCapture(str(sursa)), 0, time.time()
    L = []
    while True:
        ok, c = v.read()
        if not ok:
            break
        if aproape:
            r = schelete.model(c, imgsz=schelete.imgsz, conf=schelete.conf, verbose=False, device=0, max_det=200)[0]
            B = r.boxes.xyxy.cpu().numpy().reshape(-1, 4)
            K = r.keypoints.data.cpu().numpy().reshape(-1, 17, 3) if len(B) else np.zeros((0, 17, 3))
            L.append((intreg(B), intreg(K[..., :2]), np.round(K[..., 2] * 255).astype(np.uint8)))
        else:
            L.append(intreg(np.asarray(capete.detect(c), float).reshape(-1, 2)))
        n += 1
    if aproape:
        d = dict(zip(("om", "om_u"), strange([x[0] for x in L])))
        d |= {"om_xy": np.concatenate([x[1] for x in L]), "om_c": np.concatenate([x[2] for x in L])}
    else:
        d = dict(zip(("cap", "cap_u"), strange(L)))
    DOSAR.mkdir(exist_ok=True)
    np.savez_compressed(cale(fisier), calib=json.dumps(calib), octeti=sursa.stat().st_size, **d)
    gasiti = len(d["om" if aproape else "cap"]) / max(n, 1)
    print(f"{fisier}: {n} cadre in {time.time() - t0:.0f} s, {gasiti:.0f} oameni pe cadru, "
          f"{cale(fisier).stat().st_size / 1e6:.1f} MB", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--tot", action="store_true")
    a = a.parse_args()
    if not are_cuda():
        raise SystemExit("Aici e nevoie de placa NVIDIA: pe procesor ar dura ore.")
    import probe
    p = None
    for k, (_, fisier, *rest) in enumerate(probe.CLIPURI):
        if not fisier or (not a.tot and deschide(fisier)):
            continue
        if p is None:
            p = probe.Proba(k, live=True)
        else:
            p.ales = k
            p.deschide()
        calculeaza(fisier, p.zoom, p.calib, p.cap, p.om)
    print("gata", flush=True)


if __name__ == "__main__":
    main()
