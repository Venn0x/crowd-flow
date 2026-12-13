// Unde se pierde timpul intre server si ecran. Pornit doar cu ?masoara in adresa; tasta M ascunde panoul.
//
// Fiecare cadru JPEG vine cu momentele lui din server (citire, detectie, motor, JPEG, coada, vezi server3d.ETAPE);
// pagina adauga primirea, decodarea, desenarea si afisarea. Mesajele text (field, presiune, flow...) vin cu
// momentele lor in "m". Ceasul serverului se aliniaza cu al paginii prin ping-uri: conteaza ping-ul cu drumul
// cel mai scurt, ca la NTP, deci merge si cand pagina e pe alt calculator. Statisticile sunt pe ultimele 10 s.
//
// Din consola: masuratori.raport() da tot ca obiect, masuratori.csv() cadrele unul cate unul.

const ACTIV = new URLSearchParams(location.search).has('masoara');
const MAGIC = 0x314D4643;                    // "CFM1" citit little endian, pus de server3d.cu_momente
const CHEI = ['c0', 'c1', 'cd', 'c2', 'c3', 'c4', 'j0', 'j1', 'q0', 'q1'];   // server3d.ETAPE, intrarea si iesirea din coada
const FEREASTRA = 10000, PASTRAT = 20000;    // ms
const NETEZIRE_MS = 2 * 220;                 // fluid.js: doua filtre de 0,22 s unul dupa altul, intarzierea medie e suma lor
const acum = () => performance.now();

const pct = (v, p) => v.length ? v[Math.min(v.length - 1, Math.floor(p * v.length))] : NaN;
function stat(valori) {
  const v = valori.filter(Number.isFinite).sort((a, b) => a - b);
  return { n: v.length, p50: pct(v, .5), p95: pct(v, .95), max: v.length ? v[v.length - 1] : NaN };
}
const ms = x => !Number.isFinite(x) ? '–' : (x < 10 ? x.toFixed(1) : Math.round(x).toString()).replace('.', ',');
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

class CeasGPU {             // EXT_disjoint_timer_query_webgl2: cat lucreaza placa video, daca browserul il da
  constructor(gl) {
    this.gl = gl; this.ext = gl.getExtension('EXT_disjoint_timer_query_webgl2');
    this.libere = []; this.inZbor = []; this.q = null;
  }
  start() {
    if (!this.ext || this.q) return;
    this.q = this.libere.pop() ?? this.gl.createQuery();
    this.gl.beginQuery(this.ext.TIME_ELAPSED_EXT, this.q);
  }
  stop(nume) {
    if (!this.q) return;
    this.gl.endQuery(this.ext.TIME_ELAPSED_EXT);
    this.inZbor.push([this.q, nume]); this.q = null;
  }
  citeste(pune) {
    if (!this.ext) return;
    const gl = this.gl, rupt = gl.getParameter(this.ext.GPU_DISJOINT_EXT);
    while (this.inZbor.length) {
      const [q, nume] = this.inZbor[0];
      if (!gl.getQueryParameter(q, gl.QUERY_RESULT_AVAILABLE)) break;
      if (!rupt) pune(nume, gl.getQueryParameter(q, gl.QUERY_RESULT) / 1e6);
      this.inZbor.shift(); this.libere.push(q);
    }
  }
}

class Masuratori {
  constructor() {
    this.activ = true;
    this.ofset = null; this.rtt = Infinity; this.pinguri = [];   // ofset: ceasul serverului (ms) minus performance.now()
    this.cadre = []; this.texte = []; this.bucle = []; this.server = []; this.lungi = []; this.gpuTimp = {};
    this.asteapta = null;          // cadrul pus in textura, inca nedesenat
    this.deAfisat = [];            // desenate; ajung pe ecran la urmatorul rAF
    this.ceasuri = new Map();      // renderer -> CeasGPU
    this.b = null; this.ultimT = 0;
    try {
      new PerformanceObserver(l => { for (const e of l.getEntries()) this.lungi.push([e.startTime, e.duration]); })
        .observe({ type: 'longtask', buffered: true });
    } catch { }
    addEventListener('keydown', e => { if (e.key === 'm' || e.key === 'M') this.panou.hidden = !this.panou.hidden; });
    this.facePanou();
    setInterval(() => this.scriePanou(), 500);
    window.masuratori = this;
  }

