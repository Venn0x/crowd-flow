// Multimea ca lichid. Nivelul e constant: densitatea se vede in cat de stranse sunt
// capetele si plasa si cat de opac e lichidul. Culoarea = presiunea, curgerea = vitezele din "flow".
// Valurile mici sunt decor: ecuatia undelor, in care fiecare cap care se misca impinge lichidul.
// Se agita mai tare unde oamenii se misca mai tare, dar cifrele vin doar din motor.py.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { M as MS } from './masoara.js';     // ?masoara: timpul fiecarei etape, de la server pana pe ecran

const $ = id => document.getElementById(id);
const CULORI = ['#0b3fb8', '#12a5d8', '#8a5cf0', '#ff4f7a', '#ffb13d'];   // la P = 0, 0.02, 0.04, 0.1, 0.2
const RISC = { 1: ['Info', '#ffd166'], 2: ['Atenție', '#ff9a4d'], 3: ['Critic', '#ff5d6c'] };
const NIVEL = { info: 1, atentie: 2, critic: 3 };
const NIVEL_LICHID = 0.7; // m, acelasi peste tot
const RHO0 = 0.4;        // sub atat nu mai e lichid
const MARGINE = 2;       // m de plasa in jurul gridului
const UNGHI = location.pathname.startsWith('/unghi');  // doar fluidul, din unghiul camerei: panoul 3D din ecranul lui Rares
const CLIP = location.pathname.startsWith('/clip');   // stanga clipul, dreapta fluidul din acelasi unghi
const ro = (x, z) => x.toFixed(z).replace('.', ',');

$('legenda').querySelector('i').style.background = `linear-gradient(90deg,${CULORI})`;
if (new URLSearchParams(location.search).has('curat') || UNGHI) document.body.classList.add('curat');

// ------------------------------------------------------------------ scena
// Calitatea se adapteaza: cand un cadru dureaza peste ~24 ms, coboram o treapta (intai mai putine varfuri in
// suprafata lichidului, apoi mai putini pixeli), iar cand e loc, urcam la loc.
// ?varfuri=50000&rezolutie=0.7 o fixeaza (rezolutia e fractiune din pixelii ecranului).
const PARAM = new URLSearchParams(location.search);
const TREPTE = [[200000, 1], [100000, 1], [50000, 1], [50000, .85], [25000, .85], [25000, .7], [25000, .55]];
const DPR = Math.min(devicePixelRatio, 2), FIX = PARAM.has('rezolutie') || PARAM.has('varfuri');
let treapta = 0, [varfuri, scara] = TREPTE[0];
if (FIX) {
  varfuri = Math.min(Math.max(+PARAM.get('varfuri') || varfuri, 5000), 400000);
  scara = Math.min(Math.max(+PARAM.get('rezolutie') || scara, 0.25), 1);
}
const render = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });
render.setPixelRatio(DPR * scara);
MS.calitate(varfuri, scara);
render.toneMapping = THREE.NeutralToneMapping;
document.body.prepend(render.domElement);
const scena = new THREE.Scene();
scena.background = new THREE.Color('#04060c');
const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 200);
camera.position.set(-19, 25, -35);
const orbita = new OrbitControls(camera, render.domElement);
Object.assign(orbita, { enableDamping: true, dampingFactor: 0.05, autoRotate: true, autoRotateSpeed: 0.35,
  maxPolarAngle: 1.45, minDistance: 6, maxDistance: 80 });
orbita.target.set(0, 0, -2.5);
let atins = -1e9;
orbita.addEventListener('start', () => { atins = performance.now(); });

const tinta = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
const compozitor = new EffectComposer(render, tinta);
compozitor.addPass(new RenderPass(scena, camera));
const stralucire = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.32, 0.7, 0.9);
compozitor.addPass(stralucire);
compozitor.addPass(new OutputPass());
let calib = null, stanga = null, cutie = { x: 0, y: 0, w: innerWidth, h: innerHeight };
function marimeClip() {
  if (UNGHI) {                       // incape in fereastra, cu proportiile clipului
    const h = Math.min(innerHeight, innerWidth * calib.inaltime / calib.latime), w = h * calib.latime / calib.inaltime;
    cutie = { x: (innerWidth - w) / 2, y: (innerHeight - h) / 2, w, h };
    render.setSize(w, h);
    Object.assign(render.domElement.style, { position: 'fixed', left: cutie.x + 'px', top: cutie.y + 'px' });
    compozitor.setPixelRatio(render.getPixelRatio());
    compozitor.setSize(w, h);
    return;
  }
  const raport = calib.latime / calib.inaltime, mobil = innerWidth < 800;
  document.body.classList.toggle('mobil', mobil);
  if (mobil) {                       // telefon: filmarea, sub ea fluidul, apoi planul; pagina se deruleaza
    const x = 8, w = Math.min(document.documentElement.clientWidth, innerWidth, screen.width) - 2 * x, h = w / raport, sus = $('clipuri').offsetHeight + 40, jos = sus + h + 36;
    cutie = { x, y: jos, w, h };
    for (const [r, y, e] of [[stanga.render, sus, 'et1'], [render, jos, 'et2']]) {
      r.setSize(w, h);
      Object.assign(r.domElement.style, { left: x + 'px', top: y + 'px' });
      Object.assign($(e).style, { left: x + 2 + 'px', top: y - 26 + 'px' });
    }
    Object.assign(stanga.strat.style, { left: x + 'px', top: sus + 'px', width: w + 'px', height: h + 'px' });
    $('fasii').style.left = x + 'px'; $('fasii').style.width = w + 'px';
    document.body.style.setProperty('--sus', sus + 'px');
    document.body.style.setProperty('--jos', jos + h + 'px');
    compozitor.setPixelRatio(render.getPixelRatio());
    compozitor.setSize(w, h);
    return;
  }
  // antetul poate trece pe doua randuri: filmarile incep mereu sub el
  const g = 16, sus = calib.clipuri ? Math.max(92, $('clipuri').offsetHeight + 12 + 38) : 44;
  document.body.style.setProperty('--sus', sus + 'px');
  let w = (innerWidth - 3 * g) / 2, h = w / raport;
  const loc = calib.sim ? 350 : calib.clipuri ? 270 : 170;   // la simulare, sub grafic stau si alertele
  if (h > innerHeight - sus - loc) { h = innerHeight - sus - loc; w = h * raport; }
  const x0 = (innerWidth - 2 * w - g) / 2;
  cutie = { x: x0 + w + g, y: sus, w, h };
  for (const [r, x, e] of [[stanga.render, x0, 'et1'], [render, cutie.x, 'et2']]) {
    r.setSize(w, h);
    Object.assign(r.domElement.style, { left: x + 'px', top: sus + 'px' });
    Object.assign($(e).style, { left: x + 2 + 'px', top: sus - 32 + 'px' });
  }
  Object.assign(stanga.strat.style, { left: x0 + 'px', top: sus + 'px', width: w + 'px', height: h + 'px' });
  $('fasii').style.left = x0 + 'px'; $('fasii').style.width = 2 * w + g + 'px';
  document.body.style.setProperty('--jos', sus + h + 'px');
  compozitor.setPixelRatio(render.getPixelRatio());
  compozitor.setSize(w, h);
}
function marime() {
  if (calib) return marimeClip();
  cutie = { x: 0, y: 0, w: innerWidth, h: innerHeight };
  camera.aspect = innerWidth / innerHeight;
  // pe ecran ingust camera se departeaza ca sa incapa toata multimea
  camera.fov = camera.aspect > 1.3 ? 36 : 52;
  camera.updateProjectionMatrix();
  render.setSize(innerWidth, innerHeight);
  compozitor.setPixelRatio(render.getPixelRatio());
  compozitor.setSize(innerWidth, innerHeight);
}
addEventListener('resize', marime);
new ResizeObserver(() => { if (calib && stanga) marimeClip(); }).observe($('clipuri'));   // cifrele si butoanele schimba inaltimea antetului
marime();
let mediu = 16.7, lucru = 0, lucruMediu = 0, schimbat = 0, plafon = -1, plafonT = 0;   // plafon: treapta la care nu a tinut pasul
function adapteaza(t, dt) {
  if (FIX || !(dt > 0) || dt > 250) return;                  // tab ascuns sau pauza: nu conteaza
  mediu += (dt - mediu) * 0.05;
  lucruMediu += (lucru - lucruMediu) * 0.05;                 // cat lucreaza JS-ul pe cadru
  if (t - schimbat < 1500) return;
  if (t - plafonT > 30000) plafon = -1;                      // dupa 30 s mai incercam o data treapta de sus
  // Cand JS-ul ia aproape tot cadrul, placa video nu e problema: mai putini pixeli nu ar ajuta, doar ar strica imaginea.
  const cpu = lucruMediu > 0.6 * mediu;
  let k = treapta;
  if (mediu > 24 && !cpu && treapta < TREPTE.length - 1) { plafon = treapta; plafonT = t; k++; }
  else if ((mediu < 18 || cpu) && treapta > 0 && treapta - 1 > plafon && t - schimbat > 4000) k--;
  if (k === treapta) return;
  const v = varfuri;
  treapta = k; [varfuri, scara] = TREPTE[k]; schimbat = t; mediu = 20;
  if (varfuri !== v && nx) faSuprafata();
  render.setPixelRatio(DPR * scara); stanga?.render.setPixelRatio(DPR * scara); marime();
  MS.calitate(varfuri, scara);
}

