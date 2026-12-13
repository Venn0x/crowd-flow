"""Puncte pe capete: fiecare cap din cadru devine un punct (în pixeli; în metri îl trece run.py prin H).

Detectoare (toate întorc un array N×2 de puncte în pixelii cadrului întreg):
  - YoloHeads: YOLO11-pose pe bucăți de imagine (tiles) mărite. Punctul capului = media
    punctelor feței (nas, ochi, urechi); dacă nu se văd, partea de sus a corpului.
    Merge bine unde se văd și corpurile; la 6–9 oameni/m² ratează capete (vezi tools/eval_heads.py).
  - GtHeads: adnotările HT21 (CroHD). Puncte perfecte, ca să testăm restul fluxului și să-i dăm
    lui Mihai date reale cât timp detectorul nu e gata.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"


def _dedupe(pts: np.ndarray, scores: np.ndarray, radius: np.ndarray) -> np.ndarray:
    """Același cap găsit în două bucăți suprapuse: păstrăm punctul cu scorul mai mare."""
    if len(pts) == 0:
        return pts
    order = np.argsort(-scores)
    keep: List[int] = []
    for i in order:
        if all(np.hypot(*(pts[i] - pts[k])) > max(radius[i], radius[k]) for k in keep):
            keep.append(i)
    return pts[keep]


class YoloHeads:
    name = "yolo-tiles"
    short = "YOLO pe bucati"

    def __init__(self, weights: Optional[str] = None, tile: int = 480, overlap: float = 0.25,
                 imgsz: int = 640, conf: float = 0.2, roi=None):
        import torch
        from ultralytics import YOLO

        torch.set_num_threads(4)  # lăsăm nuclee libere pentru fluxul optic, care merge pe fiecare cadru
        self.model = YOLO(weights or str(MODELS / "yolo11n-pose.pt"))
        self.tile, self.overlap, self.imgsz, self.conf = tile, overlap, imgsz, conf
        self.roi = roi  # [x, y, w, h] în pixeli: doar zona cu sol, ca să nu pierdem timp pe cer/clădiri

    def _tiles(self, W: int, H: int):
        x0, y0, w, h = self.roi if self.roi else (0, 0, W, H)
        step = int(self.tile * (1 - self.overlap))
        xs = list(range(x0, max(x0 + 1, x0 + w - self.tile + 1), step)) or [x0]
        ys = list(range(y0, max(y0 + 1, y0 + h - self.tile + 1), step)) or [y0]
        if xs[-1] + self.tile < x0 + w:
            xs.append(max(x0, x0 + w - self.tile))
        if ys[-1] + self.tile < y0 + h:
            ys.append(max(y0, y0 + h - self.tile))
        return [(x, y) for y in ys for x in xs]

    def detect(self, frame: np.ndarray) -> np.ndarray:
        H, W = frame.shape[:2]
        tiles = self._tiles(W, H)
        crops = [frame[y : y + self.tile, x : x + self.tile] for x, y in tiles]
        results = self.model(crops, conf=self.conf, imgsz=self.imgsz, verbose=False)
        pts, scores, radius = [], [], []
        for (tx, ty), res in zip(tiles, results):
            if res.boxes is None or len(res.boxes) == 0:
                continue
            boxes = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            kps = res.keypoints.data.cpu().numpy() if res.keypoints is not None else None
            th, tw = res.orig_shape
            for i, (x1, y1, x2, y2) in enumerate(boxes):
                bw, bh = x2 - x1, y2 - y1
                # o persoană tăiată de marginea bucății (care nu e și marginea imaginii) apare în bucata vecină
                if (x1 <= 1 and tx > 0) or (y1 <= 1 and ty > 0) or (x2 >= tw - 1 and tx + tw < W) or (y2 >= th - 1 and ty + th < H):
                    continue
                face = kps[i][:5] if kps is not None else None
                vis = face[face[:, 2] > 0.3] if face is not None else np.zeros((0, 3))
                if len(vis) >= 2:
                    hx, hy = vis[:, 0].mean(), vis[:, 1].mean()
                else:
                    hx, hy = (x1 + x2) / 2, y1 + 0.1 * bh
                pts.append((tx + hx, ty + hy))
                scores.append(confs[i])
                radius.append(max(6.0, 0.35 * bw))
        if not pts:
            return np.zeros((0, 2))
        return _dedupe(np.array(pts), np.array(scores), np.array(radius))


class GtHeads:
    """Adnotările HT21: `cadru, id, x, y, w, h, conf, clasa, vizibilitate`; cadrul N din gt = cadrul N−1 din mp4."""

    name = "gt (adnotări HT21)"
    short = "adnotari HT21"

    def __init__(self, gt_path: str):
        a = np.loadtxt(gt_path, delimiter=",")
        a = a[(a[:, 7] >= 1) & (a[:, 7] <= 3)]  # clasele 1–3 = oameni
        self.by_frame: Dict[int, np.ndarray] = {}
        frames = a[:, 0].astype(int) - 1
        for f in np.unique(frames):
            r = a[frames == f]
            self.by_frame[int(f)] = np.c_[r[:, 2] + r[:, 4] / 2, r[:, 3] + r[:, 5] / 2, r[:, 1], r[:, 4]]
        self.frame_idx = 0

    def at(self, frame_idx: int) -> np.ndarray:
        """N×4: x, y, id, lățimea capului (px)."""
        return self.by_frame.get(frame_idx, np.zeros((0, 4)))

    def detect(self, frame: np.ndarray, frame_idx: Optional[int] = None) -> np.ndarray:
        return self.at(self.frame_idx if frame_idx is None else frame_idx)[:, :2]


def match_points(pred: np.ndarray, gt: np.ndarray, radius: np.ndarray):
    """Potrivire greedy punct-cu-punct, în raza capului. Întoarce (tp, fp, fn)."""
    if len(pred) == 0 or len(gt) == 0:
        return 0, len(pred), len(gt)
    D = np.hypot(pred[:, None, 0] - gt[None, :, 0], pred[:, None, 1] - gt[None, :, 1])
    ok = D <= radius[None, :]
    pi, gi = np.nonzero(ok)
    used_p, used_g, tp = set(), set(), 0
    for k in np.argsort(D[pi, gi], kind="stable"):
        a, b = int(pi[k]), int(gi[k])
        if a in used_p or b in used_g:
            continue
        used_p.add(a)
        used_g.add(b)
        tp += 1
    return tp, len(pred) - tp, len(gt) - tp


class TrainedHeads:
    """Detectorul de capete antrenat pe HT21 (tools/train_heads.py), rulat pe bucăți de 640×640 la rezoluția
    originală, exact ca la antrenare: capetele au aceeași mărime aparentă. Detecțiile din bucățile suprapuse
    se unesc cu NMS; punctul capului = centrul boxului."""

    name = "YOLO11n antrenat pe capete HT21"
    short = "YOLO capete HT21"

    def __init__(self, weights: Optional[str] = None, tile: int = 640, conf: float = 0.2, roi=None):
        import torch
        from ultralytics import YOLO

        torch.set_num_threads(4)
        self.model = YOLO(weights or str(MODELS / "cap.pt"))
        self.tile, self.conf, self.roi = tile, conf, roi

    def _tiles(self, W: int, H: int):
        t = self.tile
        xs = list(range(0, max(1, W - t + 1), t))
        if xs[-1] + t < W:
            xs.append(W - t)
        ys = list(range(0, max(1, H - t + 1), t - 200))
        if ys[-1] + t < H:
            ys.append(H - t)
        tiles = [(x, y) for y in ys for x in xs]
        if self.roi:
            rx, ry, rw, rh = self.roi
            tiles = [(x, y) for x, y in tiles if x < rx + rw and x + t > rx and y < ry + rh and y + t > ry]
        return tiles

    def detect(self, frame: np.ndarray) -> np.ndarray:
        H, W = frame.shape[:2]
        tiles = self._tiles(W, H)
        crops = [frame[y : y + self.tile, x : x + self.tile] for x, y in tiles]
        if not crops:
            return np.zeros((0, 2))
        results = self.model(crops, conf=self.conf, imgsz=self.tile, verbose=False)
        boxes, scores = [], []
        for (tx, ty), res in zip(tiles, results):
            if res.boxes is None or len(res.boxes) == 0:
                continue
            b = res.boxes.xyxy.cpu().numpy()
            b[:, [0, 2]] += tx
            b[:, [1, 3]] += ty
            boxes.append(b)
            scores.append(res.boxes.conf.cpu().numpy())
        if not boxes:
            return np.zeros((0, 2))
        b, s = np.vstack(boxes), np.concatenate(scores)
        keep = cv2.dnn.NMSBoxes([[float(x1), float(y1), float(x2 - x1), float(y2 - y1)] for x1, y1, x2, y2 in b],
                                s.tolist(), self.conf, 0.4)
        keep = np.array(keep).reshape(-1)
        b = b[keep]
        pts = np.c_[(b[:, 0] + b[:, 2]) / 2, (b[:, 1] + b[:, 3]) / 2]
        if self.roi:
            rx, ry, rw, rh = self.roi
            pts = pts[(pts[:, 0] >= rx) & (pts[:, 0] <= rx + rw) & (pts[:, 1] >= ry) & (pts[:, 1] <= ry + rh)]
        return pts
