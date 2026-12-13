// Pagina managerilor (/alerte): fiecare alerta, explicata. Tip, zona, rho, J, Var, P, pragul depasit, trendul pe
// ultimele secunde, formula si articolul din care vine pragul.
//
// Primeste prin acelasi fir separat ca pagina 3D (legatura.js), de la /ws?alerte=1: alertele (la conectare si pe
// cele de dinainte, cu "vechime"), calibrarea, "reincarca" si grilele field / presiune, pentru harta.
// Schema alertei: docs/ALERTE.md. Pragurile si ce inseamna ele: motor.py (Praguri), cu articolele de mai jos.
// Tot ce vine de la server intra in pagina ca text (textContent), nu ca HTML.

const $ = id => document.getElementById(id);
const CEL = 0.5;                  // m, celula gridului din motor.py
const ACTIV_MS = 7000;            // motorul retrimite o alerta care continua la 5 s (REPETARE), deci 7 s fara ea = gata
const PAUZA_MS = 10000;           // dupa atata liniste, aceeasi zona e o alerta noua
const INCHISE_MAX = 40;
const NIVEL = { info: 1, atentie: 2, critic: 3 };
const NUME_NIVEL = { 1: 'Info', 2: 'Atenție', 3: 'Critic' };
const CLASA = { 1: 'nivel-info', 2: 'nivel-atentie', 3: 'nivel-critic' };
const TIP = {
  densitate: 'Densitate mare',
  presiune: 'Presiune: mulțimea devine turbulentă',
  valuri: 'Valuri stop-and-go, semn timpuriu',
  conflict: 'Conflict, de verificat de un om',
};
const TIP_SCURT = { densitate: 'Densitate', presiune: 'Presiune', valuri: 'Valuri', conflict: 'Conflict' };
const MARIME = {
  rho: { s: 'ρ', nume: 'Densitate', unit: 'oameni/m²', zec: 2 },
  J: { s: 'J', nume: 'Debit', unit: 'oameni/(m·s)', zec: 2 },
  Var: { s: 'Var', nume: 'Varianța vitezei', unit: 'm²/s²', zec: 4 },
  P: { s: 'P', nume: 'Presiune', unit: '1/s²', zec: 3 },
};

// Articolele din campul "sursa" al alertei. DOI-urile verificate pe 13 decembrie 2026.
const ARTICOL = {
  helbing: {
    autori: 'D. Helbing, A. Johansson, H. Z. Al-Abideen', titlu: 'The dynamics of crowd disasters: An empirical study',
    revista: 'Physical Review E 75, 046109 (2007)', doi: '10.1103/PhysRevE.75.046109',
    despre: 'Analizează filmările dezastrului de la Mina (Mecca), din pelerinajul din 2006: mulțimea trece de la curgere lină la valuri stop-and-go, apoi la mișcare turbulentă. De aici vine presiunea mulțimii, P = ρ · Var.',
  },
  gu: {
    autori: 'F. Gu, B. Guiselin, N. Bain, I. Zuriguel, D. Bartolo', titlu: 'Emergence of collective oscillations in massive human crowds',
    revista: 'Nature 638, 112–119 (2025)', doi: '10.1038/s41586-024-08514-6',
    despre: 'Filmări de la San Fermín (Pamplona): de la ~4 oameni/m², mulțimea începe să oscileze colectiv, ca un fluid. Aceleași oscilații apar în filmările de la Love Parade 2010.',
  },
  fruin: {
    autori: 'J. J. Fruin', titlu: 'The causes and prevention of crowd disasters',
    revista: 'în Engineering for Crowd Safety, Elsevier (1993)', doi: null,
    despre: 'Studiu clasic despre dezastrele din mulțimi: pe la 7 oameni/m², masa devine aproape fluidă și omul nu-și mai controlează mișcarea.',
  },
};
// De unde vin datele din care a iesit alerta, dupa feed. Lyon e CC BY 4.0: in demo il aratam cu sursa citata (docs/LYON.md).
function sursaDatelor(a) {
  const f = a.feed ?? feed, clip = calib?.clipuri?.[calib.ales];
  if (f === 'lyon') return {
    text: 'traiectorii reale de la Fête des Lumières, Lyon, decembrie 2022. Dufour et al., „Dense Crowd Dynamics and Pedestrian Trajectories: A Multiscale Field Dataset from the Festival of Lights in Lyon”, Scientific Data (2025), licență CC BY 4.0',
    doi: '10.1038/s41597-025-04732-3',
  };
  if (f === 'sim') return { text: 'mulțimea simulată de noi (generator.py), nu o filmare.' };
  if (clip) return { text: `filmarea „${clip}”${calib.sus ? ', din setul CroHD' : ''}; pozițiile oamenilor vin din detecția capetelor.` };
  return f ? { text: `camera ${f}.` } : null;
}
const cheieSursa = s => !s ? null : s.startsWith('Helbing') ? 'helbing' : /^Gu\b/.test(s) ? 'gu' : s.startsWith('Fruin') ? 'fruin' : null;