// ------------------------------------------------------------------ shadere
const uniforme = {
  cumulat: { value: null }, unde: { value: null }, dimU: { value: new THREE.Vector2(1, 1) },
  camp: { value: null }, dim: { value: new THREE.Vector2(1, 1) }, timp: { value: 0 },
  plasa: { value: 0 }, rar: { value: 0 }, rampa: { value: CULORI.map(c => new THREE.Color(c)) },
};
const COMUN = /* glsl */`
  uniform sampler2D unde;      // valurile, celule de 0,15 m, cu marginea inclusa
  uniform vec2 dimU;
  uniform sampler2D cumulat;
  uniform sampler2D camp;      // rho, presiune, vx, vy pe celule de 0,5 m
  uniform vec2 dim;            // celule
  uniform float timp;
  uniform vec3 rampa[5];
  uniform float rar;           // 1 = multime rara filmata de sus: culoarea intra de la primii oameni
  const float NIV = ${NIVEL_LICHID.toFixed(3)}, RHO0 = ${RHO0.toFixed(3)}, MARGINE = ${MARGINE.toFixed(1)};

  vec4 celula(ivec2 i) {
    if (i.x < 0 || i.y < 0 || i.x >= int(dim.x) || i.y >= int(dim.y)) return vec4(0.);
    return texelFetch(camp, i, 0);
  }
  // B-spline cubic: suprafata neteda si la derivata a doua, deci fara muchii in reflexii
  void citeste(vec2 m, out vec4 v, out vec2 gradRho) {
    vec2 p = m / .5 - .5, f = fract(p); ivec2 b = ivec2(floor(p));
    vec2 w[4], d[4], g = 1. - f;
    w[0] = g*g*g/6.; w[1] = (3.*f*f*f - 6.*f*f + 4.)/6.; w[2] = (3.*g*g*g - 6.*g*g + 4.)/6.; w[3] = f*f*f/6.;
    d[0] = -g*g*.5; d[1] = (3.*f*f - 4.*f)*.5; d[2] = -(3.*g*g - 4.*g)*.5; d[3] = f*f*.5;
    v = vec4(0.); gradRho = vec2(0.);
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
      vec4 c = celula(b + ivec2(i-1, j-1));
      v += c * w[i].x * w[j].y;
      gradRho += c.x * vec2(d[i].x * w[j].y, w[i].x * d[j].y);
    }
    gradRho /= .5;
  }
  vec3 val(vec2 m) {           // inaltimea valului si panta ei, tot cu B-spline
    vec2 p = (m + MARGINE) / .15 - .5, f = fract(p); ivec2 b = ivec2(floor(p)), lim = ivec2(dimU) - 1;
    vec2 w[4], d[4], g = 1. - f;
    w[0] = g*g*g/6.; w[1] = (3.*f*f*f - 6.*f*f + 4.)/6.; w[2] = (3.*g*g*g - 6.*g*g + 4.)/6.; w[3] = f*f*f/6.;
    d[0] = -g*g*.5; d[1] = (3.*f*f - 4.*f)*.5; d[2] = -(3.*g*g - 4.*g)*.5; d[3] = f*f*.5;
    vec3 r = vec3(0.);
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
      float c = texelFetch(unde, clamp(b + ivec2(i-1, j-1), ivec2(0), lim), 0).r;
      r += c * vec3(w[i].x * w[j].y, d[i].x * w[j].y / .15, w[i].x * d[j].y / .15);
    }
    return r;
  }
  // nivel constant, cu marginea rotunda ca la o picatura
  float margine(float rho) { return 1. - clamp((rho - RHO0) / .7, 0., 1.); }
  float inaltime(float rho) { float s = margine(rho); return NIV * sqrt(1. - s*s); }
  float dInaltime(float rho) { float s = margine(rho); return min(NIV * s / sqrt(max(1. - s*s, 1e-3)) / .7, 2.5); }
  // pozitia pe tesatura: punctul plus deplasarea calculata in strange()
  vec2 material(vec2 m) {
    vec2 p = m / .5 - .5, f = fract(p), g = 1. - f; ivec2 b = ivec2(floor(p)), lim = ivec2(dim) - 1;
    vec2 w[4], r = vec2(0.);
    w[0] = g*g*g/6.; w[1] = (3.*f*f*f - 6.*f*f + 4.)/6.; w[2] = (3.*g*g*g - 6.*g*g + 4.)/6.; w[3] = f*f*f/6.;
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++)
      r += texelFetch(cumulat, clamp(b + ivec2(i-1, j-1), ivec2(0), lim), 0).rg * w[i].x * w[j].y;
    return m - vec2(dim.x * .25, 0.) + r;
  }

  vec2 hash(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
    return fract(sin(p) * 43758.5453) * 2. - 1.;
  }
  vec3 zgomot(vec2 p) {        // valoare + derivate (gradient noise, Quilez)
    vec2 i = floor(p), f = p - i;
    vec2 u = f*f*f*(f*(f*6.-15.)+10.), du = 30.*f*f*(f*(f-2.)+1.);
    vec2 a = hash(i), b = hash(i+vec2(1,0)), c = hash(i+vec2(0,1)), d = hash(i+vec2(1,1));
    float va = dot(a,f), vb = dot(b,f-vec2(1,0)), vc = dot(c,f-vec2(0,1)), vd = dot(d,f-vec2(1,1));
    return vec3(va + u.x*(vb-va) + u.y*(vc-va) + u.x*u.y*(va-vb-vc+vd),
      a + u.x*(b-a) + u.y*(c-a) + u.x*u.y*(a-b-c+d) + du*(u.yx*(va-vb-vc+vd) + vec2(vb,vc) - va));
  }
  vec3 strat(vec2 p) {
    vec3 a = zgomot(p * 1.1), b = zgomot(p * 2.3 + 7.);
    return vec3(a.x + .35*b.x, a.yz*1.1 + .35*2.3*b.yz);
  }
  // modelul e purtat de viteza in doua faze suprapuse, ca sa curga continuu fara sa se intinda
  vec3 valuri(vec2 m, vec2 v) {
    float T = 3., f1 = fract(timp/T), f2 = fract(timp/T + .5);
    vec2 s = v * 4. * T;
    vec3 a = strat(m - s*(f1-.5) + floor(timp/T)*5.3), b = strat(m - s*(f2-.5) + floor(timp/T+.5)*5.3 + 31.);
    return mix(a, b, abs(2.*f1 - 1.));
  }
  float amplitudine(float P, float rho) { return (.010 + .030 * smoothstep(0., .18, P)) * smoothstep(RHO0, 2.5, rho); }

  vec3 culoare(float P) {
    float t = P < .02 ? P/.02 : P < .04 ? 1. + (P-.02)/.02 : P < .1 ? 2. + (P-.04)/.06 : 3. + min((P-.1)/.1, 1.);
    int i = int(min(floor(t), 3.));
    return mix(rampa[i], rampa[i+1], smoothstep(0., 1., t - float(i)));
  }
  // putini oameni = lichid alb-gri; culoarea presiunii intra abia cand se strange multimea
  vec3 nuanta(float P, float rho) { return mix(vec3(.60,.65,.73), culoare(P), smoothstep(mix(.98, .1, rar), mix(1.7, .5, rar), rho)); }
  float panou(vec2 q, vec2 c, vec2 s, float moale) {
    vec2 d = abs(q - c) - s;
    return (1. - smoothstep(0., moale, d.x)) * (1. - smoothstep(0., moale, d.y));
  }
  vec3 studio(vec3 d) {        // lumini mari de studio: ele dau luciul de lichid
    vec3 c = mix(vec3(.004,.007,.016), vec3(.035,.065,.15), smoothstep(0., 1., d.y));
    c += vec3(.16,.24,.48) * exp(-pow((d.y - .10) / .10, 2.));        // orizont luminos
    if (d.y > .02) {
      vec2 q = d.xz / d.y; q = mat2(.83,-.56,.56,.83) * q;
      float far = smoothstep(7., 1.5, length(q)), b = 0.;
      for (int i = -2; i <= 2; i++) b += panou(q, vec2(0., float(i) * .85 + .35), vec2(1.5, .035), .16);
      c += mix(vec3(.55,.75,1.), vec3(1.,.93,.86), smoothstep(-1.6, 1.6, q.x)) * 2.4 * b * far * (.25 + .75 * smoothstep(1.9, .0, abs(q.x - .3)));
      c += vec3(.45, .62, 1.) * 3.0 * panou(q, vec2(3.1, 0.), vec2(.25, 2.4), .6) * far;
    }
    return c;
  }`;

const FIR = /* glsl */`
    uniform float plasa;
    float fir(vec2 u, float pas, float lat) {       // linii la fiecare pas, late de lat pixeli, pe ambele axe
      vec2 d = max(fwidth(u) / pas, vec2(1e-5)), a = abs(fract(u / pas + .5) - .5) / d;
      vec2 l = (1. - smoothstep(lat * .5, lat * .5 + 1.2, a)) * (1. - smoothstep(.14, .4, d));
      return max(l.x, l.y);
    }
`;

const lichid = new THREE.ShaderMaterial({
  uniforms: uniforme, transparent: true, side: THREE.DoubleSide,
  vertexShader: COMUN + /* glsl */`
    varying vec2 m; varying vec3 lume;
    void main() {
      m = position.xy;
      vec4 v; vec2 g; citeste(m, v, g);
      float h = inaltime(v.x) + valuri(m, v.zw).x * amplitudine(v.y, v.x)
        + val(m).x * smoothstep(RHO0, 1.2, v.x);
      lume = vec3(m.x - dim.x*.25, h, m.y - dim.y*.25);
      gl_Position = projectionMatrix * viewMatrix * vec4(lume, 1.);
    }`,
  fragmentShader: COMUN + FIR + /* glsl */`
    varying vec2 m; varying vec3 lume;
    void main() {
      vec4 v; vec2 g; citeste(m, v, g);
      float rho = v.x, P = max(v.y, 0.);
      float alfa = smoothstep(RHO0, RHO0 + .12, rho);
      if (alfa < .004) discard;
      vec2 panta = g * dInaltime(rho)
                 + valuri(m, v.zw).yz * amplitudine(P, rho) + val(m).yz * smoothstep(RHO0, 1.2, rho);
      float creasta = val(m).x;
      vec3 N = normalize(vec3(-panta.x, 1., -panta.y));
      vec3 V = normalize(cameraPosition - lume), L = normalize(vec3(-.45, .8, .5));
      if (dot(N, V) < 0.) N = normalize(N - 1.02 * dot(N, V) * V);
      float nv = clamp(dot(N, V), 0., 1.), F = min(.035 + .965 * pow(1. - nv, 5.), .45);

      vec3 c = nuanta(P, rho);
      float h = inaltime(rho);
      // lumina se pierde in adancime si iese prin creste, ca intr-un lichid colorat
      vec3 adanc = c * c * .55 + c * .06;
      vec3 corp = mix(adanc, c * .62, clamp(dot(N, L) * .6 + .25, 0., 1.));
      float prin = pow(clamp(dot(V, -normalize(L - N * .55)), 0., 1.), 3.);
      corp += c * (.5 * prin + .25 * smoothstep(2.5, 7., rho));
      corp += (c * .8 + .08) * smoothstep(.0, .12, creasta) * .45;    // creasta subtire lasa lumina sa treaca
      corp += c * c * .7 * smoothstep(.03, .2, P) * smoothstep(.98, 1.7, rho);                    // zonele critice lumineaza
      corp *= mix(.45, 1., smoothstep(0., .5, h)) * mix(.8, 1.15, smoothstep(1., 6.5, rho));   // dens = opac, plin
      vec3 R = reflect(-V, N); R.y = abs(R.y);
      vec3 afara = corp * (1. - F) + studio(R) * (F * 1.15 + .02);
      afara += vec3(1.) * 1.6 * pow(clamp(dot(N, normalize(L + V)), 0., 1.), 600.);

      // plasa materiala: fire subtiri cu halou, fiecare al cincilea mai tare; firele prea dese pentru ecran se sting
      vec2 u = material(m);
      // pasul nu e 1: compilatorul HLSL din Windows reduce gresit fract(u / 1.) la zero
      float fin = fir(u, .61, .5), gros = fir(u, 3.05, 1.2), halou = fir(u, 3.05, 5.);
      vec3 ton = mix(vec3(.45,.72,1.), c * 1.4 + .25, .5);
      afara = mix(afara, afara * .7, plasa * halou * .6);             // santul din jurul firului gros
      afara += plasa * alfa * ton * (fin * .28 + gros * .85);
      gl_FragColor = vec4(min(afara, 5.), alfa * mix(.72, 1., smoothstep(1., 4.5, rho)));
    }`,
});

