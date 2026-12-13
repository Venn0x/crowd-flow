# Schema alertei

Vine pe canalul Redis `alerts` și pe WebSocket, ca `{"canal": "alerts", "date": {...}}`. Câmpurile vechi au rămas la fel, deci codul existent merge în continuare. Mesajele de mai jos sunt copiate exact cum le publică `motor.py` pe simulare; aceleași sunt și în `alerte_exemplu.jsonl`.

## Alertă critică de presiune

```json
{
  "t": 28.0,
  "feed": "sim",
  "nivel": "critic",
  "tip": "presiune",
  "celula": [
    3,
    53
  ],
  "valoare": 0.0553,
  "mesaj": "densitate 5,1/m² (prag 4), presiune 0,055 1/s² (peste pragul 0,04) = densitate × varianța vitezei 0,0108 m²/s², pe 5,8 m²",
  "zona": {
    "x": 25.49,
    "y": 1.97,
    "raza": 1.35,
    "arie": 5.75
  },
  "rho": 5.13,
  "J": 0.52,
  "Var": 0.0108,
  "P": 0.0553,
  "prag": {
    "marime": "P",
    "semn": ">=",
    "valoare": 0.04,
    "unitate": "1/s²"
  },
  "trend": {
    "secunde": 15.0,
    "rho_pe_s": 0.1286,
    "J_pe_s": 0.0201,
    "P_pe_s": 0.00172
  },
  "formula": "P = ρ · Var = 5,13 × 0,0108 = 0,055 1/s²",
  "sursa": "Helbing, Johansson, Al-Abideen, Phys. Rev. E 75, 046109 (2007)"
}
```

## Câmpurile

| Câmp | Ce e |
|---|---|
| `t`, `feed` | secunda din filmare și camera |
| `nivel` | `info`, `atentie`, `critic` |
| `tip` | `densitate`, `valuri`, `presiune` (din ecranul lui Rareș poate veni și `conflict`, de la Anne, fără câmpurile noi) |
| `celula` | `[rând, coloană]`, celule de 0,5 m: locul cel mai grav |
| `valoare` | mărimea care a depășit pragul: ρ, J sau P, după `tip` |
| `mesaj` | explicația într-o propoziție |
| `zona` | centrul `x`, `y`, `raza` în metri, `arie` în m² |
| `rho`, `J`, `Var`, `P` | toate din aceeași celulă, oameni/m², oameni/(m·s), m²/s², 1/s² |
| `prag` | `marime` (`rho`, `J`, `P`), `semn` (`>=` sau `<`), `valoare`, `unitate` |
| `trend` | panta pe secundă pentru ρ, J și P, pe ultimele `secunde`. **Poate fi `null`** în primele ~8 s |
| `serie` | `{t, rho, J, P}`: valorile din aceeași celulă, la fiecare 0,5 s din ultimele 15 s, din care e calculată panta. Ultimul punct e chiar alerta. Lipsește la alertele din alte surse (de exemplu `conflict`) |
| `formula` | calculul cu cifrele lui, gata de afișat |
| `sursa` | articolul din care vine pragul |

Numerele sunt rotunjite, deci produsul refăcut cu pixul poate diferi la ultima zecimală. O alertă care continuă se retrimite la 5 s; grupeaz-o după `tip` și zone apropiate.

## Pagina pentru manageri: `/alerte`

`http://localhost:8768/alerte` (și pe `server3d.py`, portul 8766). În pagina 3D o deschide butonul „Alerte explicate”.