// Ce inseamna fiecare prag (comentariile din motor.Praguri). noi: pragul e ales de echipa, nu luat din articol.
const PRAG = {
  'rho:4': { noi: false, sens: 'De la ~4 oameni/m² mulțimea începe să se miște ca un fluid: în articol apar oscilații colective.' },
  'rho:7': { noi: false, sens: 'Pe la 7 oameni/m² masa e aproape fluidă: omul nu-și mai controlează mișcarea.' },
  'rho:9': { noi: true, sens: 'Densitate extremă. Pragul de 9 e ales de noi, peste cel de 7 din Fruin.' },
  'P:0.02': { noi: false, sens: 'De aici începe turbulența mulțimii: oamenii strânși sunt mișcați neregulat, fără să vrea.' },
  'P:0.04': { noi: true, sens: 'Dublul pragului de turbulență din articol (0,02). Nivelul critic la 0,04 e alegerea noastră.' },
  'J:0.8': { noi: false, sens: 'Sub 0,8 oameni/(m·s) au apărut valurile stop-and-go. Alerta cere și ca densitatea să crească și să fie de cel puțin 2 oameni/m²; pragul de 2 e ales de noi.' },
};
// Liniile punctate din grafice: [valoare, nume, (doar pentru tipul)]
const LINII = {
  rho: [[2, 'minim valuri', 'valuri'], [4, 'fluid'], [7, 'Fruin'], [9, 'extrem']],
  J: [[0.8, 'valuri']],
  P: [[0.02, 'turbulență'], [0.04, 'critic']],
};
const PANTA = {      // pe minut: zecimale si sub cat e "stabil"
  rho: { k: 'rho_pe_s', zec: 1, stabil: 0.2, unit: 'oameni/m²' },
  J: { k: 'J_pe_s', zec: 2, stabil: 0.05, unit: 'oameni/(m·s)' },
  P: { k: 'P_pe_s', zec: 3, stabil: 0.002, unit: '1/s²' },
};