const podea = new THREE.Mesh(new THREE.PlaneGeometry(240, 240).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
  uniforms: uniforme, depthWrite: false, transparent: true,
  vertexShader: `varying vec3 p; void main(){ p = position; gl_Position = projectionMatrix * viewMatrix * vec4(p,1.); }`,
  fragmentShader: COMUN + /* glsl */`
    varying vec3 p;
    void main() {
      vec2 m = p.xz + dim * .25;
      vec4 v; vec2 g; citeste(m, v, g);
      vec2 q = abs(fract(m - .5) - .5) / fwidth(m);
      float r = length(p.xz);
      vec3 c = vec3(.006,.009,.018) + vec3(.010,.014,.026) * (1. - smoothstep(0., 1.2, min(q.x, q.y))) * exp(-r*r/900.);
      c += nuanta(v.y, v.x) * .10 * smoothstep(0., RHO0, v.x);            // lumina lichidului pe podea
      gl_FragColor = vec4(c, exp(-r*r/2400.));
    }`,
}));
podea.position.y = 0; podea.renderOrder = -1;
scena.add(podea);

// ------------------------------------------------------------------ datele, netezite in timp
let nx = 0, ny = 0, nou, mijloc, acum, textura, suprafata, cum, texC, phi, treceri;   // rho, P, vx, vy intercalate
function pregateste(y, x) {
  nx = x; ny = y;
  nou = new Float32Array(nx * ny * 4); mijloc = nou.slice(); acum = nou.slice();
  textura?.dispose();
  textura = new THREE.DataTexture(acum, nx, ny, THREE.RGBAFormat, THREE.FloatType);
  uniforme.camp.value = textura; uniforme.dim.value.set(nx, ny);
  faSuprafata();
  pregatesteSageti();
  pregatesteUnde();
  if (UNGHI && calib) puneCamera();
  seminte();
  cum = new Float32Array(nx * ny * 2); phi = new Float32Array(nx * ny); treceri = 400;
  texC?.dispose();
  texC = new THREE.DataTexture(cum, nx, ny, THREE.RGFormat, THREE.FloatType);
  uniforme.cumulat.value = texC;
}
// Suprafata lichidului: fiecare varf face B-spline-ul si valurile in shader, deci numarul de varfuri costa mai mult
// decat pixelii. Cate varfuri are hotaraste calitatea (adapteaza()).
function faSuprafata() {
  if (suprafata) { scena.remove(suprafata); suprafata.geometry.dispose(); }
  const w = nx / 2 + 2 * MARGINE, d = ny / 2 + 2 * MARGINE;
  const pas = Math.max(0.055, Math.sqrt(w * d / varfuri));
  const geo = new THREE.PlaneGeometry(w, d, Math.round(w / pas), Math.round(d / pas)).translate(nx / 4, ny / 4, 0);
  suprafata = new THREE.Mesh(geo, lichid);
  suprafata.frustumCulled = false;
  scena.add(suprafata);
  stanga?.plasa(geo);
}
// Plasa e o tesatura stransa de multime: punctul x ajunge in X = x + grad(phi), iar ochiurile se micsoreaza
// uniform cu radical(rho) daca lap(phi) = 2 (radical(rho / RHO_PLASA) - 1). Poisson prin SOR, pornit din cadrul trecut.
const RHO_PLASA = 2;
function strange(treceri) {
  for (let k = 0; k < treceri; k++) for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const o = j * nx + i, f = 2 * (Math.sqrt(Math.max(acum[o * 4], 1.2) / RHO_PLASA) - 1);
    const st = i ? phi[o - 1] : 0, dr = i < nx - 1 ? phi[o + 1] : 0, sp = j < ny - 1 ? phi[o + nx] : 0;
    const fa = j ? phi[o - nx] : phi[o];          // la scena plasa aluneca de-a lungul gardului, nu prin el
    phi[o] += 1.8 * ((st + dr + sp + fa - f * 0.25) / 4 - phi[o]);
  }
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const o = j * nx + i;
    cum[o * 2] = (i < nx - 1 ? phi[o + 1] : 0) - (i ? phi[o - 1] : 0);              // / (2 * 0,5 m)
    cum[o * 2 + 1] = (j < ny - 1 ? phi[o + nx] : 0) - (j ? phi[o - nx] : phi[o]);
  }
  texC.needsUpdate = true;
}

function pune(g, k, gy, gx) {          // g: Float32Array gy x gx de la legatura.js, NaN unde nu se stie
  if (gy !== ny || gx !== nx) pregateste(gy, gx);
  for (let o = 0, p = k; o < g.length; o++, p += 4) { const v = g[o]; nou[p] = v === v ? v : 0; }
}

// Fiecare om are balta lui, oricat de singur ar fi. E doar desen: cifra de densitate ramane cea din motor.
let rhoReal = 0, real = null;         // real: densitatea din motor, netezita doar in timp, pentru plan
function balti() {
  if (real?.length !== nx * ny) real = new Float32Array(nx * ny);
  for (let o = 0; o < real.length; o++) real[o] += (nou[o * 4] - real[o]) * .3;
  rhoReal = 0;
  const s = calib?.zoom ? 2.3 : 1.05, raza = Math.ceil(s * 3 * 2), gol = new Float32Array(nx * ny).fill(1);
  // gaussiana se desparte pe x si pe y: 2 * (2 raza + 1) exponentiale de om, nu (2 raza + 1)^2
  const ex = new Float32Array(2 * raza + 1), ey = new Float32Array(2 * raza + 1), k2 = 1 / (2 * s * s);
  for (const c of capete) {
    if (!c.viu) continue;
    const ci = Math.floor(c.tx * 2), cj = Math.floor(c.ty * 2);
    const i0 = Math.max(ci - raza, 0), i1 = Math.min(ci + raza, nx - 1), j0 = Math.max(cj - raza, 0), j1 = Math.min(cj + raza, ny - 1);
    for (let i = i0; i <= i1; i++) ex[i - i0] = .97 * Math.exp(-(((i + .5) / 2 - c.tx) ** 2) * k2);
    for (let j = j0; j <= j1; j++) ey[j - j0] = Math.exp(-(((j + .5) / 2 - c.ty) ** 2) * k2);
    for (let j = j0; j <= j1; j++) {
      const e = ey[j - j0], o = j * nx;
      for (let i = i0; i <= i1; i++) gol[o + i] *= 1 - ex[i - i0] * e;
    }
  }
  for (let o = 0; o < gol.length; o++) { rhoReal = Math.max(rhoReal, nou[o * 4]); if (calib?.zoom) nou[o * 4] *= 3; nou[o * 4] = Math.max(nou[o * 4], 1.0 * (1 - gol[o])); }
}

// ------------------------------------------------------------------ valurile: w_tt = c^2 * lap(w) - frecare
// Pasul de 1/60 s e de 4 ori sub limita de stabilitate (c * pas / DU = 0,21, limita 0,71); la 1/120 costa dublu
// fara sa se vada. Cand pagina merge greu, un cadru face cel mult 3 pasi (rest <= 0,05 s), nu 6.
const DU = 0.15, C2 = 1.9 ** 2, PAS = 1 / 60, STINGERE = 0.9985 ** (PAS * 120);
let ux = 0, uy = 0, w0, vit, texU, rest = 0;
function pregatesteUnde() {
  ux = Math.round((nx / 2 + 2 * MARGINE) / DU); uy = Math.round((ny / 2 + 2 * MARGINE) / DU);
  w0 = new Float32Array(ux * uy); vit = new Float32Array(ux * uy);
  texU?.dispose();
  texU = new THREE.DataTexture(w0, ux, uy, THREE.RedFormat, THREE.FloatType);
  uniforme.unde.value = texU; uniforme.dimU.value.set(ux, uy);
}
function impinge(x, y, f) {    // o apasare rotunda de ~0,2 m
  const cx = (x + MARGINE) / DU - 0.5, cy = (y + MARGINE) / DU - 0.5, ix = Math.round(cx), iy = Math.round(cy);
  if (ix < 4 || iy < 4 || ix > ux - 5 || iy > uy - 5) return;
  for (let j = -3; j < 4; j++) for (let i = -3; i < 4; i++) {
    const d = 1 - ((ix + i - cx) ** 2 + (iy + j - cy) ** 2) / 12;
    if (d > 0) vit[(iy + j) * ux + ix + i] += f * d * d * d;
  }
}
function pasUnde(dt) {
  rest = Math.min(rest + dt, 0.05);
  const k = C2 / (DU * DU) * PAS, frecare = Math.exp(-1.5 * PAS);
  for (; rest >= PAS; rest -= PAS) {
    for (let j = 1; j < uy - 1; j++) for (let o = j * ux + 1, e = o + ux - 2; o < e; o++)
      vit[o] = (vit[o] + k * (w0[o - 1] + w0[o + 1] + w0[o - ux] + w0[o + ux] - 4 * w0[o])) * frecare;
    for (let o = 0; o < w0.length; o++) w0[o] = (w0[o] + vit[o] * PAS) * STINGERE;
  }
  texU.needsUpdate = true;
}
// Acelasi B-spline ca in shader. Se cheama de mii de ori pe cadru (de doua ori pe om), deci fara alocari.
const citit = [0, 0, 0, 0], WX = new Float32Array(4), WY = new Float32Array(4);
let BX = 0, BY = 0;
function bspline(w, t) {
  const u = 1 - t;
  w[0] = u * u * u / 6; w[1] = (3 * t * t * t - 6 * t * t + 4) / 6; w[2] = (3 * u * u * u - 6 * u * u + 4) / 6; w[3] = t * t * t / 6;
}
function ponderi(x, y) {
  const px = x * 2 - 0.5, py = y * 2 - 0.5;
  BX = Math.floor(px); BY = Math.floor(py);
  bspline(WX, px - BX); bspline(WY, py - BY);
}
function citeste(x, y) {       // rho, P, vx, vy
  ponderi(x, y);
  citit.fill(0);
  for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) {
    const cx = BX + i - 1, cy = BY + j - 1;
    if (cx < 0 || cy < 0 || cx >= nx || cy >= ny) continue;
    const o = (cy * nx + cx) * 4, s = WX[i] * WY[j];
    for (let k = 0; k < 4; k++) citit[k] += acum[o + k] * s;
  }
  return citit;
}
function rhoLa(x, y) {         // doar densitatea: un sfert din munca lui citeste
  ponderi(x, y);
  let r = 0;
  for (let j = 0; j < 4; j++) {
    const cy = BY + j - 1;
    if (cy < 0 || cy >= ny) continue;
    for (let i = 0; i < 4; i++) {
      const cx = BX + i - 1;
      if (cx >= 0 && cx < nx) r += acum[(cy * nx + cx) * 4] * WX[i] * WY[j];
    }
  }
  return r;
}
function sus(x, y, rho = rhoLa(x, y)) {    // nivelul plus valul de sub punct
  const s = 1 - Math.min(Math.max((rho - RHO0) / 0.7, 0), 1);
  const fx = Math.min(Math.max((x + MARGINE) / DU - .5, 0), ux - 1.01), fy = Math.min(Math.max((y + MARGINE) / DU - .5, 0), uy - 1.01);
  const i = fx | 0, j = fy | 0, a = fx - i, b = fy - j, o = j * ux + i;
  const val = (w0[o] * (1 - a) + w0[o + 1] * a) * (1 - b) + (w0[o + ux] * (1 - a) + w0[o + ux + 1] * a) * b;
  return NIVEL_LICHID * Math.sqrt(1 - s * s) + val * (1 - s);
}

