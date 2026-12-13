"""Calibrarea clipurilor filmate de sus -> calib_clipuri.json. Se ruleaza o data: .venv-anne/Scripts/python calibreaza.py

Scara: marimea capetelor in pixeli creste liniar cu randul din imagine. Un cap are CAP metri, valoare scoasa din
dungile trecerilor de pietoni din HT21-03 si HT21-13 (45 cm vopsit + ~50 cm gol).
Inclinarea: din cat de inalt apare un om fata de capul lui; reperul e HT21-03, masurat pe aceleasi dungi.
Planul e cel al capetelor, deci punctele detectate cad direct in pozitia omului.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

AICI = Path(__file__).parent
sys.path.insert(0, str(AICI / "detector"))
CAP = 0.285                                  # m, marimea casetei de cap
UNGHI = {"HT21-03": 10.2, "HT21-13_stabilizat": 10.6}      # grade sub orizont, din dungi
CLIPURI = ["HT21-03", "HT21-13_stabilizat", "HT21-02_stabilizat", "HT21-15_stabilizat", "HT21-14_camera_fixa_30s"]


def main():
    from ultralytics import YOLO

    from anne.heads import TrainedHeads
    cap, om = TrainedHeads(), YOLO(str(AICI / "detector/models/yolo11m-pose.pt"))
    iesire, reper = {}, None
    for n in CLIPURI:
        v = cv2.VideoCapture(str(AICI / "clipuri" / f"{n}.mp4"))
        W, H, N = (int(v.get(k)) for k in (3, 4, 7))
        C, R = [], []
        for k in np.linspace(0, N - 2, 12).astype(int):
            v.set(1, int(k))
            ok, c = v.read()
            for x, y in cap._tiles(W, H) if ok else ():
                buc = c[y:y + 640, x:x + 640]
                b = cap.model(buc, imgsz=640, conf=0.4, verbose=False)[0].boxes.xyxy.cpu().numpy()
                C += [(y + (q[1] + q[3]) / 2, np.sqrt((q[2] - q[0]) * (q[3] - q[1]))) for q in b]
                r = om(buc, imgsz=960, conf=0.4, verbose=False)[0]
                for q, p in zip(r.boxes.xyxy.cpu().numpy(), r.keypoints.data.cpu().numpy()):
                    if p[15:17, 2].min() > 0.6 and q[1] > 4 and q[3] < 636:      # se vad gleznele: om intreg
                        R.append((y + q[1], q[3] - q[1]))
        r, s = np.array(C).T
        for _ in range(4):
            k, b = np.polyfit(r, s, 1)
            e = s - k * r - b
            bun = abs(e) < 1.5 * np.std(e)
            r, s = r[bun], s[bun]
        R = np.array(R)
        raport = float(np.median(R[:, 1] / (k * R[:, 0] + b)))
        if n == "HT21-03":
            reper = raport / np.cos(np.radians(UNGHI[n]))
        u = np.radians(UNGHI.get(n) or np.degrees(np.arccos(np.clip(raport / reper, 0.5, np.cos(np.radians(8))))))
        kd, vh = k / CAP, -b / k
        f = (H / 2 - vh) / np.tan(u)
        sc = lambda y: kd * (y - vh)
        sol = lambda x, y: [(x - W / 2) / sc(y), f / (sc(y) * np.cos(u))]
        img = [[0.02 * W, 0.98 * H], [0.98 * W, 0.98 * H], [0.98 * W, 0.06 * H], [0.02 * W, 0.06 * H]]
        m = np.array([sol(*p) for p in img])
        m -= m.min(0)
        iesire[n] = {"img_pts": img, "sol_m": m.round(3).tolist(), "img_size": [W, H]}
        print(f"{n}: om/cap {raport:.2f} ({len(R)} oameni), camera la {np.degrees(u):.0f} grade, "
              f"{np.cos(u) / kd:.0f} m deasupra capetelor, zona {m.max(0).round(1)} m", flush=True)
    (AICI / "calib_clipuri.json").write_text(json.dumps(iesire, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