  // ------------------------------------------------------------ ceasul
  url(u) { return u + (u.includes('?') ? '&' : '?') + 'masoara=1'; }
  conectat(s) {
    clearInterval(this.ping);
    const trimite = () => { if (s.readyState === 1) s.send(JSON.stringify({ ping: acum() })); };
    s.addEventListener('open', trimite);
    this.ping = setInterval(trimite, 1000);
  }
  control(canal, d) {
    if (canal === '_pong') {
      const ta = acum();
      this.pinguri.push([ta - d.tb, d.ts * 1000 - (d.tb + ta) / 2]);
      if (this.pinguri.length > 30) this.pinguri.shift();
      [this.rtt, this.ofset] = this.pinguri.reduce((a, b) => b[0] < a[0] ? b : a);
    } else if (canal === '_server') this.server.push([acum(), d]);
  }
  srv(x) { return x && this.ofset !== null ? x * 1000 - this.ofset : NaN; }   // momentul serverului, pe ceasul paginii

  // ------------------------------------------------------------ mesajele
  text(canal, lungime, m, r0, p1, h1) {
    const r = { canal, oct: lungime, r0, p1, h1 };
    if (m) { CHEI.forEach((k, i) => { if (m[i]) r[k] = m[i]; }); r.n = m[CHEI.length]; }
    this.texte.push(r);
  }
  cadru(buf, r0) {
    const dv = new DataView(buf), t = dv.getFloat64(0, true);
    if (buf.byteLength < 16 || dv.getUint32(8, true) !== MAGIC) return { t, start: 8, rec: null };
    const n = dv.getUint32(12, true), rec = { t, r0, oct: buf.byteLength };
    for (let i = 0; i < n; i++) {
      const v = dv.getFloat64(16 + 8 * i, true);
      if (i < CHEI.length) { if (v) rec[CHEI[i]] = v; } else if (i === CHEI.length) rec.n = v;
    }
    this.cadre.push(rec);
    return { t, start: 16 + 8 * n, rec };
  }
  decodat(rec, d0) { if (rec) { rec.d0 = d0; rec.d1 = acum(); } }
  aruncat(rec) { if (rec) rec.soarta = 'aruncat'; }                // decodat dupa unul mai nou
  pus(rec) {                                                        // in textura; se incarca la urmatorul render
    if (this.asteapta) this.asteapta.soarta = 'inlocuit';           // a venit altul inainte sa fie desenat
    this.asteapta = rec;
  }
  desenat(g0) {
    const r = this.asteapta;
    if (!r) return;
    Object.assign(r, { g0, g1: acum(), soarta: 'desenat' });
    this.deAfisat.push(r); this.asteapta = null;
  }

  // ------------------------------------------------------------ bucla de desenare
  bucla(t) {
    const x = acum();
    if (this.b) this.bucle.push(this.b);
    for (const r of this.deAfisat) r.p = x;                          // aproximativ momentul in care se vede
    this.deAfisat.length = 0;
    this.b = { t0: x, dt: this.ultimT ? t - this.ultimT : NaN, parti: {}, sfarsit: x };
    this.ultimT = t; this.semn = x;
    for (const c of this.ceasuri.values()) c.citeste((n, v) => (this.gpuTimp[n] ??= []).push([x, v]));
  }
  parte(nume) {
    if (!this.b) return;
    const x = acum();
    this.b.parti[nume] = (this.b.parti[nume] ?? 0) + x - this.semn;
    this.semn = this.b.sfarsit = x;
  }
  gpu(renderer, nume) {               // de doua ori: inainte de render (fara nume) si dupa (cu nume)
    let c = this.ceasuri.get(renderer);
    if (!c) this.ceasuri.set(renderer, c = new CeasGPU(renderer.getContext()));
    nume ? c.stop(nume) : c.start();
  }