// ------------------------------------------------------------------ mici ajutoare
function ro(x, z) {
  if (x == null || !Number.isFinite(x)) return '–';
  if (Math.abs(x) < 0.5 * 10 ** -z) x = 0;
  return x.toFixed(z).replace('.', ',').replace('-', '−');
}
const semnat = (x, z) => (x > 0 && ro(x, z) !== ro(0, z) ? '+' : '') + ro(x, z);
function zecPrag(v) {           // cat ii trebuie pragului: 4, 0,8, 0,02
  for (let z = 0; z < 4; z++) if (Math.abs(+(+v).toFixed(z) - v) < 1e-9) return z;
  return 4;
}
const zecValoare = (k, v) => k === 'P' && Math.abs(v) < 0.01 ? 4 : MARIME[k]?.zec ?? 2;
function durata(ms) {
  const s = Math.max(0, ms / 1000);
  return s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${ro(s / 3600, 1)} h`;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const SVG = 'http://www.w3.org/2000/svg';
function sv(tag, atr, parinte) {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(atr)) e.setAttribute(k, v);
  parinte?.append(e);
  return e;
}
const semn = n => { const s = el('span', CLASA[n]); s.append(el('i', 'semn')); return s; };

// ------------------------------------------------------------------ starea
const grupuri = [];      // o alerta = un loc: {id, fam, z: {x, y, r, arie}, prim, ultim, a, mesaje: [{t, n}], nivelMax}
let nrGrup = 0, alesId = null, automat = true, desenatId = null, desenatA = null;
let calib = null, feed = '';
const vazute = new Set();   // alertele deja primite: la o reconectare serverul le trimite din nou pe cele recente
let dens = null, pres = null, gnx = 0, gny = 0, ultimeDate = 0, hartaNoua = false;

const activ = g => Date.now() - g.ultim < ACTIV_MS;
const nivel = g => NIVEL[g.a.nivel] ?? 1;
const familie = a => a.tip === 'valuri' || a.tip === 'conflict' ? a.tip : 'camp';    // densitate si presiunea: aceeasi pata, care poate urca
function zonaDin(a) {
  if (a.zona) return { x: a.zona.x, y: a.zona.y, r: a.zona.raza ?? 1, arie: a.zona.arie };
  const [i, j] = a.celula ?? [0, 0];
  return { x: (j + .5) * CEL, y: (i + .5) * CEL, r: 1, arie: null };
}

function primesteAlerta(a, vechime) {
  if (!a || typeof a !== 'object') return;
  // doar cele reluate (cu vechime) pot fi dubluri; cele live trec mereu, ca un clip reluat sa-si arate iar alertele
  const cheie = `${a.feed}|${a.t}|${a.tip}|${a.celula}|${a.nivel}`;
  if (vechime != null && vazute.has(cheie)) return;
  vazute.add(cheie);
  if (vazute.size > 2000) vazute.delete(vazute.values().next().value);
  vechime ??= 0;
  const cand = Date.now() - vechime * 1000, z = zonaDin(a), f = familie(a), n = NIVEL[a.nivel] ?? 1, t = a.t ?? 0;
  let g = grupuri.find(g => g.fam === f && cand - g.ultim < PAUZA_MS && t >= (g.a.t ?? 0) - 1
    && Math.hypot(g.z.x - z.x, g.z.y - z.y) < Math.max(g.z.r, z.r) + 1);
  if (!g) {
    g = { id: ++nrGrup, fam: f, prim: cand, mesaje: [], nivelMax: 0 };
    grupuri.push(g);
  }
  Object.assign(g, { z, ultim: Math.max(g.ultim ?? 0, cand), a, nivelMax: Math.max(g.nivelMax, n) });
  g.mesaje.push({ t, n });
  if (a.feed) feed = a.feed;
  const inchise = grupuri.filter(x => !activ(x)).sort((p, q) => p.ultim - q.ultim);
  for (const x of inchise.slice(0, Math.max(0, inchise.length - INCHISE_MAX))) grupuri.splice(grupuri.indexOf(x), 1);
  actualizeaza();
}

function ordonate() {
  const act = grupuri.filter(activ).sort((p, q) => nivel(q) - nivel(p) || q.ultim - p.ultim);
  const inch = grupuri.filter(g => !activ(g)).sort((p, q) => q.ultim - p.ultim);
  return [act, inch];
}

// ------------------------------------------------------------------ bara de sus si lista
function scrieSus() {
  const nume = calib?.clipuri?.[calib.ales];
  $('clip').textContent = nume ?? (feed ? `camera ${feed}` : '');
  const l = $('legatura'), dt = performance.now() - ultimeDate;
  l.className = !ultimeDate ? '' : dt < 2500 ? 'viu' : 'oprit';
  l.lastChild.textContent = !ultimeDate ? 'Mă conectez…' : dt < 2500 ? 'Date live' : `Fără date de ${durata(dt)}`;
  const act = grupuri.filter(activ), nr = $('numar');
  nr.replaceChildren();
  for (const n of [3, 2, 1]) {
    const s = semn(n);
    s.append(el('b', null, String(act.filter(g => nivel(g) === n).length)), NUME_NIVEL[n]);
    nr.append(s);
  }
}

function rand(g, inchisa) {
  const a = g.a, n = nivel(g), b = el('button', `rand ${CLASA[n]}`);
  b.dataset.id = g.id;
  b.setAttribute('aria-current', g.id === alesId);
  const titlu = el('b', null, `${NUME_NIVEL[n]} · ${TIP_SCURT[a.tip] ?? a.tip ?? 'Alertă'}`);
  const cand = el('span', 'cand', inchisa ? `acum ${durata(Date.now() - g.ultim)}` : `de ${durata(Date.now() - g.prim)}`);
  const p = a.prag, k = p?.marime;
  const valoare = p ? `${MARIME[k]?.s ?? k} ${ro(a.valoare, zecValoare(k, a.valoare))} ${p.semn === '<' ? '<' : '≥'} ${ro(p.valoare, zecPrag(p.valoare))}` : 'fără prag';
  const unde = g.z.arie ? `${ro(g.z.arie, 1)} m² la x ${ro(g.z.x, 1)}, y ${ro(g.z.y, 1)} m` : `la x ${ro(g.z.x, 1)}, y ${ro(g.z.y, 1)} m`;
  b.append(el('i', 'semn'), titlu, cand, el('span', 'detaliu', `${valoare} · ${unde}`));
  b.onclick = () => { automat = false; alesId = g.id; actualizeaza(); };
  return b;
}

function scrieLista() {
  const [act, inch] = ordonate(), focus = document.activeElement?.dataset?.id;
  for (const [ol, lista, gol, inchisa] of [[$('active'), act, $('faraActive'), false], [$('inchise'), inch, $('faraInchise'), true]]) {
    ol.replaceChildren(...lista.map(g => { const li = el('li'); li.append(rand(g, inchisa)); return li; }));
    gol.hidden = lista.length > 0;
  }
  if (focus) document.querySelector(`.rand[data-id="${focus}"]`)?.focus();
}

// ------------------------------------------------------------------ detaliile alertei alese
function scrieDetalii(g) {
  const a = g.a, n = nivel(g), p = a.prag, k = p?.marime, cheie = p ? `${k}:${+p.valoare}` : null, pr = PRAG[cheie];
  $('alerta').className = CLASA[n];
  $('eticheta').lastChild.textContent = `${NUME_NIVEL[n]} · ${activ(g) ? 'activă' : 'încheiată'}`;
  $('titlu').textContent = TIP[a.tip] ?? a.tip ?? 'Alertă';
  $('mesaj').textContent = a.mesaj ?? '';
  scrieCand(g);
  $('automat').setAttribute('aria-pressed', automat);

  // pragul
  const M = MARIME[k];
  if (p) {
    const v = +a.valoare, prag = +p.valoare;
    $('erou').firstChild.textContent = ro(v, zecValoare(k, v));
    $('erou').lastChild.textContent = `${M?.s ?? k}, ${p.unitate ?? M?.unit ?? ''}`;
    $('fata').textContent = p.semn === '<'
      ? `${M?.s ?? k} < ${ro(prag, zecPrag(prag))}: cu ${Math.round((1 - v / prag) * 100)}% sub prag`
      : `${M?.s ?? k} ≥ ${ro(prag, zecPrag(prag))}: de ${ro(v / prag, 1)} ori pragul`;
    const max = Math.max(prag * 2, v * 1.1), metru = $('metru');
    metru.hidden = false;
    metru.firstChild.style.width = `${Math.min(100, v / max * 100)}%`;
    metru.lastChild.style.left = `${prag / max * 100}%`;
    metru.lastChild.dataset.t = `prag ${ro(prag, zecPrag(prag))}`;
    $('sens').textContent = pr?.sens ?? '';
    $('origine').hidden = !pr;
    $('origine').textContent = pr?.noi ? 'Prag ales de noi' : 'Prag din articol';
  } else {
    $('erou').firstChild.textContent = '–';
    $('erou').lastChild.textContent = '';
    $('fata').textContent = 'Alerta nu are prag numeric.';
    $('metru').hidden = true;
    $('sens').textContent = a.tip === 'conflict' ? 'Vine de la detecția de mișcări bruște lângă cineva: un om trebuie să se uite pe imagine.' : '';
    $('origine').hidden = true;
  }

  scrieMarimi(g);
  scrieTrend(a);
  scrieFormula(a);
  scrieSursa(a, pr);
  hartaNoua = true;
}

function scrieCand(g) {
  const a = g.a, bucati = [];
  if (a.t != null) bucati.push(`secunda ${ro(a.t, 1)} din clip`);
  bucati.push(activ(g) ? `activă de ${durata(Date.now() - g.prim)}` : `încheiată, ultimul mesaj acum ${durata(Date.now() - g.ultim)}`);
  bucati.push(g.mesaje.length === 1 ? 'un mesaj' : `${g.mesaje.length} mesaje`);
  const urcari = [];
  for (const m of g.mesaje) if (!urcari.length || m.n > urcari.at(-1).n) urcari.push(m);
  if (urcari.length > 1) bucati.push('a urcat: ' + urcari.map(m => `${NUME_NIVEL[m.n]} la ${ro(m.t, 1)} s`).join(' → '));
  $('cand').textContent = bucati.join(' · ');
}

function laCelula(g, grila) {
  const [i, j] = g.a.celula ?? [-1, -1];
  if (!grila || i < 0 || j < 0 || i >= gny || j >= gnx) return null;
  const v = grila[i * gnx + j];
  return Number.isFinite(v) ? v : null;
}

function scrieMarimi(g) {
  const a = g.a, p = a.prag, cont = $('marimi');
  cont.replaceChildren();
  for (const k of ['rho', 'J', 'Var', 'P']) {
    const M = MARIME[k], t = el('div', 'tila'), v = a[k];
    const depasit = p?.marime === k;
    if (depasit) t.classList.add('depasit');
    t.append(el('span', null, `${M.nume} ${M.s}`), el('b', null, ro(v, zecValoare(k, v))), el('em', null, M.unit));
    const mic = el('small');
    if (depasit) mic.append(`${p.semn === '<' ? 'sub' : 'peste'} pragul ${ro(p.valoare, zecPrag(p.valoare))}`);
    const acum = k === 'rho' ? laCelula(g, dens) : k === 'P' ? laCelula(g, pres) : null;
    if (acum != null) {
      if (depasit) mic.append(' · ');
      mic.append('acum ', el('strong', null, ro(acum, zecValoare(k, acum))));
      mic.dataset.acum = k;
    }
    if (mic.childNodes.length) t.append(mic);
    cont.append(t);
  }
  const [i, j] = a.celula ?? [];
  $('celula').textContent = i == null ? '' :
    `Toate patru din aceeași celulă de 0,5 m (rândul ${i}, coloana ${j}), locul cel mai grav din zonă.`;
}

function actualizeazaAcum(g) {         // doar cifrele "acum" din tile, fara sa refaca tot
  for (const m of document.querySelectorAll('#marimi small[data-acum]')) {
    const k = m.dataset.acum, v = laCelula(g, k === 'rho' ? dens : pres);
    if (v != null) m.querySelector('strong').textContent = ro(v, zecValoare(k, v));
  }
}

// ------------------------------------------------------------------ trendul: trei grafice mici, aceeasi axa de timp
let trend = null;          // {tr: [s fata de alerta], rho, J, P, linii, tip} pentru cursor si tabel
function scrieTrend(a) {
  const s = a.serie, cont = $('grafice');
  cont.replaceChildren();
  trend = s?.t?.length > 1 ? { tr: s.t.map(t => t - s.t.at(-1)), rho: s.rho, J: s.J, P: s.P, tip: a.tip, prag: a.prag } : null;
  for (const k of ['rho', 'J', 'P']) {
    const r = el('div', 'grafic'), M = MARIME[k], nume = el('div', 'nume', `${M.nume} ${M.s}`);
    nume.append(el('em', null, M.unit));
    const loc = el('div');
    loc.dataset.k = k;
    r.append(nume, loc, panta(a.trend, k));
    cont.append(r);
  }
  const t = a.trend;
  $('trendNota').textContent = !t ? 'Încă nu sunt 8 s de istoric: panta apare după primele secunde.'
    : `Panta e regresia liniară pe ultimele ${ro(t.secunde, 0)} s, calculată de motor.${trend ? ' Liniile punctate sunt pragurile.' : ' Serverul n-a trimis seria, doar panta.'}`;
  scrieTabel();
  deseneazaTrend();
}

function panta(t, k) {
  const d = el('div', 'panta'), P = PANTA[k], x = t?.[P.k];
  if (x == null) { d.textContent = ''; return d; }
  const pm = x * 60, cuv = Math.abs(pm) < P.stabil ? '→ stabil' : pm > 0 ? '↑ crește' : '↓ scade';
  d.append(el('strong', null, cuv), `${semnat(pm, P.zec)} pe minut`);
  return d;
}

function deseneazaTrend() {
  if (!trend) return;
  const t0 = Math.min(-15, trend.tr[0]);
  const locuri = [...document.querySelectorAll('#grafice [data-k]')];
  locuri.forEach((loc, idx) => {
    const k = loc.dataset.k, vals = trend[k];
    loc.replaceChildren();
    if (!vals?.length) return;
    const ultim = idx === locuri.length - 1, W = Math.max(120, loc.clientWidth), PR = 50, H = 62, PT = 8, PB = 4, AX = ultim ? 18 : 0;
    const prag = trend.prag?.marime === k ? +trend.prag.valoare : 0;
    const vmax = Math.max(...vals.filter(Number.isFinite), prag, { rho: 1, J: 0.4, P: 0.01 }[k]) * 1.18;
    const X = t => (t - t0) / -t0 * (W - PR), Y = v => PT + (1 - v / vmax) * (H - PT - PB);
    const g = sv('svg', { width: W, height: H + AX, role: 'img', 'aria-label': `${MARIME[k].nume}, ultimele ${ro(-t0, 0)} s` }, loc);
    sv('line', { x1: 0, x2: W - PR, y1: Y(0), y2: Y(0), stroke: 'var(--ax)', 'stroke-width': 1 }, g);
    const etichete = [];       // pragurile apropiate (0,02 si 0,04 cand P e mare) impart o eticheta, ca sa nu se suprapuna
    for (const [v, nume, doar] of LINII[k]) {
      if (v > vmax || (doar && doar !== trend.tip)) continue;
      const y = Y(v), text = `${ro(v, zecPrag(v))} ${nume}`, langa = etichete.find(e => Math.abs(e.y - y) < 13);
      sv('line', { x1: 0, x2: W - PR, y1: y, y2: y, stroke: 'var(--text2)', 'stroke-width': 1.5, 'stroke-dasharray': '6 4', opacity: .75 }, g);
      if (langa) { langa.text = `${text} · ${langa.text}`; langa.y = Math.min(langa.y, y); } else etichete.push({ y, text });
    }
    for (const { y, text } of etichete)
      sv('text', { x: 2, y: y < 16 ? y + 13 : y - 4, fill: 'var(--text2)', 'font-size': 11, stroke: 'var(--card)', 'stroke-width': 3, 'paint-order': 'stroke' }, g).textContent = text;
    const d = vals.map((v, i) => `${i ? 'L' : 'M'}${X(trend.tr[i]).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
    sv('path', { d, fill: 'none', stroke: 'var(--serie)', 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, g);
    const xe = X(trend.tr.at(-1)), ye = Y(vals.at(-1));
    sv('circle', { cx: xe, cy: ye, r: 4, fill: 'var(--serie)', stroke: 'var(--card)', 'stroke-width': 2 }, g);
    sv('text', { x: xe + 9, y: ye + 4, fill: 'var(--text)', 'font-size': 12.5, 'font-weight': 600 }, g).textContent = ro(vals.at(-1), zecValoare(k, vals.at(-1)));
    if (ultim) for (const t of [-15, -10, -5, 0].filter(t => t >= t0)) {
      sv('text', { x: X(t), y: H + 14, fill: 'var(--text2)', 'font-size': 11, 'text-anchor': t === 0 ? 'end' : t === t0 ? 'start' : 'middle' }, g)
        .textContent = t === 0 ? 'alerta' : `${ro(t, 0)} s`;
    }
    const cursor = sv('g', { visibility: 'hidden' }, g);
    sv('line', { y1: 0, y2: H, stroke: 'var(--text2)', 'stroke-width': 1 }, cursor);
    sv('circle', { r: 4, fill: 'var(--serie)', stroke: 'var(--card)', 'stroke-width': 2 }, cursor);
    Object.assign(loc, { cursor, X, Y, k });
    const tinta = sv('rect', { x: 0, y: 0, width: W, height: H + AX, fill: 'transparent' }, g);
    tinta.addEventListener('pointermove', e => cursorLa(e.clientX - g.getBoundingClientRect().left, e, t0, W - PR));
    tinta.addEventListener('pointerleave', ascundeCursor);
  });
}