// ------------------------------------------------------------------ capetele: perle care plutesc
const MAXP = 8000;
const perle = new THREE.InstancedMesh(new THREE.SphereGeometry(0.13, 14, 10), new THREE.ShaderMaterial({
  uniforms: uniforme,
  vertexShader: /* glsl */`varying vec3 N, p; void main(){ vec4 q = instanceMatrix * vec4(position,1.); p = q.xyz;
    N = normalize(mat3(instanceMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * q; }`,
  fragmentShader: COMUN + /* glsl */`varying vec3 N, p;
    void main(){ vec3 n = normalize(N), V = normalize(cameraPosition - p);
      float F = .05 + .95 * pow(1. - clamp(dot(n, V), 0., 1.), 5.);
      vec4 v; vec2 g; citeste(p.xz + dim * .25, v, g);
      vec3 c = mix(vec3(.50,.58,.74), nuanta(v.y, v.x) * .75 + .22, .45) * (.22 + .78 * clamp(dot(n, normalize(vec3(-.45,.8,.5)))*.6+.4, 0., 1.));
      gl_FragColor = vec4(c * (1.-F) + studio(reflect(-V, n)) * (F + .04), 1.); }`,
  side: THREE.DoubleSide,
}), MAXP);
perle.frustumCulled = false; perle.count = 0;
scena.add(perle);
let capete = [];               // {x, y, tx, ty, s, viu}
function puncte(xy) {         // xy: Float32Array [x0, y0, x1, y1, ...] de la legatura.js
  // punctele vin fara id: fiecare perla merge la cel mai apropiat punct liber, restul apar si dispar lin
  const n = xy.length / 2, cos = new Map(), cheie = (x, y) => Math.floor(x) * 10007 + Math.floor(y);
  for (let i = 0; i < n; i++) { const k = cheie(xy[2 * i], xy[2 * i + 1]); cos.has(k) ? cos.get(k).push(i) : cos.set(k, [i]); }
  const luat = new Uint8Array(n);
  for (const c of capete) {
    let bun = -1, dm = 0.16;   // 0,4 m la patrat
    for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) {
      const lista = cos.get(cheie(c.tx + a, c.ty + b));
      if (lista) for (const i of lista) {
        const d = (xy[2 * i] - c.tx) ** 2 + (xy[2 * i + 1] - c.ty) ** 2;
        if (!luat[i] && d < dm) { dm = d; bun = i; }
      }
    }
    c.viu = bun >= 0;
    if (c.viu) { luat[bun] = 1; c.tx = xy[2 * bun]; c.ty = xy[2 * bun + 1]; }
  }
  for (let i = 0; i < n && capete.length < MAXP; i++)
    if (!luat[i]) { const x = xy[2 * i], y = xy[2 * i + 1]; capete.push({ x, y, tx: x, ty: y, s: 0, viu: true }); }
}

// ------------------------------------------------------------------ sagetile de viteza
let sageti;
const matSageti = new THREE.MeshBasicMaterial({ color: '#dfe8ff', transparent: true, opacity: 0.85, side: THREE.DoubleSide });
const geoSageata = mergeGeometries([
  new THREE.CylinderGeometry(0.022, 0.022, 0.75, 8).translate(0, 0.375, 0),
  new THREE.ConeGeometry(0.075, 0.25, 14).translate(0, 0.875, 0)]).rotateX(Math.PI / 2);
function pregatesteSageti() {
  if (sageti) { scena.remove(sageti); sageti.dispose(); }
  sageti = new THREE.InstancedMesh(geoSageata, matSageti, Math.ceil(nx / 3) * Math.ceil(ny / 3));
  sageti.frustumCulled = false; sageti.visible = arata.sageti;
  scena.add(sageti);
}

// ------------------------------------------------------------------ panglici: traseele si cercul alertei
function panglica(maxPuncte, opacitate) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(maxPuncte * 6), 3).setUsage(THREE.DynamicDrawUsage));
  geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(maxPuncte * 8), 4).setUsage(THREE.DynamicDrawUsage));
  const idx = new Uint32Array(maxPuncte * 6);
  for (let i = 0; i < maxPuncte - 1; i++) idx.set([0, 1, 2, 2, 1, 3].map(k => k + i * 2), i * 6);
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  const mesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: opacitate,
    side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
  mesh.frustumCulled = false; mesh.renderOrder = 2;
  scena.add(mesh);
  return mesh;
}
function scriePanglica(mesh, siruri, plat) {   // siruri: [[x, y, latime, r, g, b, a], ...]
  const pos = mesh.geometry.attributes.position, col = mesh.geometry.attributes.color;
  let o = 0;
  for (const s of siruri) {
    if (s.length < 2) continue;
    for (let i = 0; i < s.length; i++) {
      const [x, y, l, r, g, b, a] = s[i], p = s[Math.max(i - 1, 0)], q = s[Math.min(i + 1, s.length - 1)];
      let dx = q[0] - p[0], dy = q[1] - p[1]; const n = Math.hypot(dx, dy) || 1; dx /= n; dy /= n;
      const taiat = i === 0 || i === s.length - 1 ? 0 : a;   // capete transparente: leaga sirurile invizibil
      for (const k of [1, -1]) {
        const X = x - dy * l * k, Y = y + dx * l * k;
        pos.setXYZ(o, X - nx / 4, (plat ?? sus(X, Y) + 0.2), Y - ny / 4);
        col.setXYZW(o++, r, g, b, taiat);
      }
    }
  }
  mesh.geometry.setDrawRange(0, Math.max(0, (o / 2 - 1) * 6));
  pos.needsUpdate = col.needsUpdate = true;
}
// liniile de flux: pornesc din puncte raspandite uniform si urmeaza campul de viteze; un puls arata sensul
const fluxuri = panglica(420 * 30, 1);
let linii = [];
function seminte() {
  const arie = nx * ny / 4, pas = Math.max(1.5, Math.sqrt(arie / 400));
  linii = [];
  for (let y = pas / 2; y < ny / 2; y += pas) for (let x = pas / 2; x < nx / 2 && linii.length < 420; x += pas)
    linii.push({ x: x + (Math.random() - .5) * pas, y: y + (Math.random() - .5) * pas, f: Math.random(), px: x, py: y, pas, r: .22 + Math.random() * .1 });
}
function viteza(x, y) {        // biliniar: campul e deja neted
  const fx = Math.min(Math.max(x * 2 - .5, 0), nx - 1.01), fy = Math.min(Math.max(y * 2 - .5, 0), ny - 1.01);
  const i = fx | 0, j = fy | 0, a = fx - i, b = fy - j, o = (j * nx + i) * 4, v = [0, 0, 0, 0];
  for (let k = 0; k < 4; k++) v[k] = (acum[o + k] * (1 - a) + acum[o + 4 + k] * a) * (1 - b) + (acum[o + nx * 4 + k] * (1 - a) + acum[o + nx * 4 + 4 + k] * a) * b;
  return v;
}
function urmeazaFlux(dt) {
  const siruri = [];
  for (const l of linii) {
    l.f += dt * l.r;
    if (l.f >= 1) Object.assign(l, { f: 0, x: l.px + (Math.random() - .5) * l.pas, y: l.py + (Math.random() - .5) * l.pas });
    const s = [], viata = Math.sin(Math.PI * l.f) ** .6;
    let x = l.x, y = l.y;
    for (let k = 0; k < 28; k++) {
      const [rho, , vx, vy] = viteza(x, y), v = Math.hypot(vx, vy);
      if (rho < 0.7 || v < 0.008 || x < 0 || y < 0 || x > nx / 2 || y > ny / 2) break;
      const u = k / 27, puls = Math.exp(-(((u - (l.f * 1.5 - .2)) / .16) ** 2));
      const a = viata * Math.min(v / .06, 1) * Math.sin(Math.PI * Math.min(u + .04, 1)) * (.45 + .9 * puls);
      s.push([x, y, .035 + .05 * puls, .55 + puls * .7, .95 + puls * .5, 1.2 + puls * .4, a]);
      const pas = (.09 + .5 * Math.min(v, .3)) / v;          // linia e mai lunga unde multimea se misca mai repede
      x += vx * pas; y += vy * pas;
    }
    if (s.length > 4) siruri.push(s);
  }
  scriePanglica(fluxuri, siruri, NIVEL_LICHID + 0.22);   // plat: destul de sus cat sa treaca peste valuri
}
const trasee = panglica(40 * 92, 1), cerc = panglica(4 * 140, 1);
cerc.material.depthTest = false;       // inelul alertei se vede mereu, si din spatele valurilor
const urme = new Map();        // id -> {x, y, tx, ty, t, drum}

