"""De ce nu pleaca o alerta, desi grila arata risc:  python diagnoza.py --feed lyon   (langa motor.py; Ctrl+C = rezumatul)

O alerta de densitate sau presiune pleaca doar daca o pata de celule alaturate are cel putin CELULE_MIN celule la acel
nivel SI tine CONFIRMARE secunde. Aici se vede, pentru fiecare nivel, cat de mare a fost pata si cat a tinut.
"""
import argparse
import json

import numpy as np
import redis
from scipy.ndimage import label

from comun import CELULA, conectare
from motor import CELULE_MIN, CONFIRMARE, NIVELURI


def pata(risc, nivel):
    """Cate celule de nivelul cerut are cea mai buna pata, numarate ca in Motor.zone()."""
    pete, n = label(risc >= 1, structure=np.ones((3, 3)))
    return max((int(((pete == k) & (risc >= nivel)).sum()) for k in range(1, n + 1)), default=0)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--redis")
    a.add_argument("--feed", default="lyon")
    a = a.parse_args()
    sub = conectare(a.redis).pubsub(ignore_subscribe_messages=True)
    sub.subscribe("presiune", "alerts")
    S = {k: {"celule": 0, "cadre": 0, "din": None, "tinut": 0.0, "t": None} for k in NIVELURI}
    alerte, t0 = {}, None
    print(f"Ascult feed-ul '{a.feed}'. Ctrl+C = rezumat.", flush=True)
    try:
        for m in sub.listen():
            d = json.loads(m["data"])
            if d.get("feed") != a.feed:
                continue
            if m["channel"] == b"alerts":
                alerte[d["tip"], d["nivel"]] = alerte.get((d["tip"], d["nivel"]), 0) + 1
                continue
            t, risc = d["t"], np.array(d["risc"])
            if t0 is not None and t < t0 - 1:
                for s in S.values():
                    s["din"] = None
            t0 = t
            for k, s in S.items():
                c = pata(risc, k)
                s["cadre"] += c > 0
                if c > s["celule"]:
                    s["celule"], s["t"] = c, t
                s["din"] = None if c < CELULE_MIN else t if s["din"] is None else s["din"]
                if s["din"] is not None:
                    s["tinut"] = max(s["tinut"], t - s["din"])
    except (KeyboardInterrupt, redis.RedisError, OSError):
        pass
    print(f"\nRegula: pata de minimum {CELULE_MIN * CELULA**2:g} m², tinuta {CONFIRMARE:g} s.")
    for k, s in S.items():
        motiv = ("nu a aparut" if not s["cadre"] else "pata prea mica" if s["celule"] < CELULE_MIN
                 else "a tinut prea putin" if s["tinut"] < CONFIRMARE else "indeplineste regula")
        print(f"  {NIVELURI[k]:8} cea mai mare pata {s['celule'] * CELULA**2:5.2f} m² (s {s['t']}), "
              f"peste arie cel mult {s['tinut']:4.1f} s  ->  {motiv}")
    print("Alerte primite:", ", ".join(f"{n} x {t} {v}" for (t, v), n in alerte.items()) or "niciuna")


if __name__ == "__main__":
    main()