function cursorLa(x, e, t0, latime) {
  const t = t0 + Math.min(1, Math.max(0, x / latime)) * -t0;
  let i = 0;
  for (let j = 1; j < trend.tr.length; j++) if (Math.abs(trend.tr[j] - t) < Math.abs(trend.tr[i] - t)) i = j;
  for (const loc of document.querySelectorAll('#grafice [data-k]')) {
    if (!loc.cursor) continue;
    const v = trend[loc.k][i], xi = loc.X(trend.tr[i]);
    loc.cursor.setAttribute('visibility', 'visible');
    const [linie, punct] = loc.cursor.children;
    linie.setAttribute('x1', xi); linie.setAttribute('x2', xi);
    punct.setAttribute('cx', xi); punct.setAttribute('cy', loc.Y(v));
  }
  const b = $('bula');
  b.replaceChildren(el('div', 't', trend.tr[i] === 0 ? 'la alertă' : `${ro(trend.tr[i], 1)} s față de alertă`));
  for (const k of ['rho', 'J', 'P']) {
    const r = el('div', 'r'), v = trend[k][i];
    r.append(el('i'), el('b', null, ro(v, zecValoare(k, v))), `${MARIME[k].s} ${MARIME[k].unit}`);
    b.append(r);
  }
  arataBula(e);
}
function ascundeCursor() {
  for (const loc of document.querySelectorAll('#grafice [data-k]')) loc.cursor?.setAttribute('visibility', 'hidden');
  $('bula').style.display = 'none';
}
function arataBula(e) {
  const b = $('bula');
  b.style.display = 'block';
  const w = b.offsetWidth, h = b.offsetHeight;
  b.style.left = `${Math.min(innerWidth - w - 8, e.clientX + 14)}px`;
  b.style.top = `${Math.max(8, e.clientY - h - 12)}px`;
}