let risc = null, riscNx = 0;    // ultimul risc pe celule (Float32Array, randuri de riscNx), din canalul "presiune"
const R = (i, j) => risc && i >= 0 && j >= 0 && j < riscNx && i * riscNx + j < risc.length ? risc[i * riscNx + j] : undefined;
let zone = [];                 // alertele active: {x, y, r, sev, vazut, a}
function intinde([i, j], nivel) {    // alerta da doar celula cea mai grava; zona e pata de risc din jurul ei
  const prag = Math.max(1, Math.min(nivel, R(i, j) || 0));
  if (!R(i, j)) return [(j + .5) / 2, (i + .5) / 2, 1.5];
  const vazut = new Set([i * nx + j]), coada = [[i, j]]; let sx = 0, sy = 0;
  for (const [a, b] of coada) {
    sx += b + .5; sy += a + .5;
    for (const [p, q] of [[a + 1, b], [a - 1, b], [a, b + 1], [a, b - 1]])
      if (R(p, q) >= prag && !vazut.has(p * nx + q)) { vazut.add(p * nx + q); coada.push([p, q]); }
  }
  return [sx / coada.length / 2, sy / coada.length / 2, Math.sqrt(coada.length / 4 / Math.PI)];
}
function alerta(d) {
  const sev = NIVEL[d.nivel] ?? 1, [x, y, r] = intinde(d.celula, sev), acumMs = performance.now();
  const z = zone.find(z => Math.hypot(z.tx - x, z.ty - y) < Math.max(z.tr, r) + 1);
  if (z) Object.assign(z, { tx: x, ty: y, tr: r, sev, tip: d.tip, vazut: acumMs });
  else if (zone.length < 4) zone.push({ x, y, r, tx: x, ty: y, tr: r, sev, tip: d.tip, vazut: acumMs, a: 0 });
  const [nume, c] = RISC[sev], e = document.createElement('div');
  e.className = 'al'; e.style.setProperty('--c', c);
  const b = document.createElement('b'), p = document.createElement('p');
  b.textContent = d.tip === 'conflict' ? 'Conflict, de verificat' : nume; p.textContent = d.mesaj;
  e.append(b, p); $('alerte').prepend(e);
  setTimeout(() => e.remove(), 14000);
  while ($('alerte').children.length > 3) $('alerte').lastChild.remove();
}

// ------------------------------------------------------------------ butoane
const arata = { capete: true, flux: true, trasee: !CLIP && !UNGHI, sageti: false, plasa: true, rotire: true };
for (const [k, t] of [['capete', 'Capete'], ['flux', 'Linii de flux'], ['trasee', 'Trasee'], ['sageti', 'Săgeți'], ['plasa', 'Plasă'], ['rotire', 'Rotire']].filter(([k]) => !CLIP || k !== 'rotire')) {
  const b = document.createElement('button');
  b.textContent = t; b.setAttribute('aria-pressed', arata[k]);
  b.onclick = () => { arata[k] = !arata[k]; b.setAttribute('aria-pressed', arata[k]); if (sageti) sageti.visible = arata.sageti; };
  $('taste').append(b);
}

