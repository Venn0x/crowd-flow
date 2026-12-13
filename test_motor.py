"""python test_motor.py : formulele pe cazuri cu raspuns cunoscut, apoi tot scenariul."""
import numpy as np

from comun import densitate
from generator import Multime, mesaje
from motor import Motor, Praguri

F = (26, 48)
ny, nx = F
pts4 = np.array([((i + .5) / 2, (j + .5) / 2) for i in range(nx) for j in range(ny)])  # 4/m2
assert np.allclose(densitate(pts4, F), 4), "densitate uniforma"

def ruleaza(v_la):
    m = Motor(Praguri(rho=3.9, p_mare=0.035))
    for k in range(40):
        vx, vy = v_la(k)
        m.flux(k / 10, vx, vy)
        m.puncte(k / 10, pts4)
    return m.camp()

u = np.ones(F)
_, var, p, _ = ruleaza(lambda k: (1.0 * u, 0.5 * u))
assert var.max() < 1e-9, "toti merg la fel: presiune zero"
s = 0.1
_, var, p, risc = ruleaza(lambda k: (s * (-1) ** k * u, 0 * u))
assert np.allclose(var, s**2, rtol=.01) and np.allclose(p, 4 * s**2, rtol=.01), "Var = s^2, P = 4 s^2"
assert (risc == 3).all()
gol = np.where(np.arange(nx) < 10, np.nan, 1.0) * u
_, var, _, _ = ruleaza(lambda k: (gol, gol))
assert np.isfinite(var).all() and var.max() < 1e-9, "celulele null nu conteaza"
print("formule: ok")

g, m, toate = Multime(), Motor(), []
for k in range(1000):
    a, f = mesaje(g, k / 10, .1, k / 10, "sim", .03)
    m.flux(f["t"], f["vx"], f["vy"])
    m.puncte(a["t"], a["points"])
    if k % 2 == 0:
        c = m.camp()
        al = m.alerte(*c)
        toate += al
        for x in al:
            print(f"  ALERTA t={x['t']:.1f} {x['nivel']} {x['tip']} celula={x['celula']} valoare={x['valoare']} {x['mesaj']}")
        if k % 100 == 0:
            rho, var, p, risc = c
            print(f"t={k/10:4.0f}  rho max {rho.max():.2f}  P max {p.max():.4f}  P max sub 4/m2 {p[rho < 4].max():.4f}  celule pe nivel {np.bincount(risc.ravel(), minlength=4)}")
assert min(x["t"] for x in toate) > 20, "nicio alerta cat e rara"
assert {x["nivel"] for x in toate} == {"info", "atentie", "critic"}
assert all(set(x) >= {"t", "feed", "nivel", "tip", "celula", "valoare", "mesaj", "zona", "rho", "J", "Var", "P", "prag", "trend", "formula", "sursa"} for x in toate)
assert max(x["t"] for x in toate) < 95, "se stinge cand multimea se raspandeste"
print("scenariu: ok")
def coridor():
    """Un coridor in care intra tot mai multi: rho urca de la 2 la 6, viteza scade dupa Weidmann. Primul semn trebuie sa apara."""
    from motor import Motor
    rng, m, gasit = np.random.default_rng(1), Motor(forma=(16, 60), feed="coridor"), []
    baza = np.c_[rng.uniform(0, 30, 1440), rng.uniform(0, 8, 1440)]
    x = 0.0
    for i in range(600):
        t = i * 0.1
        rho = 2 + 4 * min(t / 50, 1)
        v = 1.34 * (1 - np.exp(-1.913 * (1 / rho - 1 / 5.4))) if rho < 5.4 else 0.0
        x += v * 0.1
        n = int(rho * 240)
        p = np.c_[(baza[:n, 0] + x) % 30, baza[:n, 1]]
        m.flux(t, np.full((16, 60), v), np.zeros((16, 60)))
        m.puncte(t, p)
        gasit += [(a["tip"], a["t"], a["J"], a["rho"]) for a in m.alerte(*m.camp()) if a["tip"] == "valuri"]
    assert gasit, "semnul timpuriu nu apare in coridor"
    assert gasit[0][2] < 0.8
    print(f"coridor: ok, valuri la t={gasit[0][1]:.1f} s, J={gasit[0][2]}, rho={gasit[0][3]}")


coridor()