function scrieTabel() {
  const cont = $('tabel');
  cont.replaceChildren();
  if (!trend) { $('vreauTabel').hidden = true; return; }
  $('vreauTabel').hidden = false;
  const tab = el('table'), cap = el('tr');
  for (const h of ['față de alertă', 'ρ oameni/m²', 'J oameni/(m·s)', 'P 1/s²']) cap.append(el('th', null, h));
  tab.append(cap);
  for (let i = trend.tr.length - 1; i >= 0; i--) {
    const r = el('tr');
    r.append(el('td', null, `${ro(trend.tr[i], 1)} s`), el('td', null, ro(trend.rho[i], 2)), el('td', null, ro(trend.J[i], 2)), el('td', null, ro(trend.P[i], 4)));
    tab.append(r);
  }
  cont.append(tab);
}
$('vreauTabel').onclick = () => {
  const d = $('tabel').classList.toggle('deschis');
  $('vreauTabel').setAttribute('aria-expanded', d);
  $('vreauTabel').textContent = d ? 'Ascunde tabelul' : 'Tabel';
};

// ------------------------------------------------------------------ formula si articolul
const SIMBOLURI = {
  presiune: [['ρ', 'densitatea: oameni pe m², numărați pe ~1 m în jur'],
    ['Var', 'varianța vitezei, ⟨|v|²⟩ − |⟨v⟩|²: cât de diferit se mișcă vecinii, pe ~1 m și pe ultimele 2 s'],
    ['P', 'presiunea mulțimii: oameni strânși care se mișcă neregulat']],
  valuri: [['ρ', 'densitatea: oameni pe m², numărați pe ~1 m în jur'],
    ['|⟨v⟩|', 'viteza medie a vecinilor, în m/s'],
    ['J', 'debitul: câți oameni trec printr-un metru, pe secundă']],
  densitate: [['ρ', 'densitatea: oamenii din jur, ponderați după distanță (gaussian), pe m²']],
};
function scrieFormula(a) {
  $('formula').textContent = a.formula ?? '–';
  const dl = $('simboluri');
  dl.replaceChildren();
  for (const [s, d] of SIMBOLURI[a.tip] ?? []) dl.append(el('dt', null, s), el('dd', null, d));
}
function scrieSursa(a, pr) {
  const art = ARTICOL[cheieSursa(a.sursa)], p = $('articol');
  p.replaceChildren();
  if (art) {
    if (art.doi) {
      const l = el('a', null, art.titlu);
      Object.assign(l, { href: `https://doi.org/${art.doi}`, target: '_blank', rel: 'noopener' });
      p.append(l);
    } else p.textContent = art.titlu;
    $('revista').textContent = `${art.autori} · ${art.revista}${art.doi ? ` · doi ${art.doi}` : ''}`;
    $('despre').textContent = art.despre;
  } else {
    p.textContent = a.sursa ?? 'Alerta nu numește un articol.';
    $('revista').textContent = $('despre').textContent = '';
  }
  $('notaNoi').textContent = pr?.noi ? 'Pragul din alerta asta nu e din articol: l-am ales noi, pornind de la el.' : '';
  const d = sursaDatelor(a), pd = $('date');
  pd.replaceChildren();
  pd.hidden = !d;
  if (d) {
    pd.append(el('b', null, 'Datele: '), d.text);
    if (d.doi) {
      const l = el('a', null, `doi ${d.doi}`);
      Object.assign(l, { href: `https://doi.org/${d.doi}`, target: '_blank', rel: 'noopener' });
      pd.append(', ', l);
    }
  }
}