// ------------------------------------------------------------------ modul clip: camera din calib.json
// Coloanele pentru sol vin direct din omografie, deci planul capetelor cade pe aceiasi pixeli ca in clip.
// Numai directia verticala are nevoie de distanta focala, dedusa din omografie (pixeli patrati, centru la mijloc).
function camereDin(c) {
  const rez = (A, b) => {      // Gauss cu pivot
    const n = b.length, M = A.map((r, i) => [...r, b[i]]);
    for (let i = 0; i < n; i++) {
      let p = i; for (let k = i + 1; k < n; k++) if (Math.abs(M[k][i]) > Math.abs(M[p][i])) p = k;
      [M[i], M[p]] = [M[p], M[i]];
      for (let k = 0; k < n; k++) if (k !== i) { const q = M[k][i] / M[i][i]; for (let j = i; j <= n; j++) M[k][j] -= q * M[i][j]; }
    }
    return M.map((r, i) => r[n] / r[i]);
  };
  const A = [], b = [];
  c.sol_m.forEach(([x, y], i) => {
    const u = c.img_pts[i][0] - c.latime / 2, v = c.img_pts[i][1] - c.inaltime / 2;
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]); b.push(u, v);
  });
  const h = rez(A, b);
  let g1 = [h[0], h[3], h[6]], g2 = [h[1], h[4], h[7]], g3 = [h[2], h[5], 1];
  const a1 = g1[0] * g2[0] + g1[1] * g2[1], b1 = g1[2] * g2[2];
  const a2 = g1[0] ** 2 + g1[1] ** 2 - g2[0] ** 2 - g2[1] ** 2, b2 = g1[2] ** 2 - g2[2] ** 2;
  let f = Math.sqrt(-(a1 * a1 + a2 * a2) / (a1 * b1 + a2 * b2));
  if (!(f > c.latime * .35 && f < c.latime * 6)) {
    console.warn('calib.json nu determina distanta focala, folosesc una obisnuita; planul solului ramane exact');
    f = c.latime * 1.1;
  }
  const raza = g => [g[0] / f, g[1] / f, g[2]], lung = v => Math.hypot(...v);
  const mij = c.sol_m.reduce((s, p) => [s[0] + p[0] / 4, s[1] + p[1] / 4], [0, 0]);
  let sc = 2 / (lung(raza(g1)) + lung(raza(g2)));
  if (g1[2] * mij[0] + g2[2] * mij[1] + g3[2] < 0) sc = -sc;
  [g1, g2, g3] = [g1, g2, g3].map(g => g.map(x => x * sc));
  const r1 = raza(g1), r2 = raza(g2), t = raza(g3);
  let r3 = [r1[1] * r2[2] - r1[2] * r2[1], r1[2] * r2[0] - r1[0] * r2[2], r1[0] * r2[1] - r1[1] * r2[0]];
  r3 = r3.map(x => x / lung(r3));
  let C = rez([0, 1, 2].map(i => [r1[i], r2[i], r3[i]]), t.map(x => -x));
  if (C[2] < 0) { r3 = r3.map(x => -x); C = [C[0], C[1], -C[2]]; }         // camera e deasupra solului
  return { f, r1, r2, r3, t, C };
}
function puneCamera() {
  const { f, r1, r2, r3, t } = camereDin(calib), W = calib.latime, H = calib.inaltime, n = .5, F = 600;
  // lumea: X = x - latime/2, Y = inaltime fata de podea, Z = y - adancime/2; planul capetelor e la Y = NIVEL_LICHID
  const T = t.map((v, i) => v + r1[i] * nx / 4 + r2[i] * ny / 4 - r3[i] * NIVEL_LICHID);
  const V = new THREE.Matrix4().set(r1[0], r3[0], r2[0], T[0], -r1[1], -r3[1], -r2[1], -T[1], -r1[2], -r3[2], -r2[2], -T[2], 0, 0, 0, 1);
  camera.matrixAutoUpdate = camera.matrixWorldAutoUpdate = false;
  camera.matrixWorldInverse.copy(V);
  camera.matrixWorld.copy(V).invert();
  camera.projectionMatrix.set(2 * f / W, 0, 0, 0, 0, 2 * f / H, 0, 0, 0, 0, -(F + n) / (F - n), -2 * F * n / (F - n), 0, 0, -1, 0);
  // r1 si r2 din omografie pot fi usor neperpendiculare; matricea V le pastreaza ca atare, deci solul ramane exact
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
}
function porneste(c) {
  if (!CLIP && !UNGHI) return;
  calib = c;
  if (CLIP) document.body.classList.add('split');
  if (c.clipuri && !$('clipuri').children.length) {
    document.body.classList.add('aplicatie');
    istoric.forEach(randIstoric); scrieIstoric();
    $('goleste').onclick = () => { istoric = []; $('ist').replaceChildren(); scrieIstoric(); };
    if (c.sus) {
      uniforme.rar.value = 1; planul = plan();
      const [et, , nota] = $('vp').parentNode.children;
      et.textContent = 'Oameni în cadru'; nota.textContent = ''; $('et2').textContent = 'Fluid. Culoarea arată densitatea.';
    }
    if (c.sim) { document.body.classList.add('sim'); planul = plan(true); }
    if (c.detectie?.includes('live')) { const e = document.createElement('div'); e.className = 'eticheta-panou'; e.id = 'mod'; e.textContent = c.detectie; document.body.append(e); }
    $('cifre').hidden = !!c.zoom;                          // de aproape nu avem scara masurata
    const n = c.clipuri.length, nume = document.createElement('b'), b = document.createElement('button'), ist = document.createElement('button');
    nume.textContent = c.clipuri[c.ales]; b.textContent = 'Schimbă stream-ul';
    ist.id = 'deschide'; ist.append('Istoric ', $('nrist')); ist.setAttribute('aria-expanded', false);
    const deschide = da => ist.setAttribute('aria-expanded', document.body.classList.toggle('cu-istoric', da));
    ist.onclick = () => deschide();
    $('inchide').onclick = () => { deschide(false); ist.focus(); };
    addEventListener('keydown', e => { if (e.key === 'Escape' && document.body.classList.contains('cu-istoric')) { deschide(false); ist.focus(); } });
    const schimba = pas => { if (b.disabled) return; b.disabled = true; b.textContent = 'Se încarcă…';
      fetch('/alege/' + (c.ales + pas + n) % n, { method: 'POST' }).catch(() => { b.disabled = false; b.textContent = 'Schimbă stream-ul'; }); };
    b.onclick = () => schimba(1);
    addEventListener('keydown', e => { if (!e.repeat && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) schimba(e.key === 'ArrowRight' ? 1 : -1); });
    const spre = Object.assign(document.createElement('a'), { id: 'spre-alerte', href: '/alerte', target: '_blank', rel: 'noopener', textContent: 'Alerte explicate' });
    $('clipuri').append(nume, $('cifre'), ist, spre, b);
  }
  orbita.enabled = false;
  if (CLIP) stanga ??= panouStanga();
  if (nx) { stanga?.plasa(suprafata.geometry); puneCamera(); }
  marime();
}
// Jumatatea de jos, la feed-urile filmate de sus: planul zonei in metri (camera "mutata" deasupra) si densitatea in timp.
let planul = null;
function plan(sim = false) {           // simularea: mii de oameni si densitati pana la 10/m2
  const MAX = sim ? 10 : 5, PAS = sim ? 2 : 1; let desenat = 0;
  const cv = document.createElement('canvas'), g = cv.getContext('2d'); cv.id = 'plan';
  $('fasii').append(cv);
  const ist = [], harta = document.createElement('canvas');
  const culoare = r => { const s = [0, 1, 2, 4, 7], k = Math.min(s.findLastIndex(x => r >= x), 3), a = Math.min((r - s[k]) / (s[k + 1] - s[k]), 1);
    const c = CULORI[k], d = CULORI[k + 1], h = (x, i) => parseInt(x.slice(i, i + 2), 16); return [1, 3, 5].map(i => h(c, i) * (1 - a) + h(d, i) * a); };
  return {
    pas(t, rho) { if (!ist.length || t - ist.at(-1)[0] > 250) { ist.push([t, rho]); if (ist.length > 240) ist.shift(); } },
    deseneaza(t) {
      if (sim && t - desenat < 60) return;           // datele vin la 10 Hz, iar 2400 de oameni costa
      desenat = t;
      const dpr = Math.min(devicePixelRatio, 2), L = cv.clientWidth, A = cv.clientHeight;
      if (!L || !nx || real?.length !== nx * ny) return;
      if (cv.width !== Math.round(L * dpr) || cv.height !== Math.round(A * dpr)) { cv.width = L * dpr; cv.height = A * dpr; }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, L, A);
      // simularea e lata pe x, filmarile pe adancime: planul sta mereu culcat
      const mx = (sim ? ny : nx) / 2, my = (sim ? nx : ny) / 2, mob = L < 700, sus = 34, jum = mob ? L : (L - 16) / 2, k = Math.min(jum / my, ((mob ? A / 2 : A) - sus - 4) / mx), w = my * k, h = mx * k,
        om = sim ? Math.max(.7, Math.min(1.6, .1 * k)) : 3, hg = sim && !mob ? A - sus - 120 : h;   // hg: inaltimea graficului

      g.font = '15px "Segoe UI",sans-serif'; g.fillStyle = '#c6cee2';
      if (sim) g.fillText(`Planul zonei, de sus: ${Math.round(my)} × ${Math.round(mx)} m. Săgeata: drumul în 5 s.`, 2, 20, jum - 4);
      else g.fillText(mob ? `Planul zonei, de sus: ${Math.round(my)} × ${Math.round(mx)} m` : `Planul zonei, văzut perpendicular de sus: ${Math.round(my)} × ${Math.round(mx)} m. Camera e în stânga.`, 2, 20);
      // harta de densitate; adancimea merge pe orizontala, ca planul sa fie lat
      harta.width = sim ? nx : ny; harta.height = sim ? ny : nx;
      const im = new ImageData(harta.width, harta.height);
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        const r = real[j * nx + i], o = (sim ? j * nx + i : i * ny + j) * 4, c = culoare(Math.max(r, 0));
        im.data.set([c[0], c[1], c[2], 255 * Math.min(Math.max((r - .1) / .9, 0), .85)], o);
      }
      harta.getContext('2d').putImageData(im, 0, 0);
      g.save(); g.beginPath(); g.roundRect(0, sus, w, h, 8); g.clip();
      g.fillStyle = '#0a0f1c'; g.fillRect(0, sus, w, h); g.imageSmoothingQuality = 'high'; g.drawImage(harta, 0, sus, w, h);
      g.strokeStyle = '#ffffff1c'; g.lineWidth = 1; g.beginPath();
      for (let x = 5; x < my; x += 5) { g.moveTo(x * k, sus); g.lineTo(x * k, sus + h); }
      for (let y = 5; y < mx; y += 5) { g.moveTo(0, sus + y * k); g.lineTo(w, sus + y * k); }
      g.stroke();
      if (sim) {                       // prea multi oameni pentru un vector de fiecare: campul de viteze, din 2 in 2 metri
        g.fillStyle = '#ffffff70'; g.beginPath();
        for (const c of capete) if (c.viu) g.rect(c.x * k - om, sus + c.y * k - om, 2 * om, 2 * om);
        g.fill(); g.beginPath();
        for (let y = 1; y < mx; y += 2) for (let x = 1; x < my; x += 2) {
          const [r, , vx, vy] = viteza(x, y), v = Math.hypot(vx, vy); if (r < .5 || v < .05) continue;
          const d = Math.min(v * 5, 5) * k, a = Math.atan2(vy, vx), X = x * k + Math.cos(a) * d / 2, Y = sus + y * k + Math.sin(a) * d / 2, b = Math.min(5, d * .45);
          g.moveTo(X - Math.cos(a) * d, Y - Math.sin(a) * d); g.lineTo(X, Y);
          for (const u of [2.6, -2.6]) { g.moveTo(X, Y); g.lineTo(X + Math.cos(a + u) * b, Y + Math.sin(a + u) * b); }
        }
        g.lineCap = 'round'; g.strokeStyle = '#04060ccc'; g.lineWidth = 4; g.stroke(); g.strokeStyle = '#fff'; g.lineWidth = 1.8; g.stroke(); g.restore();
      } else {
      g.strokeStyle = '#ffffffa0'; g.lineWidth = 1.5; g.beginPath();
      for (const c of capete) if (c.viu) { const [, , vx, vy] = viteza(c.x, c.y); g.moveTo(c.y * k, sus + c.x * k); g.lineTo((c.y + vy) * k, sus + (c.x + vx) * k); }
      g.stroke(); g.fillStyle = '#fff'; g.beginPath();
      for (const c of capete) if (c.viu) { g.moveTo(c.y * k + om, sus + c.x * k); g.arc(c.y * k, sus + c.x * k, om, 0, 7); }
      g.fill(); g.restore();
      }
      // densitatea maxima in ultimul minut, fata de prag
      if (mob) g.translate(0, sus + h + 18);
      const x0 = mob ? 0 : jum + 16, gx = x0 + 26, gw = L - gx - 4, y = v => sus + hg - 4 - v / MAX * (hg - 12);
      g.fillStyle = '#c6cee2'; g.font = '15px "Segoe UI",sans-serif'; g.fillText('Densitatea maximă, ultimul minut (oameni/m²)', x0 + 2, 20);
      g.font = '13px "Segoe UI",sans-serif'; g.lineWidth = 1;
      for (let v = 0; v <= MAX; v += PAS) { g.strokeStyle = v === 4 ? '#ff4f7a' : '#ffffff14'; g.beginPath(); g.moveTo(gx, y(v)); g.lineTo(gx + gw, y(v)); g.stroke(); g.fillStyle = v === 4 ? '#ff4f7a' : '#9aa6c3'; g.fillText(v, x0 + 6, y(v) + 4); }
      g.fillStyle = '#ff4f7a'; g.fillText('prag: mulțimea începe să curgă', gx + 6, y(4) - 7);
      if (ist.length > 1) {
        const t1 = ist.at(-1)[0], X = t => gx + gw - (t1 - t) / 60000 * gw;
        g.beginPath(); ist.forEach(([t, r], i) => i ? g.lineTo(X(t), y(Math.min(r, MAX))) : g.moveTo(X(t), y(Math.min(r, MAX))));
        g.strokeStyle = '#12a5d8'; g.lineWidth = 2.5; g.stroke();
      }
    },
  };
}
// Globul de pe hackstage.ai in mic: puncte albe pe o sfera Fibonacci care se roteste.
// Toate cele 36 de faze stau pe o singura plansa (6 x 6 de cate 64 px): la simulare sunt ~2400 de globuri pe cadru,
// iar din aceeasi imagine browserul le deseneaza grupat; din 36 de imagini separate, pe placa integrata cadea la 19 fps.
const globuri = N => {
  const c = document.createElement('canvas'); c.width = c.height = 6 * 64;
  const g = c.getContext('2d'), gros = Math.sqrt(90 / N);
  for (let f = 0; f < 36; f++) {
    g.save(); g.translate((f % 6) * 64, Math.floor(f / 6) * 64);
    const u = g.createRadialGradient(32, 32, 4, 32, 32, 31);    // umbra, ca punctele albe sa se vada si pe haine deschise
    u.addColorStop(0, 'rgba(0,0,0,.5)'); u.addColorStop(.75, 'rgba(0,0,0,.38)'); u.addColorStop(1, 'rgba(0,0,0,0)');
    g.globalAlpha = 1; g.fillStyle = u; g.fillRect(0, 0, 64, 64);
    for (let i = 0; i < N; i++) {
      const y = 1 - 2 * (i + .5) / N, r = Math.sqrt(1 - y * y), t = 2.39996 * i + f / 36 * 2 * Math.PI, z = Math.sin(t) * r;
      g.globalAlpha = Math.min(Math.max(.55 + .6 * z, .12), 1); g.fillStyle = '#fff';
      g.beginPath(); g.arc(32 + Math.cos(t) * r * 25, 32 + y * 25, gros * (1.35 + .55 * z) * (.75 + .5 * (i * .618 % 1)), 0, 7); g.fill();
    }
    g.restore();
  }
  return c;
};
const GLOB = globuri(90), GLOB_MIC = globuri(34);              // cele mici au puncte mai putine si mai groase
// Jos, stanga: doar oamenii semnalati ACUM, decupati live. Cand nu mai sunt, trec in istoric (dreapta jos).
const fise = new Map(), mic = document.createElement('canvas'); mic.width = mic.height = 9;
const CU_FETE = new URLSearchParams(location.search).has('fete');
function decupeaza(cv, img, o, parte = 1) {      // parte: cat din inaltimea omului, de sus
  const s = img.width / calib.latime;            // imaginea vine micsorata (server3d.LATIME_VIDEO), cutiile sunt in pixeli de clip
  const g = cv.getContext('2d'), [x0, y0, x1, yj] = o.cutie.map(v => v * s), y1 = y0 + (yj - y0) * parte, H = img.height, rap = cv.width / cv.height;
  let h = Math.min(Math.max(y1 - y0, (x1 - x0) / rap) * 1.15, H), w = Math.min(h * rap, img.width); h = w / rap;
  const a = Math.min(Math.max((x0 + x1) / 2 - w / 2, 0), img.width - w), b = Math.min(Math.max((y0 + y1) / 2 - h / 2, 0), H - h), k = cv.width / w;
  const ia = (dst, sx, sy, sw, sh, dx, dy, dw, dh) => {      // img e cu susul in jos
    dst.save(); dst.translate(0, dy + dh); dst.scale(1, -1); dst.drawImage(img, sx, H - sy - sh, sw, sh, dx, 0, dw, dh); dst.restore(); };
  ia(g, a, b, w, h, 0, 0, cv.width, cv.height);
  if (CU_FETE) return;
  const [cx, cy, q] = o.cap.map(v => v * s), m = q * 1.15;     // fata, pixelata, ca in privacy.py
  ia(mic.getContext('2d'), cx - m, cy - m, 2 * m, 2 * m, 0, 0, 9, 9);
  g.save(); g.beginPath(); g.arc((cx - a) * k, (cy - b) * k, m * k, 0, 7); g.clip(); g.imageSmoothingEnabled = false;
  g.drawImage(mic, (cx - a - m) * k, (cy - b - m) * k, 2 * m * k, 2 * m * k); g.restore();
}
let tClip = 0, istoric = [];       // istoricul tine cat sta deschis tabul, si cand se schimba stream-ul
try { istoric = JSON.parse(sessionStorage.getItem('istoric2')) ?? []; } catch { }
function randIstoric(h) {
  const e = document.createElement('li'), im = new Image(), p = document.createElement('div');
  const b = document.createElement('b'), s = document.createElement('span'), q = document.createElement('span');
  im.src = h.poza; im.alt = ''; b.textContent = `Nr. ${h.nr}`; s.textContent = `${h.ora} · ${ro(h.sec, 1)} s`; q.textContent = h.stream;
  p.append(b, s, q); e.title = h.motiv; e.append(im, p); $('ist').prepend(e);
}
function scrieIstoric() {
  $('nrist').textContent = istoric.length || '';
  $('fara').hidden = istoric.length > 0;
  try { sessionStorage.setItem('istoric2', JSON.stringify(istoric)); } catch { }
}
function inIstoric(nr, f) {
  f.e.remove(); fise.delete(nr);
  // video-ul demo se reia: aceeasi faza nu se scrie de doua ori
  const stream = calib.clipuri[calib.ales], [x0, y0, x1, y1] = f.o.cutie, x = (x0 + x1) / 2, y = (y0 + y1) / 2;
  const acelasi = istoric.slice(-15).find(h => h.nr === nr && h.stream === stream && performance.timeOrigin + f.t0 - h.sf < 15000);
  if (acelasi) {                                           // pierdut o clipa si regasit: acelasi rand, durata se aduna
    acelasi.sec += (f.t - f.t0) / 1000; acelasi.sf = performance.timeOrigin + f.t;
    $('ist').children[istoric.length - 1 - istoric.indexOf(acelasi)].querySelector('span').textContent = `${acelasi.ora} · ${ro(acelasi.sec, 1)} s`;
    return scrieIstoric();
  }
  if (istoric.some(h => h.stream === stream && Math.abs(h.tc - f.tc) < 1.2 && Math.hypot(h.x - x, h.y - y) < Math.max(x1 - x0, 120))) return;
  const h = { nr, stream, x, y, tc: f.tc, ora: f.ora, sec: Math.max((f.t - f.t0) / 1000, .1), sf: performance.timeOrigin + f.t, motiv: f.o.motiv, poza: f.poza };
  istoric.push(h);
  if (istoric.length > 60) { istoric.shift(); $('ist').lastChild.remove(); }
  randIstoric(h); scrieIstoric();
}
const poza = document.createElement('canvas'); poza.width = 132; poza.height = 160;
function fasii(img, oameni) {
  const t = performance.now();
  for (const o of oameni) {
    let f = fise.get(o.nr);
    if (!f) {
      if (fise.size >= 6) continue;                        // oamenii vin in ordinea scorului
      const e = document.createElement('figure'), cv = document.createElement('canvas'), p = document.createElement('figcaption');
      const b = document.createElement('b'), s = document.createElement('span');
      cv.width = 330; cv.height = 400; b.textContent = o.nr; p.append(b, s); e.append(cv, p); $('fasii').append(e);
      fise.set(o.nr, f = { e, cv, s, t0: t, tc: tClip, varf: 0, ora: new Date().toLocaleTimeString('ro-RO') });
    }
    f.t = t; f.s.textContent = o.motiv; decupeaza(f.cv, img, o);
    if (o.scor > f.varf) {                                 // in istoric ramane cadrul cel mai agitat
      f.varf = o.scor; f.o = o; poza.getContext('2d').drawImage(f.cv, 0, 0, 132, 160); f.poza = poza.toDataURL('image/jpeg', .75);
    }
  }
  for (const [nr, f] of fise) if (t - f.t > 450) inIstoric(nr, f);
}
function panouStanga() {
  const r = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  r.setPixelRatio(DPR * scara);
  render.domElement.after(r.domElement);
  const sc = new THREE.Scene(), tex = new THREE.Texture();
  tex.colorSpace = THREE.SRGBColorSpace; tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter;
  sc.background = new THREE.Color(0x0b0f18);                              // pana vine clipul
  const mat = new THREE.ShaderMaterial({
    uniforms: uniforme, transparent: true, depthTest: false, side: THREE.DoubleSide,
    vertexShader: `varying vec2 m; uniform vec2 dim; void main(){ m = position.xy;
      gl_Position = projectionMatrix * viewMatrix * vec4(m.x - dim.x*.25, ${NIVEL_LICHID.toFixed(3)}, m.y - dim.y*.25, 1.); }`,
    fragmentShader: COMUN + FIR + `varying vec2 m; void main(){
      vec4 v; vec2 g; citeste(m, v, g);
      vec2 u = material(m);
      float l = max(fir(u, .61, .9) * .5 * (1. - rar), fir(u, 3.05, 1.6)), umbra = fir(u, 3.05, 6.) * .35, zona = smoothstep(RHO0, 1., v.x);
      float a = max(l * .8, umbra);                                       // doar plasa, cu umbra ca sa se vada si pe haine albe
      gl_FragColor = vec4(vec3(smoothstep(0., .3, l)), a * plasa * zona);
      #include <colorspace_fragment>
    }`,
  });
  const strat = document.createElement('canvas'), g2 = strat.getContext('2d'); strat.id = 'strat';
  r.domElement.after(strat);
  let globuri = [], oameni = [];                        // [x, y, raza] in pixeli de clip
  const inel = new THREE.Mesh(cerc.geometry, cerc.material); inel.frustumCulled = false; inel.renderOrder = 2;
  sc.add(inel);
  let plasa = null;
  const arataPuncte = (d) => {         // d.xy: Float32Array [x0, y0, ...] de la legatura.js
    globuri = [];
    for (let i = 0; i < d.xy.length; i += 2) {
      P3.set(d.xy[i] - nx / 4, NIVEL_LICHID, d.xy[i + 1] - ny / 4).applyMatrix4(camera.matrixWorldInverse);
      const raza = Math.min(Math.max(260 / -P3.z, 11), 18) * calib.latime / 1920;
      P3.applyMatrix4(camera.projectionMatrix);
      globuri.push([(P3.x * .5 + .5) * calib.latime, (.5 - P3.y * .5) * calib.inaltime, raza]);
    }
  };
  const self = {
    render: r, strat, detectii: [], tClip: 0,
    suspecti(d) { tClip = d.tc; globuri = d.capete.map(([x, y, q]) => [x, y, Math.min(Math.max(q * .45, 9), 26)]); oameni = d.oameni; },
    plasa(geo) { if (plasa) sc.remove(plasa); plasa = new THREE.Mesh(geo, mat); plasa.frustumCulled = false; plasa.renderOrder = 1; sc.add(plasa); puneCamera(); },
    imagine({ t, bmp }) {        // ultimul cadru decodat de legatura.js (rasturnat, pentru textura); vine din aplica()
      tex.image?.close?.(); tex.image = bmp; tex.flipY = false; tex.needsUpdate = true; sc.background = tex;
      self.tClip = t;
      // detectiile cadrului aratat, nu ultimele sosite: raman lipite de capete
      let bun = null;
      for (const d of self.detectii) if (!bun || Math.abs(d.t - t) < Math.abs(bun.t - t)) bun = d;
      self.detectii = self.detectii.filter(d => Math.abs(d.t - t) < 3);
      if (bun && !calib.zoom) arataPuncte(bun);
    },
    deseneaza() {
      if (!tex.image && !calib.zoom && self.detectii.length && nx) { arataPuncte(self.detectii.at(-1)); self.detectii.length = 0; }
      if (nx || calib.zoom) {
        const g0 = performance.now();
        MS.gpu(r); r.render(sc, camera); MS.gpu(r, 'panou video');
        MS.desenat(g0);
      }
      const dpr = r.getPixelRatio(), w = r.domElement.width, h = r.domElement.height, k = w / calib.latime;
      if (strat.width !== w || strat.height !== h) { strat.width = w; strat.height = h; }
      g2.clearRect(0, 0, w, h);
      const faza = performance.now() / 70 + 20;
      if (arata.capete) for (const [x, y, q] of globuri) {
        if (x < -20 || y < -20 || x > calib.latime + 20 || y > calib.inaltime + 20) continue;
        const m = q * k * 1.25, f = ((faza + x) | 0) % 36;
        g2.drawImage(m < 13 * dpr ? GLOB_MIC : GLOB, (f % 6) * 64, ((f / 6) | 0) * 64, 64, 64, x * k - m, y * k - m, 2 * m, 2 * m);
      }
      g2.lineWidth = 3 * dpr; g2.strokeStyle = '#ff2d3f'; g2.font = `600 ${13 * dpr}px "Segoe UI",sans-serif`;
      for (const o of oameni) {
        const [a, b, c, e] = o.cutie.map(v => v * k);
        g2.strokeRect(a, b, c - a, e - b);
        g2.fillStyle = '#0a0d16'; g2.fillRect(a - 1.5 * dpr, b - 20 * dpr, 16 * dpr + g2.measureText(o.nr).width, 20 * dpr);
        g2.fillStyle = '#fff'; g2.fillText(o.nr, a + 6 * dpr, b - 5 * dpr);
      }
      if (calib.zoom && tex.image) fasii(tex.image, oameni);
    },
  };
  return self;
}

