# Cum bagi un set de traiectorii în motor (Lyon, Jülich)

## Ce trimiți

Două mesaje la fiecare pas, întâi `flow`, apoi `points`, cu același `t`:

```python
import numpy as np
from comun import CELULA, conectare, text
from generator import flux_pe_grid

r = conectare()                                   # sau conectare("redis://127.0.0.1:6379/0")
colt = xy_toate.min(0)                            # mută colțul în (0, 0), o singură dată pentru tot setul
forma = tuple(int(np.ceil(m / CELULA)) for m in (xy_toate.max(0) - colt)[::-1])      # (rânduri y, coloane x)

# la fiecare pas: p = pozițiile (N, 2) în metri, v = vitezele (N, 2) în m/s, id-urile oamenilor, t în secunde
p = p - colt
vx, vy = flux_pe_grid(p, v, forma)
r.publish("flow", text({"feed": "lyon", "t": t, "celula": CELULA, "vx": vx.round(3).tolist(), "vy": vy.round(3).tolist()}))
r.publish("points", text({"feed": "lyon", "t": t, "points": p.round(3).tolist(),
                          "tracks": [{"id": int(i), "x": float(x), "y": float(y)} for i, (x, y) in zip(ids, p)]}))
```

## Reguli

- **Câmpul e `points`.** Merge și `pts`. `tracks` e opțional: motorul nu îl citește, îl folosește doar pagina 3D pentru trasee.
- **Merge orice zonă, dar mărimea vine din `flow`.** Fără `flow`, motorul rămâne pe 13 × 24 m, iar J, Var și P sunt 0.
- **Punctele din afara zonei sunt ignorate.** Coordonatele trebuie să fie pozitive.
- **`t` e în secundele datelor**, crescător. Dacă sare înapoi cu peste 1 s sau înainte cu peste 10 s, motorul o ia de la zero.
- **~10 mesaje pe secundă de date.** Dacă redai accelerat de N ori, pornește `motor.py --hz` cu 10 × N, altfel sare peste pași.
- **Viteza**: diferența de poziție pe ~0,5 s, nu între două cadre vecine. Altfel zgomotul intră în Var și umflă presiunea.

## Simularea și momentul critic

`python generator.py` (fără `--de-la`): secundele 0–40 mulțimea se strânge, 40–85 rămâne densă, 85–100 se împrăștie, apoi reia. `t` din mesaje e ora calculatorului, deci secunda din scenariu = `t` minus primul `t`.

Alertele, măsurate pe 3 rulări (seed 7, 11, 23):

| Alertă | Secunda din scenariu | Înainte de secunda 40 |
|---|---|---|
| densitate, info | 20,1–20,4 | ~20 s |
| presiune, atenție | 25,7–26,0 | ~14 s |
| presiune, critic | 27,6–28,0 | ~12 s |

**Secunda 40 e momentul în care se termină strângerea, ales de noi. Nu e un accident simulat.** Deci pe slide: „în simulare, alerta critică vine cu ~12 s înainte ca mulțimea să ajungă la strângerea maximă”. Cele 30 de minute sunt doar din articolul despre Mecca.