// ------------------------------------------------------------------ harta: densitatea de acum, cu zonele
const RAMPA = [[0, [11, 20, 40]], [1, [14, 61, 126]], [2, [23, 87, 172]], [4, [51, 140, 237]], [7, [157, 200, 247]], [9, [232, 242, 254]]];
function culoare(v) {
  if (!(v > 0)) return RAMPA[0][1];
  for (let i = 1; i < RAMPA.length; i++) {
    const [b, cb] = RAMPA[i], [a, ca] = RAMPA[i - 1];
    if (v <= b) { const f = (v - a) / (b - a); return ca.map((c, k) => c + (cb[k] - c) * f); }
  }
  return RAMPA.at(-1)[1];
}
{
  const bara = $('bara'), max = RAMPA.at(-1)[0];
  bara.style.background = `linear-gradient(90deg, ${RAMPA.map(([v, c]) => `rgb(${c}) ${v / max * 100}%`).join(', ')})`;
  for (const [v, t] of [[0, '0'], [2, '2'], [4, '4 prag'], [7, '7'], [9, '9']]) {
    const s = el('span', null, t);
    s.style.left = `${v / max * 100}%`;
    bara.append(s);
  }
}
const harta = { ML: 34, MT: 4, MR: 6, MB: 22 };
const fundal = document.createElement('canvas');
function deseneazaHarta() {
  const g = grupuri.find(x => x.id === alesId), cv = $('plan');
  if (!g || $('alerta').hidden) return;
  const z = g.z;
  $('zonaText').textContent = `Centrul la x ${ro(z.x, 1)} m, y ${ro(z.y, 1)} m · rază ${ro(z.r, 1)} m${z.arie ? ` · ${ro(z.arie, 1)} m²` : ''}`
    + (g.a.celula ? ' · crucea: celula cu cifrele de mai sus' : '');
  if (!dens || !gnx) return;
  const { ML, MT, MR, MB } = harta, lat = $('harta').clientWidth;
  let W = lat - ML - MR, H = W * gny / gnx;
  if (H > 280) { H = 280; W = H * gnx / gny; }
  const dpr = devicePixelRatio || 1, cw = ML + W + MR, ch = MT + H + MB;
  if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) {
    cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr);
    cv.style.width = `${cw}px`; cv.style.height = `${ch}px`;
  }
  Object.assign(harta, { W, H });
  if (fundal.width !== gnx || fundal.height !== gny) { fundal.width = gnx; fundal.height = gny; }
  const fc = fundal.getContext('2d'), img = fc.createImageData(gnx, gny);
  for (let o = 0; o < gnx * gny; o++) {
    const v = dens[o];
    if (!Number.isFinite(v)) continue;
    const c = culoare(v);
    img.data[4 * o] = c[0]; img.data[4 * o + 1] = c[1]; img.data[4 * o + 2] = c[2]; img.data[4 * o + 3] = 255;
  }
  fc.putImageData(img, 0, 0);
  const c = cv.getContext('2d');
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.clearRect(0, 0, cw, ch);
  c.fillStyle = '#04060c';
  c.fillRect(ML, MT, W, H);
  c.imageSmoothingEnabled = true; c.imageSmoothingQuality = 'high';
  c.drawImage(fundal, ML, MT, W, H);
  const k = W / (gnx * CEL), px = x => ML + x * k, py = y => MT + y * k;
  // axele: din 5 in 5 m
  c.fillStyle = '#9aa6c3'; c.font = '11px "Segoe UI", system-ui, sans-serif';
  c.textAlign = 'center'; c.textBaseline = 'top';
  for (let x = 0; x <= gnx * CEL + 1e-6; x += 5) c.fillText(x ? `${x}` : '0 m', px(x), MT + H + 6);
  c.textAlign = 'right'; c.textBaseline = 'middle';
  for (let y = 0; y <= gny * CEL + 1e-6; y += 5) c.fillText(`${y}`, ML - 6, py(y));
  const cerc = (z, lat, alfa, culoareC) => {
    c.globalAlpha = alfa;
    c.beginPath(); c.arc(px(z.x), py(z.y), Math.max(4, z.r * k), 0, 2 * Math.PI);
    c.lineWidth = lat + 3; c.strokeStyle = '#04060c'; c.stroke();
    c.lineWidth = lat; c.strokeStyle = culoareC; c.stroke();
    c.globalAlpha = 1;
  };
  const stil = getComputedStyle(document.documentElement);
  const culoareNivel = n => stil.getPropertyValue(['', '--info', '--atentie', '--critic'][n]).trim();
  for (const x of grupuri) if (x !== g && activ(x)) cerc(x.z, 1.5, .6, culoareNivel(nivel(x)));
  cerc(z, 2.5, 1, culoareNivel(nivel(g)));
  const [i, j] = g.a.celula ?? [];
  if (i != null) {               // locul cel mai grav: o cruce mica
    const cx = px((j + .5) * CEL), cy = py((i + .5) * CEL);
    c.strokeStyle = '#04060c'; c.lineWidth = 4;
    c.beginPath(); c.moveTo(cx - 6, cy); c.lineTo(cx + 6, cy); c.moveTo(cx, cy - 6); c.lineTo(cx, cy + 6); c.stroke();
    c.strokeStyle = '#ffffff'; c.lineWidth = 1.5; c.stroke();
  }
}
$('plan').addEventListener('pointermove', e => {
  if (!dens || !harta.W) return;
  const k = harta.W / (gnx * CEL), x = (e.offsetX - harta.ML) / k, y = (e.offsetY - harta.MT) / k;
  const j = Math.floor(x / CEL), i = Math.floor(y / CEL);
  if (i < 0 || j < 0 || i >= gny || j >= gnx) return ascundeBula();
  const v = dens[i * gnx + j], p = pres?.[i * gnx + j], b = $('bula');
  b.replaceChildren(el('div', 't', `x ${ro(x, 1)} m · y ${ro(y, 1)} m`));
  const r1 = el('div'); r1.append(el('b', null, ro(v, 1)), ' oameni/m²');
  b.append(r1);
  if (Number.isFinite(p)) { const r2 = el('div'); r2.append(el('b', null, ro(p, 3)), ' 1/s² presiune'); b.append(r2); }
  arataBula(e);
});
const ascundeBula = () => { $('bula').style.display = 'none'; };
$('plan').addEventListener('pointerleave', ascundeBula);