const scaraDens = r => r < 1 ? r * .02 : r < 2 ? .02 + (r - 1) * .02 : r < 4 ? .04 + (r - 2) * .03 : .1 + Math.min((r - 4) / 3, 1) * .1;   // 0, 1, 2, 4, 7
// ------------------------------------------------------------------ legatura cu serverul
// Grilele vin de la legatura.js ca (antet, {nume: Float32Array}); restul ca obiectul din JSON.
let ultimT = 0, ultimMesaj = 0;
const primeste = {
  field(a, g) {
    if (!g.densitate) return;
    pune(g.densitate, 0, a.ny, a.nx); balti();
    if (a.t < ultimT - 1) { $('alerte').replaceChildren(); zone = []; urme.clear(); }   // clipul a reinceput
    ultimT = a.t;
    $('stare').style.opacity = 0;
  },
  presiune(a, g) {
    if (g.risc) { risc = g.risc; riscNx = a.nx; }
    if (!calib?.sus) return g.presiune && pune(g.presiune, 1, a.ny, a.nx);
    // multime rara, filmata de sus: presiunea are sens abia de pe la 4 oameni/m2, deci culoarea arata densitatea
    for (let o = 0; nou && o < nou.length; o += 4) nou[o + 1] = scaraDens(nou[o]);
  },
  flow(a, g) { if (g.vx && g.vy) { pune(g.vx, 2, a.ny, a.nx); pune(g.vy, 3, a.ny, a.nx); } },
  calib: porneste,
  reincarca() { for (const [nr, f] of fise) inIstoric(nr, f); location.reload(); },
  suspecti(d) { stanga?.suspecti(d); },
  points(d) {
    puncte(d.xy);
    for (const { id, x, y } of d.tracks ?? []) {
      const u = urme.get(id);
      if (u && Math.hypot(u.tx - x, u.ty - y) < 1.5) Object.assign(u, { tx: x, ty: y, t: performance.now() });
      else urme.set(id, { x, y, tx: x, ty: y, t: performance.now(), drum: [], pus: 0 });
    }
  },
  alerts: alerta,
};
// Ce vine de la legatura.js asteapta aici pana la urmatorul cadru desenat, care il aplica (aplica(), in bucla).
// Din cadre si grile conteaza doar ultimul; alertele, calibrarea si restul se aplica toate, in ordine.
const INLOCUIBILE = ['field', 'presiune', 'flow', 'points', 'suspecti'];   // in ordinea asta se aplica
const ultime = new Map(), siruri = [];
let cadruNou = null;
const legatura = new Worker('/legatura.js');
legatura.onmessage = e => {
  const m = e.data, acum = performance.now();
  ultimMesaj = acum;
  if (m.tip === 'pong') return MS.pong(m);
  if (m.tip === 'sarit') return MS.sarit(m.mom);
  if (m.tip === 'cadru') {
    if (!stanga) return m.bmp.close();
    if (cadruNou) { cadruNou.bmp.close(); MS.inlocuit(cadruNou.rec); }
    m.rec = MS.cadru(m, acum); cadruNou = m;
    return;
  }
  if (m.canal === '_server') return MS.control(m.canal, m.date);
  m.rec = MS.mesaj(m, acum);
  if (m.canal === 'points') stanga?.detectii.push(m.date);      // pentru potrivirea cu cadrul le pastram pe toate
  if (INLOCUIBILE.includes(m.canal)) {
    if (ultime.has(m.canal)) MS.inlocuit(ultime.get(m.canal).rec);
    ultime.set(m.canal, m);
  } else siruri.push(m);
};
legatura.postMessage({ masoara: MS.activ,
  url: MS.url(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws${CLIP ? '?clip=1' : ''}`) });
function aplica() {
  const una = m => {
    const a0 = performance.now();
    try { m.tip === 'grila' ? primeste[m.canal]?.(m.antet, m.grile) : primeste[m.canal]?.(m.date); }
    catch (err) { console.error(`mesaj ${m.canal}`, err); }      // un mesaj stricat nu opreste desenarea
    MS.aplicat(m.rec, a0);
  };
  for (const m of siruri.splice(0)) una(m);
  for (const k of INLOCUIBILE) { const m = ultime.get(k); if (m) { ultime.delete(k); una(m); } }
  if (cadruNou && stanga) { const m = cadruNou; cadruNou = null; stanga.imagine(m); MS.pus(m.rec); }
}

// ------------------------------------------------------------------ bucla
const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P3 = new THREE.Vector3(), OY = new THREE.Vector3(0, 1, 0);
const alb = new THREE.Color('#bfe0ff'), tmp = new THREE.Color();
let inainte = performance.now(), vRho = 0, vP = 0;
const scris = {};
function scrie(id, s) { if (scris[id] !== s) { scris[id] = s; $(id).textContent = s; } }   // DOM-ul doar cand se schimba cifra
function cadru(t) {
  requestAnimationFrame(cadru);
  const inceput = performance.now();
  MS.bucla(t);
  adapteaza(t, t - inainte);
  aplica();                            // ce a venit de la ultimul cadru: doar ultimele grile si ultima imagine
  MS.parte('mesaje');
  const dt = Math.min((t - inainte) / 1000, 0.1); inainte = t;
  uniforme.timp.value += dt;
  uniforme.plasa.value += ((arata.plasa ? 1 : 0) - uniforme.plasa.value) * (1 - Math.exp(-dt * 6));
  if (!calib) { orbita.autoRotate = arata.rotire && t - atins > 6000; orbita.update(dt); }
  if (nx) {
    // doua filtre unul dupa altul: datele vin la 10 Hz, dar miscarea nu are nicio smucitura la 60+ fps
    const a = 1 - Math.exp(-dt / 0.22);
    let mr = rhoReal, mp = 0;
    for (let i = 0; i < acum.length; i++) {
      mijloc[i] += (nou[i] - mijloc[i]) * a;
      acum[i] += (mijloc[i] - acum[i]) * a;
    }
    for (let i = 0; i < nou.length; i += 4) { mp = Math.max(mp, nou[i + 1]); }
    textura.needsUpdate = true;
    strange(treceri); treceri = 10;
    vRho += (mr - vRho) * a; vP += (mp - vP) * a;
    scrie('vrho', ro(vRho, 1)); $('vrho').classList.toggle('peste', vRho >= 4);
    if (calib?.sus) { let vii = 0; for (const c of capete) vii += c.viu; scrie('vp', String(vii)); }
    else { scrie('vp', ro(vP, 3)); $('vp').classList.toggle('peste', vP >= 0.02); }
    MS.parte('netezire + plasă');

    const ap = 1 - Math.exp(-dt / 0.25);
    capete = capete.filter(c => c.viu || c.s > 0.02);
    let n = 0;
    const apare = 1 - Math.exp(-dt * 5), mat = perle.instanceMatrix.array;
    for (const c of capete) {
      const dx = (c.tx - c.x) * ap, dy = (c.ty - c.y) * ap, v = Math.hypot(dx, dy) / Math.max(dt, 1e-3);
      c.x += dx; c.y += dy;
      const rho = rhoLa(c.x, c.y);
      if (v > 0.01) {          // omul impinge lichidul in fata si lasa un gol in spate
        const f = Math.min(v, 0.6) * (2.5 + 2.2 * Math.min(rho, 7)) * dt, l = 0.16 / (v * Math.max(dt, 1e-3));
        impinge(c.x + dx * l, c.y + dy * l, f); impinge(c.x - dx * l, c.y - dy * l, -f);
      }
      c.s += ((c.viu && arata.capete ? 1 : 0) - c.s) * apare;
      if (c.s < 0.02) continue;
      // matricea de scara + pozitie scrisa direct (ca M.makeScale().setPosition(), fara apelurile pe fiecare om)
      const o = 16 * n++;
      mat[o] = mat[o + 5] = mat[o + 10] = c.s; mat[o + 15] = 1;
      mat[o + 12] = c.x - nx / 4; mat[o + 13] = sus(c.x, c.y, rho) + 0.04; mat[o + 14] = c.y - ny / 4;
    }
    pasUnde(dt);
    perle.count = n; perle.instanceMatrix.needsUpdate = true;
    MS.parte('perle + valuri');

    if (arata.sageti) {
      n = 0;
      for (let j = 0.75; j < ny / 2; j += 1.5) for (let i = 0.75; i < nx / 2; i += 1.5) {
        const [rho, , vx, vy] = citeste(i, j), v = Math.hypot(vx, vy);
        const l = rho < 0.6 ? 0 : Math.min(v * 11, 2.4);
        Q.setFromAxisAngle(OY, Math.atan2(vx, vy));
        sageti.setMatrixAt(n++, M.compose(P3.set(i - nx / 4, sus(i, j) + 0.3, j - ny / 4), Q, S.set(2 * Math.min(1, l * 4), 2 * Math.min(1, l * 4), l)));
      }
      sageti.instanceMatrix.needsUpdate = true;
    }

    fluxuri.visible = arata.flux;
    if (arata.flux) urmeazaFlux(dt);
    trasee.visible = arata.trasee;
    const siruri = [];
    for (const [id, u] of urme) {
      if (t - u.t > 2000) { urme.delete(id); continue; }
      u.x += (u.tx - u.x) * ap; u.y += (u.ty - u.y) * ap;
      if (t - u.pus > 110) { u.drum.push([u.x, u.y]); u.pus = t; if (u.drum.length > 90) u.drum.shift(); }
      if (!arata.trasee || siruri.length >= 40) continue;
      const s = [...u.drum, [u.x, u.y]];
      siruri.push(s.map(([x, y], i) => { const k = i / s.length; return [x, y, 0.02 + 0.07 * k, alb.r * 1.5, alb.g * 1.5, alb.b * 1.5, k * k]; }));
    }
    if (arata.trasee) scriePanglica(trasee, siruri);

    const inele = []; let varf = null;
    for (const z of zone) {
      const viu = t - z.vazut < 6500;                        // motorul repeta alerta la 5 s
      z.a += ((viu ? 1 : 0) - z.a) * (1 - Math.exp(-dt * 3));
      for (const [k, kt] of [['x', 'tx'], ['y', 'ty'], ['r', 'tr']]) z[k] += (z[kt] - z[k]) * (1 - Math.exp(-dt * 1.5));
      tmp.set(RISC[z.sev]?.[1] ?? '#fff');
      const puls = 1.3 + 0.5 * Math.sin(t / 380), r = z.r + 0.35;
      inele.push(Array.from({ length: 131 }, (_, i) => { const u = i / 128 * 2 * Math.PI;
        return [z.x + r * Math.cos(u), Math.max(z.y + r * Math.sin(u), 0.35), 0.08, tmp.r * puls, tmp.g * puls, tmp.b * puls, z.a]; }));
      if (viu && (!varf || z.sev > varf.sev)) varf = z;
    }
    zone = zone.filter(z => z.a > 0.02 || t - z.vazut < 6500);
    scriePanglica(cerc, inele);
    const e = $('eticheta');
    if (varf) {
      P3.set(varf.x - nx / 4, sus(varf.x, varf.y) + 1.6, varf.y - ny / 4).project(camera);
      e.textContent = varf.tip === 'conflict' ? 'Conflict, de verificat' : RISC[varf.sev][0];
      e.style.setProperty('--c', RISC[varf.sev][1]);
      e.style.transform = `translate(${cutie.x + (P3.x * .5 + .5) * cutie.w}px,${cutie.y + (-P3.y * .5 + .5) * cutie.h}px) translate(-50%,-50%)`;
    }
    e.style.opacity = varf ? 1 : 0;
    if (t - ultimMesaj > 3000) { $('stare').textContent = 'Nu mai vin date. Reîncerc…'; $('stare').style.opacity = 1; }
    MS.parte('linii, trasee, alerte');
  }
  MS.gpu(render); compozitor.render(dt); MS.gpu(render, 'fluid');
  MS.parte('render fluid');
  stanga?.deseneaza();
  MS.parte('panou video');
  if (planul && nx) { planul.pas(t, vRho); planul.deseneaza(t); MS.parte('plan + grafic'); }
  lucru = performance.now() - inceput;
}
requestAnimationFrame(cadru);