- În stânga: alertele active, apoi cele încheiate. O alertă e un loc: densitatea și presiunea din aceeași zonă stau împreună, ca să se vadă cum a urcat de la Info la Critic.
- În dreapta, cea aleasă: valoarea față de prag, de unde vine pragul (din articol sau ales de noi), ρ, J, Var și P din celula alertei (ρ și P și acum), graficul din `serie` cu pragurile, harta densității cu zona, formula și articolul, cu DOI.
- Singură arată cea mai gravă alertă activă. Un clic pe alta o fixează; „Urmărește automat” revine.
- Se leagă la `/ws?alerte=1`: primește doar `alerts`, `calib`, `reincarca`, `field` și `presiune`. La conectare primește și ultimele 40 de alerte, cu `"vechime"` (secunde) lângă `"date"`, deci nu e goală dacă o deschizi după ce a început alerta.
- Ce înseamnă fiecare prag și articolele sunt în `web/alerte.js` (`PRAG`, `ARTICOL`), scrise după comentariile din `Praguri`.

## Semnul timpuriu: `valuri`

Apare când, în ultimele 15 s, densitatea crește, iar debitul scade și ajunge sub 0,8 oameni/(m·s). Cere cel puțin 2 oameni/m², ca o stradă goală să nu dea alarmă. Pragul de 2/m² e ales de noi; 0,8 vine din articol.

```json
{
  "t": 49.4,
  "feed": "sim",
  "nivel": "atentie",
  "tip": "valuri",
  "celula": [
    2,
    38
  ],
  "valoare": 0.69,
  "mesaj": "densitatea crește cu 3,1 oameni/m² pe minut, iar debitul a scăzut la 0,69 oameni/(m·s) (sub pragul 0,8), pe 2,8 m²",
  "zona": {
    "x": 19.2,
    "y": 1.43,
    "raza": 0.94,
    "arie": 2.75
  },
  "rho": 5.95,
  "J": 0.69,
  "Var": 0.0234,
  "P": 0.139,
  "prag": {
    "marime": "J",
    "semn": "<",
    "valoare": 0.8,
    "unitate": "oameni/(m·s)"
  },
  "trend": {
    "secunde": 15.0,
    "rho_pe_s": 0.0509,
    "J_pe_s": -0.0065,
    "P_pe_s": 0.0023
  },
  "formula": "J = ρ · |⟨v⟩| = 5,95 × 0,12 = 0,69 oameni/(m·s)",
  "sursa": "Helbing, Johansson, Al-Abideen, Phys. Rev. E 75, 046109 (2007)"
}
```

**Ce am verificat:** apare într-un coridor sintetic în care debitul scade (`test_motor.py`) și nu dă nicio alarmă pe cele 4 filmări reale de sus, câte ~36 s fiecare.

**Ce nu merge încă:** în simularea cu scena, `valuri` vine *după* alerta critică sau deloc, pentru că mulțimea de acolo se strânge, nu curge printr-o îngustare. Deci nu putem spune că simularea arată avansul de 30 de minute. Pentru asta trebuie datele Lyon sau o simulare cu flux. Spectrul oscilațiilor (Gu 2025) nu e făcut.

## Alertă de densitate

```json
{
  "t": 20.1,
  "feed": "sim",
  "nivel": "info",
  "tip": "densitate",
  "celula": [
    10,
    60
  ],
  "valoare": 4.28,
  "mesaj": "densitate 4,3/m² (prag 4), presiune 0,008 1/s² (sub pragul 0,02) = densitate × varianța vitezei 0,0018 m²/s², pe 10,2 m²",
  "zona": {
    "x": 26.82,
    "y": 5.62,
    "raza": 1.81,
    "arie": 10.25
  },
  "rho": 4.28,
  "J": 0.48,
  "Var": 0.0018,
  "P": 0.0076,
  "prag": {
    "marime": "rho",
    "semn": ">=",
    "valoare": 4.0,
    "unitate": "oameni/m²"
  },
  "trend": {
    "secunde": 14.6,
    "rho_pe_s": 0.0921,
    "J_pe_s": 0.0245,
    "P_pe_s": 0.00031
  },
  "formula": "ρ = 4,28 oameni/m², media pe ~1 m în jur",
  "sursa": "Gu et al., Nature 638 (2025)"
}
```