// ------------------------------------------------------------------ cand nu e nicio alerta
function maxim(g, unde) {        // unde(i): doar celulele care conteaza
  let m = -Infinity;
  if (g) for (let i = 0; i < g.length; i++) if (g[i] > m && (!unde || unde(i))) m = g[i];
  return Number.isFinite(m) ? m : null;
}
function scrieGol() {
  $('golRho').textContent = ro(maxim(dens), 1);
  // ca in motor.nivel_risc: presiunea conteaza doar unde rho >= 4. Intr-o multime rara filmata de sus, varianta
  // vitezei e mare (oameni care merg in toate directiile), deci P iese mare fara sa insemne nimic.
  const p = pres && dens?.length === pres.length ? maxim(pres, i => dens[i] >= 4) : null;
  $('golP').textContent = p == null ? '–' : ro(p, 3);
  $('golPNota').textContent = p == null && dens ? 'nicăieri peste 4 oameni/m²' : '1/s², prag 0,02';
}

// ------------------------------------------------------------------ totul, la fiecare schimbare si o data pe secunda
function actualizeaza() {
  if (automat) { const [act, inch] = ordonate(); alesId = (act[0] ?? inch[0])?.id ?? null; }
  const g = grupuri.find(x => x.id === alesId);
  if (!g) alesId = null;
  $('gol').hidden = !!g;
  $('alerta').hidden = !g;
  scrieSus();
  scrieLista();
  if (!g) { desenatId = desenatA = null; scrieGol(); return; }
  if (g.id !== desenatId || g.a !== desenatA) {
    scrieDetalii(g);
    desenatId = g.id; desenatA = g.a;
  } else {
    scrieCand(g);
    $('eticheta').lastChild.textContent = `${NUME_NIVEL[nivel(g)]} · ${activ(g) ? 'activă' : 'încheiată'}`;
    actualizeazaAcum(g);
  }
}
$('automat').onclick = () => { automat = !automat; actualizeaza(); };
setInterval(actualizeaza, 1000);
setInterval(() => { if (hartaNoua) { hartaNoua = false; deseneazaHarta(); } }, 250);
new ResizeObserver(() => { deseneazaTrend(); hartaNoua = true; }).observe($('detalii'));

// ------------------------------------------------------------------ legatura cu serverul
const legatura = new Worker('/legatura.js');
legatura.onmessage = e => {
  const m = e.data;
  if (m.tip === 'grila') {
    ultimeDate = performance.now();
    if (m.canal === 'field' && m.grile.densitate) { dens = m.grile.densitate; gnx = m.antet.nx; gny = m.antet.ny; hartaNoua = true; }
    else if (m.canal === 'presiune' && m.grile.presiune) pres = m.grile.presiune;
    return;
  }
  if (m.tip !== 'json') return;
  if (m.canal === 'alerts') primesteAlerta(m.date, m.vechime);
  else if (m.canal === 'calib') { calib = m.date; scrieSus(); }
  else if (m.canal === 'reincarca') location.reload();          // alt clip: serverul a uitat si el alertele vechi
};
legatura.postMessage({ masoara: false, url: `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws?alerte=1` });
actualizeaza();