  // ------------------------------------------------------------ socoteala
  etapeCadru() {
    const d = (a, b) => (b - a) * 1000, s = x => this.srv(x);
    const avans = r => d(r.c4, r.q0), total = r => r.p - s(r.c0);
    return [  // [grup, nume, functie, doar pentru cadrele desenate]
      ['server', 'Citire cadru din video', r => d(r.c0, r.c1)],
      ['server', 'Detecție + viteze', r => d(r.c1, r.cd)],
      ['server', 'Motor: ρ, P, alerte', r => d(r.cd, r.c2)],
      ['server', 'Encodare JPEG', r => d(r.c2 ?? r.c1, r.c3)],
      ['server', 'Fir → bucla asyncio', r => d(r.c3, r.c4)],
      ['intentionat', 'Avans: imaginea ținută după date', avans],
      ['coada', 'Coada serverului', r => d(r.q0, r.q1)],
      ['transport', 'Transport + coada paginii', r => r.r0 - s(r.q1)],
      ['pagina', 'Decodare JPEG', r => r.d1 - r.d0],
      ['pagina', 'Așteptare până la desenare', r => r.g0 - r.d1, true],
      ['pagina', 'Desenare (textură + render)', r => r.g1 - r.g0, true],
      ['pagina', 'Până pe ecran (aprox.)', r => r.p - r.g1, true],
      ['total', 'TOTAL citire → ecran', total, true],
      ['total', 'TOTAL fără avans', r => total(r) - avans(r), true],
    ];
  }
  etapeText() {
    const d = (a, b) => (b - a) * 1000, s = x => this.srv(x);
    return [
      ['server', 'Motor gata → json.dumps', r => d(r.c2, r.j0)],
      ['server', 'json.dumps', r => d(r.j0, r.j1)],
      ['coada', 'Coada serverului', r => d(r.q0, r.q1)],
      ['transport', 'Transport + coada paginii', r => r.r0 - s(r.q1)],
      ['pagina', 'JSON.parse', r => r.p1 - r.r0],
      ['pagina', 'Prelucrare (pune, bălți)', r => r.h1 - r.p1],
      ['total', 'TOTAL citire → date în pagină', r => r.h1 - s(r.c0)],
    ];
  }
  taie(t) {
    const viu = x => x >= t - PASTRAT;
    this.cadre = this.cadre.filter(r => viu(r.r0));
    this.texte = this.texte.filter(r => viu(r.r0));
    this.bucle = this.bucle.filter(b => viu(b.t0));
    this.server = this.server.filter(([x]) => viu(x));
    this.lungi = this.lungi.filter(([x]) => viu(x));
    for (const k in this.gpuTimp) this.gpuTimp[k] = this.gpuTimp[k].filter(([x]) => viu(x));
  }
  raport() {
    const t = acum(), noi = x => x >= t - FEREASTRA, sec = FEREASTRA / 1000;
    const cadre = this.cadre.filter(r => noi(r.r0)), desenate = cadre.filter(r => r.soarta === 'desenat' && r.p);
    const texte = this.texte.filter(r => noi(r.r0)), cuMomente = texte.filter(r => r.q0);
    const bucle = this.bucle.filter(b => noi(b.t0)), server = this.server.filter(([x]) => noi(x)).map(([, d]) => d);
    const etape = (lista, toate, doarDesenate) => lista.map(([grup, nume, f, desen]) =>
      ({ grup, nume, ...stat((desen ? doarDesenate : toate).map(f)) }));

    const canale = {};
    for (const r of texte) {
      const c = canale[r.canal] ??= { n: 0, oct: 0, parse: [] };
      c.n++; c.oct += r.oct; c.parse.push(r.p1 - r.r0);
    }
    for (const k in canale) {
      const c = canale[k];
      canale[k] = { pe_s: c.n / sec, kb_s: c.oct / 1024 / sec, parse_ms: stat(c.parse) };
    }
    const parti = {};
    for (const b of bucle) for (const k in b.parti) (parti[k] ??= []).push(b.parti[k]);
    for (const k in parti) parti[k] = stat(parti[k]);
    const gpu = {};
    for (const k in this.gpuTimp) gpu[k] = stat(this.gpuTimp[k].filter(([x]) => noi(x)).map(([, v]) => v));
    const dt = stat(bucle.map(b => b.dt)), lungi = this.lungi.filter(([x]) => noi(x));
    const suma = (k) => server.reduce((s, d) => s + (d[k] ?? 0), 0);

    const R = {
      ceas: { ping_ms: this.rtt, server_minus_pagina_ms: this.ofset === null ? null : this.ofset - performance.timeOrigin },
      cadre: {
        primite_s: cadre.length / sec, desenate_s: desenate.length / sec,
        inlocuite_nedesenate: cadre.filter(r => r.soarta === 'inlocuit').length,
        aruncate_dupa_decodare: cadre.filter(r => r.soarta === 'aruncat').length,
        mb_s: cadre.reduce((s, r) => s + r.oct, 0) / 1e6 / sec,
        kb_pe_cadru: cadre.length ? cadre.reduce((s, r) => s + r.oct, 0) / 1024 / cadre.length : NaN,
        etape: etape(this.etapeCadru(), cadre, desenate),
      },
      texte: { etape: etape(this.etapeText(), cuMomente, cuMomente), canale },
      bucla: {
        fps: 1000 / dt.p50, interval_ms: dt, cpu_ms: stat(bucle.map(b => b.sfarsit - b.t0)), parti, gpu_ms: gpu,
        gpu_disponibil: [...this.ceasuri.values()].some(c => c.ext),
        sarcini_lungi: { nr: lungi.length, ms_pe_s: lungi.reduce((s, [, d]) => s + d, 0) / sec },
      },
      server: server.length ? {
        coada_max: Math.max(...server.map(d => d.coada_max)), aruncate: suma('aruncate'),
        mesaje_s: suma('mesaje') / server.length, cadre_s: suma('cadre') / server.length, kb_s: suma('kb') / server.length,
        trimitere_ms_p50: stat(server.map(d => d.trimitere_ms[0])).p50, trimitere_ms_max: Math.max(...server.map(d => d.trimitere_ms[1])),
        bucla_asyncio_ms_max: Math.max(...server.map(d => d.bucla_ms)),
      } : null,
    };
    R.intentionat = { avans_ms: R.cadre.etape.find(e => e.grup === 'intentionat').p50, netezire_campuri_ms: NETEZIRE_MS };
    R.verdict = this.verdict(R);
    return R;
  }
  verdict(R) {
    const v = [], et = R.cadre.etape.filter(e => !['total', 'intentionat'].includes(e.grup) && e.n);
    const sus = [...et].sort((a, b) => b.p50 - a.p50).slice(0, 3);
    if (sus.length) v.push('Cel mai mult la imagine (p50): ' + sus.map(e => `${e.nume} ${ms(e.p50)} ms`).join(' · '));
    const b = R.bucla;
    if (b.fps < 50) {
      const g = Object.values(b.gpu_ms).reduce((s, x) => s + (x.p50 || 0), 0);
      v.push(`Randarea ține ${Math.round(b.fps)} fps (cadru la ${ms(b.interval_ms.p50)} ms): CPU ${ms(b.cpu_ms.p50)} ms` +
        (b.gpu_disponibil ? `, GPU ${ms(g)} ms` : ', GPU nemăsurabil aici') + '.');
    }
    if (R.server && (R.server.coada_max > 5 || R.server.aruncate))
      v.push(`Coada serverului se umple (max ${R.server.coada_max} din 60, aruncate ${R.server.aruncate} în 10 s): pagina citește mai încet decât trimite serverul.`);
    if (b.sarcini_lungi.ms_pe_s > 100) v.push(`Firul paginii e blocat ${Math.round(b.sarcini_lungi.ms_pe_s)} ms pe secundă (sarcini peste 50 ms).`);
    if (R.cadre.inlocuite_nedesenate) v.push(`${R.cadre.inlocuite_nedesenate} cadre decodate și înlocuite înainte să fie desenate (în 10 s): muncă degeaba.`);
    v.push(`Întârziere pusă intenționat: imaginea ${ms(R.intentionat.avans_ms)} ms după date, câmpurile netezite ~${NETEZIRE_MS} ms.`);
    return v;
  }
  csv() {
    const et = this.etapeCadru(), cap = ['t_clip', 'soarta', 'kb', ...et.map(e => e[1])];
    const rand = r => [r.t.toFixed(3), r.soarta ?? '', (r.oct / 1024).toFixed(0), ...et.map(e => { const x = e[2](r); return Number.isFinite(x) ? x.toFixed(2) : ''; })];
    return [cap, ...this.cadre.map(rand)].map(l => l.map(x => `"${String(x).replace(/"/g, '""')}"`).join(',')).join('\n');
  }

