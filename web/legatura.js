// Legatura cu serverul, pe un fir separat de desenare: WebSocket-ul, JSON.parse, decodarea JPEG-urilor si a grilelor.
// Firul paginii primeste lucruri gata de folosit (ImageBitmap, Float32Array) si le aplica la urmatorul cadru desenat,
// deci un cadru greu de desenat nu mai tine mesajele pe loc si nici invers.
//
// Cadrele: se decodeaza unul singur odata. Daca vin mai multe intre timp, se decodeaza doar ultimul.
// Grilele vin binar ("GRIL", vezi server3d.grile) sau JSON (varianta pe Redis); pleaca la pagina ca Float32Array cu NaN.
//
// Spre pagina: {tip: 'json'|'grila'|'cadru'|'pong'|'sarit', ...}. Momentele (?masoara) sunt ms de la 1970.
// La "points", lista de perechi devine d.xy = Float32Array [x0, y0, x1, y1, ...].

const ep = () => performance.timeOrigin + performance.now();
const TIPURI = { u8: [Uint8Array, 255], u16: [Uint16Array, 65535], i16: [Int16Array, -32768] };
const GRILE_JSON = { field: ['densitate', 'rho'], presiune: ['presiune', 'risc'], flow: ['vx', 'vy'] };
const text = new TextDecoder();
let url, masoara, s, ping, decodez = false, urmator = null;

onmessage = e => { ({ url, masoara } = e.data); conecteaza(); };

function conecteaza() {
  s = new WebSocket(url);
  s.binaryType = 'arraybuffer';
  s.onmessage = e => { try { primit(e.data, ep()); } catch (err) { console.error('mesaj stricat', err); } };
  s.onclose = () => setTimeout(conecteaza, 1000);
  if (masoara) {
    const trimite = () => { if (s.readyState === 1) s.send(JSON.stringify({ ping: ep() })); };
    s.onopen = trimite;
    clearInterval(ping); ping = setInterval(trimite, 1000);
  }
}

function primit(x, r0) {
  if (typeof x === 'string') {
    const m = JSON.parse(x), p1 = ep();
    if (m.canal === '_pong') return postMessage({ tip: 'pong', ...m.date, ta: r0 });
    const mom = m.m ? { v: m.m, r0, p1, oct: x.length } : null;
    if (GRILE_JSON[m.canal]) return dinJson(m.canal, m.date, mom);
    if (m.canal === 'points') return puncte(m.date, mom);
    return postMessage({ tip: 'json', canal: m.canal, date: m.date, mom, vechime: m.vechime });   // vechime: alertele reluate la /ws?alerte
  }
  const dv = new DataView(x), tip = String.fromCharCode(...new Uint8Array(x, 0, 4)), n = dv.getUint32(4, true);
  const mom = n ? { v: Array.from({ length: n }, (_, i) => dv.getFloat64(16 + 8 * i, true)), r0, oct: x.byteLength } : null;
  const start = 16 + 8 * n;
  if (tip === 'JPEG') cadru(x, start, dv.getFloat64(8, true), mom);
  else if (tip === 'GRIL') grila(x, start, mom);
}

// ------------------------------------------------------------------ cadrele
function cadru(buf, start, t, mom) {
  if (urmator && masoara) postMessage({ tip: 'sarit', mom: urmator.mom });      // nici nu s-a decodat: nu e munca pierduta
  urmator = { buf, start, t, mom };
  if (!decodez) decodeaza();
}
async function decodeaza() {
  decodez = true;
  while (urmator) {
    const c = urmator; urmator = null;
    const d0 = ep();
    try {
      // rasturnat, pentru textura; decupajele il intorc
      const bmp = await createImageBitmap(new Blob([new Uint8Array(c.buf, c.start)], { type: 'image/jpeg' }), { imageOrientation: 'flipY' });
      if (c.mom) Object.assign(c.mom, { d0, d1: ep() });
      postMessage({ tip: 'cadru', t: c.t, bmp, mom: c.mom }, [bmp]);
    } catch (err) { console.error('JPEG stricat', err); }
  }
  decodez = false;
}

// ------------------------------------------------------------------ grilele
function grila(buf, start, mom) {
  const L = new DataView(buf).getUint32(start, true);
  const a = JSON.parse(text.decode(new Uint8Array(buf, start + 4, L)));
  const n = a.ny * a.nx, grile = {};
  let o = start + 4 + L;
  for (const [nume, tip, pas] of a.grile) {
    const [T, lipsa] = TIPURI[tip], q = new T(buf, o, n), f = new Float32Array(n);
    for (let i = 0; i < n; i++) f[i] = q[i] === lipsa ? NaN : q[i] * pas;
    grile[nume] = f;
    o += Math.ceil(n * T.BYTES_PER_ELEMENT / 4) * 4;
  }
  delete a.grile;
  trimiteGrila(a.canal, a, grile, mom);
}
function dinJson(canal, d, mom) {      // {densitate: [[...]]} -> Float32Array, null -> NaN
  const nume = GRILE_JSON[canal].filter(k => Array.isArray(d[k]) && d[k].length);
  if (!nume.length) return postMessage({ tip: 'json', canal, date: d, mom });
  const ny = d[nume[0]].length, nx = d[nume[0]][0].length, grile = {}, antet = { ...d, ny, nx };
  for (const k of nume) {
    const f = new Float32Array(ny * nx);
    let o = 0;
    for (const rand of d[k]) for (const v of rand) f[o++] = v ?? NaN;
    grile[k === 'rho' ? 'densitate' : k] = f;
    delete antet[k];
  }
  trimiteGrila(canal, antet, grile, mom);
}
// Simularea are ~2400 de oameni: ca lista de perechi, copierea spre pagina ar face 2400 de obiecte pe firul paginii.
// Pleaca ca un singur Float32Array [x0, y0, x1, y1, ...], mutat, nu copiat.
function puncte(d, mom) {
  const p = d.points ?? d.pts ?? [], xy = new Float32Array(2 * p.length);
  for (let i = 0; i < p.length; i++) { xy[2 * i] = p[i][0]; xy[2 * i + 1] = p[i][1]; }
  delete d.points; delete d.pts; d.xy = xy;
  if (mom) mom.p1 = ep();
  postMessage({ tip: 'json', canal: 'points', date: d, mom }, [xy.buffer]);
}
function trimiteGrila(canal, antet, grile, mom) {
  if (mom) mom.p1 = ep();
  postMessage({ tip: 'grila', canal, antet, grile, mom }, Object.values(grile).map(g => g.buffer));
}
