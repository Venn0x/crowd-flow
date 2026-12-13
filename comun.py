"""Ce folosesc la comun generatorul si motorul: gridul, densitatea, Redis.

Conventia gridului (trebuie sa fie aceeasi la toata echipa):
  - originea (0,0) e coltul sol_m cu x si y minime; coordonatele sunt >= 0
  - matricile sunt M[iy][ix]; celula [iy][ix] acopera x in [ix*c, (ix+1)*c), y la fel
"""
import json
import os
import sys

import numpy as np
import redis
from scipy.ndimage import gaussian_filter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # consola Windows nu stie ț

CELULA = 0.5     # m
SIGMA = 0.7      # m, raza nucleului gaussian (R = 1 m la Helbing: sigma = R / sqrt(2))


REDIS = os.environ.get("REDIS_URL", "redis://172.16.19.10:6379/0")   # Redis-ul echipei, prin WireGuard


def conectare(url=None):
    url = url or REDIS
    r = redis.Redis.from_url(url, socket_connect_timeout=3)
    r.ping()
    return r


def text(d):
    """JSON fara spatii: la cateva mii de numere pe mesaj conteaza pe un Wi-Fi slab."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("-0.0,", "0,").replace("0.0,", "0,")


def puncte_din(d):
    """Contractul zice "points"; versiunea veche a planului zicea "pts", o accept si pe ea."""
    return d["points"] if "points" in d else d["pts"]


def netezire(m):
    return gaussian_filter(m, SIGMA / CELULA, mode="constant")


def densitate(pts, forma):
    """rho [oameni/m2] = (oameni pe celula, neteziti gaussian) / aria celulei."""
    ny, nx = forma
    pts = np.asarray(pts, float).reshape(-1, 2)
    n, _, _ = np.histogram2d(pts[:, 1], pts[:, 0], bins=(ny, nx),
                             range=((0, ny * CELULA), (0, nx * CELULA)))
    # impartirea la netezire(1) corecteaza marginea: acolo o parte din nucleu cade in afara cadrului
    return netezire(n) / netezire(np.ones(forma)) / CELULA**2