  // ------------------------------------------------------------ panoul
  facePanou() {
    const st = document.createElement('style');
    st.textContent = `#masuratori{position:fixed;right:12px;bottom:12px;z-index:20;width:470px;max-height:calc(100vh - 24px);overflow:auto;
      background:#070b16ee;border:1px solid #2a3756;border-radius:10px;padding:12px 14px;font:12px/1.4 Consolas,ui-monospace,monospace;color:#c6cee2;pointer-events:auto}
      #masuratori h3{margin:10px 0 4px;font:600 12px "Segoe UI",sans-serif;color:#fff;text-transform:uppercase;letter-spacing:.04em}
      #masuratori table{width:100%;border-collapse:collapse}#masuratori td{padding:1px 0}#masuratori td+td{text-align:right;width:52px}
      #masuratori .server td:first-child{color:#8fb0ff}#masuratori .coada td:first-child,#masuratori .transport td:first-child{color:#ffb13d}
      #masuratori .pagina td:first-child{color:#7fe0b0}#masuratori .intentionat td{color:#7b86a3}#masuratori .total td{color:#fff;font-weight:600;border-top:1px solid #2a3756}
      #masuratori .v{color:#fff;margin:2px 0}#masuratori button{font:inherit;color:#c6cee2;background:#0d1424;border:1px solid #2a3756;border-radius:6px;padding:3px 9px;cursor:pointer;margin-right:6px}
      #masuratori .slab{color:#7b86a3}`;
    document.head.append(st);
    this.panou = document.createElement('div'); this.panou.id = 'masuratori';
    this.continut = document.createElement('div');
    const copiaza = document.createElement('button'), csv = document.createElement('button');
    copiaza.textContent = 'Copiază raportul'; csv.textContent = 'Descarcă CSV';
    copiaza.onclick = () => navigator.clipboard.writeText(JSON.stringify(this.raport(), null, 1));
    csv.onclick = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([this.csv()], { type: 'text/csv' }));
      a.download = `masuratori-${new Date().toISOString().slice(11, 19).replace(/:/g, '')}.csv`; a.click();
    };
    this.panou.append(this.continut, copiaza, csv);
    document.body.append(this.panou);
  }
  scriePanou() {
    this.taie(acum());
    if (this.panou.hidden) return;
    const R = this.raport(), b = R.bucla, c = R.cadre, s = R.server;
    const tabel = etape => '<table>' + etape.map(e =>
      `<tr class="${e.grup}"><td>${esc(e.nume)}</td><td>${ms(e.p50)}</td><td>${ms(e.p95)}</td><td>${ms(e.max)}</td></tr>`).join('') + '</table>';
    const cap = t => `<h3>${t}</h3><table><tr class="slab"><td>ms, ultimele 10 s</td><td>p50</td><td>p95</td><td>max</td></tr></table>`;
    const parti = Object.entries(b.parti).map(([k, x]) => ({ grup: 'pagina', nume: k, ...x }))
      .concat(Object.entries(b.gpu_ms).map(([k, x]) => ({ grup: 'server', nume: 'GPU: ' + k, ...x })));
    const canale = Object.entries(R.texte.canale).map(([k, x]) =>
      `${esc(k)} ${x.pe_s.toFixed(1)}/s ${Math.round(x.kb_s)} kB/s parse ${ms(x.parse_ms.p95)} ms`).join('<br>');
    this.continut.innerHTML =
      R.verdict.map(x => `<div class="v">• ${esc(x)}</div>`).join('') +
      `<div class="slab">ceas: ping ${ms(R.ceas.ping_ms)} ms, server − pagină ${ms(R.ceas.server_minus_pagina_ms)} ms</div>` +
      cap('Imaginea (cadre JPEG)') +
      `<div>primite ${c.primite_s.toFixed(1)}/s · desenate ${c.desenate_s.toFixed(1)}/s · ${c.mb_s.toFixed(1)} MB/s · ${Math.round(c.kb_pe_cadru)} kB/cadru</div>` +
      tabel(c.etape) +
      cap('Datele (mesaje text)') + tabel(R.texte.etape) + `<div class="slab">${canale}</div>` +
      cap(`Desenarea: ${Math.round(b.fps)} fps`) +
      tabel([{ grup: 'total', nume: 'Interval între cadre', ...b.interval_ms }, { grup: 'pagina', nume: 'CPU pe cadru', ...b.cpu_ms }, ...parti]) +
      `<div class="slab">sarcini lungi: ${b.sarcini_lungi.nr} în 10 s, ${Math.round(b.sarcini_lungi.ms_pe_s)} ms/s` +
      (b.gpu_disponibil ? '' : ' · GPU: browserul nu dă timpul plăcii') + '</div>' +
      (s ? `<h3>Serverul</h3><div>coada max ${s.coada_max}/60 · aruncate ${s.aruncate} · ${s.mesaje_s.toFixed(0)} mesaje/s · ${Math.round(s.kb_s)} kB/s<br>` +
        `trimitere p50 ${ms(s.trimitere_ms_p50)} ms, max ${ms(s.trimitere_ms_max)} ms · bucla asyncio întârziată max ${ms(s.bucla_asyncio_ms_max)} ms</div>` : '');
  }
}

const NIMIC = {
  activ: false, url: u => u, conectat() { }, control() { }, text() { },
  cadru: buf => ({ t: new DataView(buf).getFloat64(0, true), start: 8, rec: null }),
  decodat() { }, aruncat() { }, pus() { }, desenat() { }, bucla() { }, parte() { }, gpu() { },
};
export const M = ACTIV ? new Masuratori() : NIMIC;
