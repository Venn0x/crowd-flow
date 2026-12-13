"""Oamenii cu miscari bruste spre altii, de verificat de un om. Nu "recunoaste agresori": masoara miscarea.

YOLO11-pose gaseste scheletele; pentru fiecare om urmarit:
  lovitura = mana care se misca repede fata de umerii lui SI ajunge la alt om de aceeasi marime (aceeasi distanta)
  impins   = trunchiul isi schimba brusc viteza fata de mersul lui de pana atunci, cu cineva lipit de el
Mainile ridicate deasupra capului nu conteaza (dans, aplauze). Viteza e in trunchiuri pe secunda, deci nu depinde de zoom.
"""
from collections import deque

import numpy as np
from scipy.optimize import linear_sum_assignment

PRAG = 1.0
MIN_PX = 45             # trunchiul, in pixeli


class Om:
    def __init__(self, nr, t, cutie):
        self.nr, self.t, self.cutie, self.ist, self.scor, self.motiv, self.mers, self.vechi, self.ordin = nr, t, cutie, deque(maxlen=12), 0.0, "", None, 0, 0


def iou(a, b):
    x = np.clip(np.minimum(a[:, None, 2:], b[None, :, 2:]) - np.maximum(a[:, None, :2], b[None, :, :2]), 0, None).prod(2)
    arie = lambda c: (c[:, 2:] - c[:, :2]).prod(1)
    return x / (arie(a)[:, None] + arie(b)[None] - x + 1e-6)


class Agresivi:
    def __init__(self, model, imgsz=960, conf=0.3, device=0):
        if isinstance(model, str):
            from ultralytics import YOLO
            model = YOLO(model)
        self.device = device
        self.model, self.imgsz, self.conf, self.oameni, self.urm, self.semnalati = model, imgsz, conf, [], 1, 0

    def goleste(self):
        self.oameni = []

    def pas(self, t, cadru):
        r = self.model(cadru, imgsz=self.imgsz, conf=self.conf, verbose=False, device=self.device, max_det=200)[0]
        B = r.boxes.xyxy.cpu().numpy().astype(float)
        K = r.keypoints.data.cpu().numpy().astype(float) if len(B) else np.zeros((0, 17, 3))
        self.oameni = [o for o in self.oameni if t - o.t < 0.7]
        perechi = {}
        if self.oameni and len(B):
            M = iou(np.array([o.cutie for o in self.oameni]), B)
            perechi = {j: i for i, j in zip(*linear_sum_assignment(-M)) if M[i, j] > 0.25}
        acum = []
        for j, (b, k) in enumerate(zip(B, K)):
            if j in perechi:
                o = self.oameni[perechi[j]]
            else:
                o = Om(self.urm, t, b)
                self.urm += 1
                self.oameni.append(o)
            o.dt, o.t, o.cutie = t - o.t, t, b
            umeri = k[5:7]
            o.ok = umeri[:, 2].min() > 0.5
            o.u = 0.0
            if o.ok:
                mij = umeri[:, :2].mean(0)
                lat = np.hypot(*(umeri[0, :2] - umeri[1, :2]))
                trunchi = np.hypot(*(k[11:13, :2].mean(0) - mij)) if k[11:13, 2].min() > 0.5 else 0
                o.u = max(1.3 * lat, trunchi, 0.35 * (b[2] - b[0]))
                o.ist.append((t, k, mij, o.u))
            acum.append(o)
        self._scoruri(t, acum)
        return acum

    def _scoruri(self, t, acum):
        mers = {}
        for o in acum:                                   # cat s-a mutat fiecare in ultimele ~0,2 s
            v = [h for h in o.ist if 0.1 <= t - h[0] <= 0.3] if o.ok else []
            if v:
                o.v = v[-1]
                mers[o.nr] = (o.ist[-1][2] - o.v[2]) / (t - o.v[0])
        camera = np.median(list(mers.values()), 0) if len(mers) > 2 else np.zeros(2)
        for o in acum:
            o.scor *= np.exp(-max(o.dt, 0) / 1.5)
            if o.nr not in mers:
                continue
            (t1, k1, m1, u1), (t0, k0, m0, _) = o.ist[-1], o.v
            if u1 < MIN_PX:
                continue                                 # prea departe: eroarea scheletului e cat gestul
            altii = [p for p in acum if p is not o and p.u and 0.6 < p.u / o.u < 1.7]
            inst, motiv = 0.0, ""
            for um, cot, mana in ((5, 7, 9), (6, 8, 10)):
                if min(k1[[cot, mana], 2].min(), k0[mana, 2]) < 0.5 or k1[mana, 1] < k1[0, 1]:
                    continue
                viteza = np.hypot(*((k1[mana, :2] - m1) - (k0[mana, :2] - m0))) / u1 / (t1 - t0)
                varf = k1[mana, :2] + 0.35 * (k1[mana, :2] - k1[cot, :2])
                atinge = any(p.cutie[0] < varf[0] < p.cutie[2] and p.cutie[1] < varf[1] < p.ist[-1][2][1] + 1.2 * p.u
                             for p in altii if p.ist)
                if atinge and viteza / 5.5 > inst:
                    inst, motiv = viteza / 5.5, "mână rapidă spre altcineva"
            aproape = any(np.hypot(*(p.ist[-1][2] - m1)) < 1.6 * u1 for p in altii if p.ist)
            v = mers[o.nr] - camera
            if o.mers is None:
                o.mers = v
            impins = np.hypot(*(v - o.mers)) / u1 / 2.4 if o.vechi >= 4 else 0.0      # intai ii invatam mersul
            o.mers, o.vechi = o.mers + (v - o.mers) * 0.12, o.vechi + 1
            if aproape and impins > inst:
                inst, motiv = impins, "mutat brusc, cu cineva lipit de el"
            if inst > 0.6:                               # se aduna: o singura tresarire nu ajunge
                o.scor, o.motiv = min(o.scor + 0.28 * min(inst, 2), 2.0), motiv
                if o.scor >= PRAG and not o.ordin:
                    self.semnalati += 1
                    o.ordin = self.semnalati         # numarul de pe ecran: al catelea om semnalat
