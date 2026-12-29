// Desktop-owned Pan & James engine for the Windows overlay.
// windows.rs injects this file after punch_variants.js; index.html stays untouched.
(() => {
  const BASE_SCALE = 1.1;   // medium, near the approved picker showcase scale; sizes scale 0.7 / 1 / 1.4 around the click point
  const SCALES = {small: .7, medium: 1, large: 1.4};
  const CANVAS_W = 640, CANVAS_H = 560;   // local overlay canvas, same footprint as Original Punch
  const BASE_ANCHOR = [240, 270];

  function install() {
    if (window.__mcPanJamesInstalled) return;
    if (typeof window.draw !== 'function' || typeof window.update !== 'function' ||
        typeof window.__mcSettings !== 'function' || typeof window.startScroll !== 'function') return;
    window.__mcPanJamesInstalled = true;

    const appCv = cv;                 // the overlay canvas owned by index.html
    const appPet = pet;               // app-level pointer position (CSS px in the overlay viewport)
    const appGoal = goal;
    const appSettings = settings;
    const realDoc = document;
    const el = tag => realDoc.createElement(tag);
    const canvasProxy = {
      get width() { return appCv.width; },
      get height() { return appCv.height; },
      getContext(type) { return appCv.getContext(type); }
    };
    const parts = {cv: canvasProxy, bg: el('canvas'), state: el('p'), tabs: el('div'), options: el('div'), moves: {addEventListener: (_, fn) => { parts.press = fn; }}};
    const page = {getElementById: id => parts[id]};
    const handlers = {};
    const on = (type, fn) => { (handlers[type] ||= []).push(fn); };
    const room = {__viewport: () => [innerWidth, innerHeight, devicePixelRatio]};

    (function (document, window, innerWidth, innerHeight, devicePixelRatio, addEventListener, requestAnimationFrame, location, localStorage) {

{
const cv = document.getElementById('cv'), bg = document.getElementById('bg'), label = document.getElementById('state');
let g = cv.getContext('2d');
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;

// ---- maths, shared with Monkey Cursor. x = his side, y = up, z = the way he faces ----
const {sin, cos, PI, hypot, min, max} = Math;
const mix = (a, b, t) => a + (b - a) * t, mix3 = (a, b, t) => a.map((v, i) => mix(v, b[i], t));
const ease = t => { t = min(1, max(0, t)); return t * t * (3 - 2 * t); };
const add = (a, b) => a.map((v, i) => v + b[i]);
const wrap = a => Math.atan2(sin(a), cos(a));
const PITCH = .34;
let cam;   // {yaw, roll, pivot, shift}
function turn([x, y, z]) {   // rotate a direction into the view: right, up, towards you
  const r = cam.roll, x1 = x * cos(r) - y * sin(r), y1 = x * sin(r) + y * cos(r);
  const x2 = x1 * cos(cam.yaw) + z * sin(cam.yaw), d = z * cos(cam.yaw) - x1 * sin(cam.yaw);
  return [x2, y1 * cos(PITCH) - d * sin(PITCH), d * cos(PITCH) + y1 * sin(PITCH)];
}
function unturn([x, y, d]) {
  const y1 = y * cos(PITCH) + d * sin(PITCH), d1 = d * cos(PITCH) - y * sin(PITCH);
  const x1 = x * cos(cam.yaw) - d1 * sin(cam.yaw), z = x * sin(cam.yaw) + d1 * cos(cam.yaw), r = cam.roll;
  return [x1 * cos(r) + y1 * sin(r), -x1 * sin(r) + y1 * cos(r), z];
}
function bend(a, b, l1, l2, hint) {   // where the elbow or knee goes
  const v = b.map((n, i) => n - a[i]), len = hypot(...v) || 1, d = min(len, l1 + l2 - .01), u = v.map(n => n / len);
  const along = (l1 * l1 - l2 * l2 + d * d) / (2 * d), out = Math.sqrt(max(0, l1 * l1 - along * along));
  const dot = hint[0] * u[0] + hint[1] * u[1] + hint[2] * u[2], h = hint.map((n, i) => n - dot * u[i]), hl = hypot(...h) || 1;
  return [a.map((n, i) => n + u[i] * along + h[i] / hl * out), a.map((n, i) => n + u[i] * d)];
}


// each animal has its own camera; off puts him in his place on the ground
const view = p => { const q = turn([p[0], p[1] - cam.pivot, p[2]]); return [q[0] + cam.off[0], q[1] + cam.pivot * cos(PITCH) + cam.off[1], q[2] + cam.pivot * sin(PITCH) + cam.off[2]]; };
const place = (x, y) => [x, -y, y / Math.tan(PITCH)];   // a step down the screen is a longer step towards you
const spotFor = ([x, y], d) => add(unturn([x - cam.off[0], y - cam.pivot * cos(PITCH) - cam.off[1], d - cam.pivot * sin(PITCH) - cam.off[2]]), [0, cam.pivot, 0]);

// ---- drawing: every part goes in a list, then far to near ----
let parts;
const part = (d, fn) => { const own = cam; parts.push([d, () => { cam = own; fn(); }]); };
function disc(q, r, col) { g.fillStyle = col; g.beginPath(); g.arc(q[0], -q[1], r, 0, 7); g.fill(); }
function line(qs, w, col, solid) {
  g.strokeStyle = col; g.lineWidth = w; g.lineCap = g.lineJoin = 'round'; g.beginPath();
  qs.forEach((q, i) => i ? g.lineTo(q[0], -q[1]) : g.moveTo(q[0], -q[1])); g.stroke();
  if (solid) { g.fillStyle = col; g.fill(); }
}
const bone = (ps, w, col, lift) => boneAt(ps.map(view), w, col, lift);
function boneAt(q, w, col, lift = 0) { part(q.reduce((s, p) => s + p[2], 0) / q.length + lift, () => line(q, w, col)); }
const ball = (p, r, col, lift) => ballAt(view(p), r, col, lift);
function ballAt(q, r, col, lift = 0) { part(q[2] + lift, () => disc(q, r, col)); }


const ring = (x, y, rx, ry = rx) => Array.from({length: 20}, (_, i) => [x + rx * cos(i * PI / 10), y + ry * sin(i * PI / 10)]);
const arc = (x, y, w, h) => Array.from({length: 9}, (_, i) => [x + w * (i / 4 - 1), y - h * (1 - (i / 4 - 1) ** 2)]);
const axes = (nod, tilt) => [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(([u, v, w]) => {
  const y = v * cos(nod) - w * sin(nod), z = v * sin(nod) + w * cos(nod);
  return turn([u * cos(tilt) - y * sin(tilt), u * sin(tilt) + y * cos(tilt), z]);
});
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = v => { const n = hypot(...v) || 1; return v.map(c => c / n); };
const square = (up, front) => { const Y = unit(up), X = unit(cross(Y, front)); return [X, Y, cross(X, Y)]; };
function painter(q, r, [X, Y, Z]) {
  const at = (u, v, w) => X.map((_, i) => u * X[i] + v * Y[i] + w * Z[i]);
  const put = (u, v, w) => { const t = at(u, v, w); return [q[0] + t[0] * r, q[1] + t[1] * r, t[2]]; };
  const paint = (pts, col, w) => {
    let seen = 0;
    const s = pts.map(([u, v]) => {
      const t = at(u, v, Math.sqrt(max(0, 1 - u * u - v * v)));
      if (t[2] > 0) seen++; else { const n = hypot(t[0], t[1]) || 1; t[0] /= n; t[1] /= n; }
      return [q[0] + t[0] * r, -(q[1] + t[1] * r)];
    });
    if (!seen || (w && seen < s.length)) return;
    g.beginPath();
    if (w) { s.forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.strokeStyle = col; g.lineWidth = w; g.lineCap = 'round'; g.stroke(); return; }
    s.forEach((p, i) => { const n = s[(i + 1) % s.length], m = [(p[0] + n[0]) / 2, (p[1] + n[1]) / 2]; i ? g.quadraticCurveTo(...p, ...m) : g.moveTo(...m); });
    const n = s[1]; g.quadraticCurveTo(...s[0], (s[0][0] + n[0]) / 2, (s[0][1] + n[1]) / 2);
    g.fillStyle = col; g.fill();
  };
  return {q, put, paint, front: at(0, 0, 1)[2]};
}

const poly = (pts, col) => { const q = pts.map(view); g.fillStyle = g.strokeStyle = col; g.lineWidth = 2; g.lineJoin = 'round'; g.beginPath(); q.forEach((p, i) => i ? g.lineTo(p[0], -p[1]) : g.moveTo(p[0], -p[1])); g.closePath(); g.fill(); g.stroke(); };
const stroke = (pts, w, col) => line(pts.map(view), w, col);
function hoop(c, u, v, w, col) {   // a band round the body: only the side towards you is drawn
  const at = a => c.map((n, i) => n + u[i] * cos(a) + v[i] * sin(a)), out = a => turn(u.map((n, i) => n * cos(a) + v[i] * sin(a)))[2];
  for (let i = 0; i < 40; i++) { const a = i * PI / 20, b = a + PI / 20; if (out(a + PI / 40) > 0) stroke([at(a), at(b)], w, col); }
}
// one soft curve, full at the top and slimmer at the end. skin(t) gives [colour, shade] along it
function limb(ps, radii, skin, lift1 = 0, lift2 = 0, deep) {
  const [a, b, c] = ps.map(view), k = b.map((v, i) => v * 1.5 - (a[i] + c[i]) / 4), N = 20;
  const at = Array.from({length: N + 1}, (_, i) => { const t = i / N, u = 1 - t; return a.map((v, j) => u * u * v + 2 * u * t * k[j] + t * t * c[j]); });
  const r = i => i < N / 2 ? mix(radii[0], radii[1], i / N * 2) : mix(radii[1], radii[2], i / N * 2 - 1);
  const shade = i => 1.4 * ease((i / N - .1) / .45);
  const half = (from, to, d) => [0, 1].forEach(lit => part(d + lit * .3, () => {
    for (let i = max(0, from - lit * 5); i < min(N, to + lit * 3); i++) { const up = lit * shade(i + .5) * (from && deep === undefined ? ease((i - from + 5) / 8) : 1); line([at[i], at[i + 1]].map(q => [q[0], q[1] + up]), r(i) + r(i + 1) - up * 2 - (lit || shade(i + .5) > .4 ? 0 : 1.5), skin(i / N)[1 - lit]); }
  }));
  if (deep !== undefined) return half(0, N, deep);
  half(0, N / 2, (a[2] + b[2]) / 2 + lift1); half(N / 2, N, (b[2] + c[2]) / 2 + lift2);
}

// ---- colours ----
const HAIR = '#2a201c', HAIRD = '#1b1411', FACE = '#d9a27c', MUZ = '#f5cfae', EAR = '#e0a985', EARD = '#c4835f', PALM = '#b27c5e', INK = '#1f120b';
const SHIRT = '#cfe3f6', SHIRTD = '#aac6e0', DENIM = '#3d659c', DENIMD = '#2f5080', CUFF = '#a9c0dc', STITCH = '#e6c98d', PINK = '#ea4c86', PINKD = '#c93570', BAG = '#a75f35', BAGD = '#84461f';
const COAT = '#fffaf2', COATD = '#dfd3c1', ROSE = '#f1b8ac', STRAP = '#2b2b31', LEAD = '#2f6fe0', LEADL = '#7eaaf5';

// ---- state, in his own units: the page is S times bigger ----
let W = 0, H = 0, S = 1, DPR = 1, baseScale = 1;
const SPOT = [-52, -96], ANCHOR = [240, 270];   // click point from feet; ANCHOR is the click point inside the local overlay canvas
const FLAT = sin(PITCH);   // how much a circle on the ground is squashed
const pet = {x: 0, y: 0, vx: 0, vy: 0, yaw: -.2, walk: 0, step: 0, rest: 0, tap: 9, hand: 1, spin: 0, run: 0, up: 0};
const dog = {x: 95, y: 5, vx: 0, vy: 0, yaw: -.4, walk: 0, step: 0, sit: 0, lie: 0, side: 1, from: [0, 0], ring: 0, bag: PI};
const goal = {x: 0, y: 0, slow: true, tap: false};
const file = {x: 0, y: 0, grab: null, got: false}, FW = 40, FH = 48;
const log = {roll: 0, way: 1};
let tug = null, tugFor = 0;   // where James lies while the button is held and dragged. tugFor: seconds left when the demo button started it
let idle = 0, clock = 0, lap = 0, pace = 150, hold = '', act = '', busy = 0, style = 'lead', moving = false;
const STYLES = ['lead', 'ride', 'lazy']; let walkModes = ['lazy', 'ride', 'gallop'], mode = '', walkIndex = -1;
const LASTS = {paw: .85, clap: .95, up: 1.9, down: 1.8, mute: 4.1, dizzy: 3.6, log: .9, wake: 1.2};
const SCENES = [[3.5, 'pet'], [8.5, ''], [10, 'yawn'], [11.6, '']], ASLEEP = 12;   // what they do while the mouse is still
const A = {}, T = {};   // for each pose: how far into it they are, 0 to 1, and the seconds since it began
for (const n of [...Object.keys(LASTS), 'load', 'pet', 'yawn', 'file', 'ride', 'lazy', 'tug']) { A[n] = 0; T[n] = 99; }
const heading = (vx, vy) => { const a = Math.atan2(vx, vy); return Math.abs(a) < 2 ? a * .72 : a; };
const toward = (v, to, d) => v + Math.sign(to - v) * min(Math.abs(to - v), d);
const during = (t, a, b, e = .2) => ease((t - a) / e) * (1 - ease((t - b) / e));
const sceneAt = t => SCENES.reduce((s, [from, name]) => t >= from ? name : s, '');
console.assert(sceneAt(0) === '' && sceneAt(4) === 'pet' && sceneAt(9) === '' && sceneAt(10.5) === 'yawn' && sceneAt(20) === '', 'idle order');
function start(name) { act = name; T[name] = 0; idle = 0; hold = ''; pet.spin = 0; if (name !== 'tap') pet.tap = 9; }
function click(button) {
  if (button === 0) { act = ''; pet.tap = 0; idle = 0; hold = ''; pet.spin = 0; return; }
  start(button === 1 ? 'clap' : 'paw'); dog.from = [dog.x - (pet.x - SPOT[0]), dog.y - (pet.y - SPOT[1])];
  if (dog.from[0] < -40) T[act] = .1;   // already on that side, so he jumps at once
}
const RING = 94;   // how far James runs round Pan while loading
const HIT = .3;   // seconds from the click until James touches the dot

function update(dt) {
  clock += dt; idle += dt;
  if (lap > 0) { lap -= dt; const a = clock * pace / 125, w = W / S, h = H / S; goal.x = w / 2 + SPOT[0] + cos(a) * min(w * .3, 170); goal.y = h * .64 + SPOT[1] + sin(a) * min(h * .1, 56); if (pace > 200 && style === 'lead') goal.x = mix(w / 2 + SPOT[0], goal.x, min(1, max(.45, (w - 330) / 200))); goal.slow = true; }
  const waking = act === 'wake' && T.wake < .85;
  const dx = goal.x - pet.x, dy = goal.y - pet.y, far = hypot(dx, dy), ox = pet.x, oy = pet.y;
  if (far > 40 && pet.rest > .9 && !still && act !== 'wake') start('wake');
  const go = waking ? 0 : file.grab && !file.got ? min(far, 900 * dt) : goal.slow ? min(far, max(pace, far > 260 ? 260 : 0) * dt) : far * (1 - Math.exp(-dt * 11));
  if (far > .01) { pet.x += dx / far * go; pet.y += dy / far * go; }
  if (goal.tap && far < 2) { goal.tap = false; click(0); }
  if (file.grab && !file.got && far < 3) file.got = true;
  if (file.got) { idle = 0; file.x = mix(file.x, pet.x - FW / 2, 1 - Math.exp(-dt * 25)); file.y = mix(file.y, pet.y - 17, 1 - Math.exp(-dt * 25)); }
  const k = 1 - Math.exp(-dt * 12);
  pet.vx = mix(pet.vx, (pet.x - ox) / dt, k); pet.vy = mix(pet.vy, (pet.y - oy) / dt, k);
  const speed = hypot(pet.vx, pet.vy);

  if (tugFor && !(tugFor = max(0, tugFor - dt))) { tug = null; goal.x = pet.x; goal.y = pet.y; }
  if (tug) { idle = 0; act = ''; }
  // which pose now? Moving ends the ones he does standing still
  if (speed > 25) { idle = 0; hold = ''; if (/up|down|mute|load/.test(act) || act === 'dizzy' && T.dizzy > 1.4) act = ''; }
  if (act && T[act] > LASTS[act]) act = '';
  busy = max(0, busy - dt);
  if (busy && !act && speed < 25 && pet.tap > .6 && !file.got) act = 'load'; else if (act === 'load' && !busy) act = '';
  if (act) idle = 0;
  const jumping = act === 'paw' || act === 'clap';
  if (speed > 45 && !moving && !act && !file.got && !tug) { moving = true; if (lap <= 0) { walkIndex = (walkIndex + 1) % walkModes.length; mode = walkModes[walkIndex]; style = mode === 'lazy' ? 'lazy' : 'ride'; } }
  if (idle > .35 || act || file.got || tug || pet.tap < .5) moving = false;
  const scene = act || file.got || tug || pet.spin || speed > 25 ? '' : hold || sceneAt(idle);
  const running = !still && pet.tap > .5 && !act && !file.got && !tug && moving && mode === 'gallop';
  const riding = moving && style === 'ride', lazy = moving && style === 'lazy' && !running;
  for (const n in A) {
    const on = n === act || n === scene || n === 'file' && file.got || n === 'ride' && riding || n === 'lazy' && lazy || n === 'tug' && !!tug;
    A[n] = toward(A[n], on ? 1 : 0, dt * (jumping || pet.tap < .5 || n === 'paw' || n === 'clap' || n === 'file' ? 10 : 5));
    if (on) T[n] = A[n] <= dt * 11 && n !== act ? 0 : T[n] + dt;
  }
  pet.tap += dt; pet.spin = max(0, pet.spin - dt);
  const onLog = act === 'log', tour = act === 'load';
  pet.walk = mix(pet.walk, still ? 0 : onLog ? .75 : tour ? .5 : waking ? 0 : tug ? .55 : ease((speed - 12) / 90), k);
  pet.step += dt * 2 * PI * (onLog ? 1.9 : tour ? 1.6 : tug ? 1.5 : min(2.7, .9 + speed / 210)) * (pet.walk > .02);
  if (onLog) log.roll -= dt * 6 * log.way;
  pet.run = toward(pet.run, running ? 1 : 0, dt * 3.5);
  const want = pet.spin ? 0 : act === 'dizzy' ? (T.dizzy > .9 && T.dizzy < 3 ? .42 : 0) : act ? 0 : hold ? (hold === 'sleep' ? 1 : .42) : idle > ASLEEP ? 1 : idle > 2 ? .42 : 0;
  pet.rest = toward(pet.rest, want, dt * (want < pet.rest ? 2.6 : act ? 3 : .75));

  // where James is, measured from Pan's feet
  let rx = dog.x - (pet.x - SPOT[0]), ry = dog.y - (pet.y - SPOT[1]);
  const asleep = pet.rest > .6, px = dog.x, py = dog.y, glide = (x, y, r) => { const e = 1 - Math.exp(-dt * r); rx = mix(rx, x, e); ry = mix(ry, y, e); };
  if (!asleep && !jumping && !tour && !onLog && Math.abs(rx) > 30) dog.side = Math.sign(rx);
  const cosy = scene === 'pet' ? 54 : 0;
  if (tug) { rx = tug.x - (pet.x - SPOT[0]); ry = tug.y - (pet.y - SPOT[1]); }
  else if (jumping) { const t = ease(T[act] / HIT); rx = mix(dog.from[0], -91, t); ry = mix(dog.from[1], 2, t) - sin(t * PI) * (dog.from[0] > -40 ? 20 : 0); dog.side = -1; }
  else if (tour) { dog.ring += dt * 4.4; glide(cos(dog.ring) * RING, sin(dog.ring) * RING * FLAT, 30); }
  else if (onLog) glide(dog.side * 78, 0, 14);
  else if (act === 'mute') glide(dog.side * (T.mute < 2.6 ? 49 : 80), 4, 9);
  else if (file.got) glide(SPOT[0] - sin(dog.yaw) * 31, 5 - cos(dog.yaw) * 10.3, 12);
  else if (riding) glide(0, 0, 17);
  else if (running) {   // he goes round Pan to get in front, never through him
    const from = Math.atan2(ry * 2, rx), to = Math.atan2(pet.vy * 2, pet.vx), by = wrap(to - from), a = from + Math.sign(by) * min(Math.abs(by), dt * 6), d = mix(hypot(rx, ry * 2), 114, 1 - Math.exp(-dt * 6));
    rx = cos(a) * d; ry = sin(a) * d / 2;
  } else if (lazy) { const d = hypot(rx, ry / FLAT) || 1, f = d > 106 ? 106 / d : 1; rx *= f; ry *= f; }
  else if (speed < 20) {
    const tx = dog.side * (asleep ? mix(86, 63, ease((pet.rest - .6) / .4)) : cosy || 86), ty = asleep ? -1 : cosy ? 0 : 5, d = hypot(tx - rx, ty - ry), m = min(d, max(120, d * 3.5) * dt);
    if (d > .01) { rx += (tx - rx) / d * m; ry += (ty - ry) / d * m; }
  } else { let d = hypot(rx, ry * 2) || 1; const f = d > 112 ? 112 / d : d < 88 ? mix(1, 88 / d, min(1, dt * 9)) : 1; rx *= f; ry *= f; }
  dog.x = pet.x - SPOT[0] + rx; dog.y = pet.y - SPOT[1] + ry;
  dog.vx = mix(dog.vx, (dog.x - px) / dt, k); dog.vy = mix(dog.vy, (dog.y - py) / dt, k);
  pet.up = ease(1 - hypot(rx, ry * 2) / 46);   // how far Pan is up on James's back
  const run = hypot(dog.vx, dog.vy);
  dog.walk = mix(dog.walk, still || jumping || lazy ? 0 : onLog ? .8 : ease((run - 10) / 70), k);
  dog.step += dt * 2 * PI * (onLog ? 2.3 : min(3.4, 1.2 + run / 170)) * (dog.walk > .02);
  const flop = act === 'dizzy' && T.dizzy > .9 && T.dizzy < 3;
  dog.sit = toward(dog.sit, lazy || act === 'mute' && T.mute < 2.7 || run < 14 && idle > .5 && !pet.spin ? 1 : 0, dt * (act === 'mute' || lazy ? 6 : 3.5)); dog.lie = toward(dog.lie, asleep || flop || tug ? 1 : 0, dt * (flop || tug ? 5 : 2));

  const s = dt * 9, spun = pet.spin ? (1 - pet.spin / 5) * 2 * PI : 0, to = Math.atan2(cos(dog.ring), sin(dog.ring));
  const aim = tug ? max(-1.35, min(1.35, Math.atan2(-rx, max(0, -ry) / FLAT + 14))) : pet.spin ? spun - .2 : tour ? to : onLog && log.way > 0 ? PI - .25 : act === 'clap' ? -.55 : pet.tap < .6 || act ? -.2 + (act === 'dizzy' && T.dizzy < .9 ? sin(clock * 7) * .5 : 0) : file.got ? max(-.9, min(.9, speed > 40 ? heading(pet.vx, pet.vy) : -.2)) : speed > 30 ? heading(pet.vx, pet.vy) : cosy ? dog.side * .3 : -.15;
  pet.yaw = wrap(pet.yaw + wrap(aim - pet.yaw) * (1 - Math.exp(-(pet.tap < .6 || jumping ? 3 : onLog ? 1.7 : 1) * s)));
  const look = tug ? (Math.sign(-rx) || 1) * 1.05 : pet.spin ? spun - .4 : tour ? wrap(Math.atan2(-sin(dog.ring), cos(dog.ring))) : jumping ? .5 : onLog ? (log.way > 0 ? PI + dog.side * .25 : -dog.side * .25) : act === 'mute' ? -dog.side * .15 : act === 'dizzy' ? -dog.side * .4 : file.got ? max(.15, min(1.1, speed > 40 ? heading(pet.vx, pet.vy) : .4)) : riding ? pet.yaw : lazy ? Math.atan2(-rx, -ry / FLAT) : pet.run > .5 ? heading(pet.vx, pet.vy) : run > 18 ? heading(dog.vx, dog.vy) : asleep ? dog.side * .95 : -dog.side * (cosy ? .15 : .4);
  dog.yaw = wrap(dog.yaw + wrap(look - dog.yaw) * (1 - Math.exp(-s * (jumping || riding || tour || onLog ? 2.2 : 1))));
  if (tour && A.load === 1) { pet.yaw = Math.atan2(rx, ry / FLAT); dog.yaw = wrap(-dog.ring); }   // no lag, or the lead would sweep through his arm
  // which side of James the bag hangs on: the one you can see, going round behind him and never past his face
  { const see = ((-dog.yaw % (2 * PI)) + 2 * PI) % (2 * PI), at = min(1.5 * PI, max(PI / 2, see)); if (Math.abs(sin(dog.yaw)) > .25 || cos(dog.yaw) < 0) dog.bag = toward(dog.bag, at, dt * 5); }
  const near = onLog ? dog.side * -log.way * 20 : rx * cos(pet.yaw) - ry * 2 * sin(pet.yaw);   // hold the lead in the hand nearer James
  const free = file.got || tug || pet.run < .1 && (!act || onLog) && !riding && !lazy;
  if (free || Math.abs(pet.hand) < 1) pet.hand = toward(pet.hand, free && (near > 12 || file.got) ? 1 : free && near < -12 ? -1 : Math.sign(pet.hand) || 1, dt * 6);
}

// ---- Pan's faces: the new ones share one simple head. px sizes are for a head 27 wide each way ----
// Pan's head, measured from the owner's picture. Units: 1 is the radius of his head, x right, y up, on a ball that turns with him
// each part people can choose. The first one is the usual Pan
const PARTS = {
  Face: [['Long', {tall: 1.24, mzUp: -.03, eyeUp: .03, eyeB: .88, smile: 1.2}], ['Short', {}], ['Original', {old: {eye: [.3, .14, .088, .105], jaw: 1, hair: 1}}], ['Round', {old: {eye: [.33, .08, .125, .16], jaw: 0, hair: 0, blush: 1}}], ['Baby', {old: {eye: [.36, .06, .115, .145], jaw: .72, hair: 1, blush: 1, smile: .3}}]],
  Mouth: [['Medium', {}], ['Small', {jawK: .84}], ['Big', {jawK: 1.17}]],
  Ears: [['Medium', {}], ['Small', {earK: .78}], ['Big', {earK: 1.2}]],
  Eyes: [['Medium', {}], ['Small', {eyeK: .82}], ['Big', {eyeK: 1.18}]],
  Hair: [['His own', {}], ['Tuft', {top: 'tuft'}], ['Wisps', {top: 'wisps'}], ['Smooth', {top: 'none'}], ['Swept', {swept: 1}]],
  Skin: [['Warm', {skin: '#e7a981', dark: '#b07150', muz: '#fbd0ae'}], ['Light', {skin: '#f0c09c', dark: '#cf9470', muz: '#fde0c6'}], ['Deep', {skin: '#c98a62', dark: '#8d5638', muz: '#ecbb92'}]],
  Fur: [['Dark brown', {fur: '#32231b', furD: '#24180f'}], ['Black', {fur: '#1f1b1c', furD: '#131011'}], ['Brown', {fur: '#573a29', furD: '#432b1d'}]]
};
const pick = Object.fromEntries(Object.keys(PARTS).map(k => [k, 0]));
const lookOf = p => Object.assign({}, ...Object.keys(PARTS).map(k => PARTS[k][p[k]][1]));
let look = lookOf(pick);
const mixCol = (a, b) => '#' + [1, 3, 5].map(i => Math.round(mix(parseInt(a.slice(i, i + 2), 16), parseInt(b.slice(i, i + 2), 16), .42)).toString(16).padStart(2, '0')).join('');
function benHead(c, nod, tilt, m) {
  if (look.old) return oldHead(c, nod, tilt, m);
  const F = look, FUR = F.fur, R = 27, psi = wrap(cam.yaw), sn = sin(psi), cs = cos(psi), o = view(c), roll = tilt + cam.roll, cr = cos(roll), sr = sin(roll), lean = nod + .17;
  const at = (u, v, w = Math.sqrt(max(0, 1 - u * u - v * v))) => { const V = v * cos(lean) - w * sin(lean), W = w * cos(lean) + v * sin(lean), x = u * cs + W * sn; return [o[0] + (x * cr + V * sr) * R, o[1] + 2 + (V * cr - x * sr) * R, W * cs - u * sn]; };
  const egg = (q, rx, ry, col, a = 0) => { g.fillStyle = col; g.beginPath(); g.ellipse(q[0], -q[1], rx * R, ry * R, roll * 1 + a, 0, 7); g.fill(); };
  // a smooth closed shape on the ball; what has turned away is held at the edge
  const rim = ([u, v]) => { const p = at(u, v); if (p[2] >= 0) return p; const d = [(p[0] - o[0]) / R, (p[1] - o[1] - 2) / R], l = hypot(...d) || 1; return [o[0] + d[0] / l * R, o[1] + 2 + d[1] / l * R, 0]; };
  const shape = (pts, col) => { if (!pts.some(p => at(...p)[2] > .05)) return; const q = pts.map(rim), n = q.length, mid = i => [(q[i][0] + q[(i + 1) % n][0]) / 2, (q[i][1] + q[(i + 1) % n][1]) / 2]; g.fillStyle = col; g.beginPath(); const s = mid(n - 1); g.moveTo(s[0], -s[1]); for (let i = 0; i < n; i++) { const e = mid(i); g.quadraticCurveTo(q[i][0], -q[i][1], e[0], -e[1]); } g.fill(); };
  const both = half => [...half, ...half.slice(1, -1).reverse().map(([u, v]) => [-u, v])];
  const stroke2 = (pts, w, col) => { const q = pts.filter(p => p[2] > .05); if (q.length > 1) line(q, w, col); };
  const spike = pts => { g.fillStyle = FUR; g.beginPath(); pts.forEach(([x, y], i) => { const X = o[0] + (x * cr + y * sr) * R, Y = o[1] + 2 + (y * cr - x * sr) * R; i ? g.lineTo(X, -Y) : g.moveTo(X, -Y); }); g.closePath(); g.lineJoin = 'round'; g.lineWidth = 1; g.strokeStyle = FUR; g.stroke(); g.fill(); };
  const E = (F.earK || 1) * 1.1;
  const ear = s => { const by = s === (sn > 0 ? -1 : 1), k = Math.sign(cs) * Math.abs(cs) ** (by ? .3 : 1.1), x = s * (1.03 + .24 * (E - 1)) * k - .12 * sn, wide = by ? 1 : .5 + .5 * Math.abs(cs), a = s * -.24 * k, q = [o[0] + (x * cr + .0 * sr) * R, o[1] + 1 + (-x * sr) * R];
    egg([q[0], q[1] - .9], .43 * E * wide, .5 * E, F.dark, -a); egg(q, .43 * E * wide, .5 * E, F.skin, -a);
    if (cs > -.25) { const d = Math.abs(k) < .5 ? 0 : s * Math.sign(k), i = [q[0] + d * .03 * R, q[1] + .01 * R]; egg(i, .3 * E * wide, .35 * E, F.dark, -a); egg([i[0] + d * -.02 * R, i[1] - .05 * R], .275 * E * wide, .31 * E, mixCol(F.skin, F.dark), -a); } };
  const J = F.jawK || 1, tall = F.tall || 1, up = F.eyeUp || 0, mz = at(0, -.75 + (F.mzUp || 0) - (J - 1) * .3, .92), muzzle = () => {
    for (let k = -2; k <= 2; k++) { const x = k * .088 * J, y = -.41 * J * tall - (Math.abs(k) < 2 ? .055 : .02); if (F.fluff !== 0) line([[mz[0] + (x * cr + (y + .1) * sr) * R, mz[1] + ((y + .1) * cr - x * sr) * R], [mz[0] + (x * cr + y * sr) * R, mz[1] + (y * cr - x * sr) * R]], .095 * R * J, F.muz); }
    egg(mz, .41 * J, .42 * J * tall, F.muz);
  };
  part(view(c)[2], () => {
    const front = cs > -.15, far = sn > 0 ? 1 : -1, over = Math.abs(sn) > .8;   // far: the ear on the side turned away
    if (!front) muzzle();
    ear(far); if (!over) ear(-far);
    for (let i = 0; i <= 8; i++) disc([o[0] + mix(0, -.55 * sr, i / 8) * R - mix(0, .06, i / 8) * sn * R, o[1] + 2 - mix(0, .55, i / 8) * cr * R], R * mix(1, .64, i / 8), FUR);
    const w = .55 + .45 * Math.abs(cs);
    for (const s of [-1, 1]) spike([[s * .8 * w, -.1], [s * .955 * w, -.28], [s * .975 * w, -.42], [s * 1.01 * w, -.57], [s * 1.05 * w, -.72], [s * .83 * w, -.65], [s * .76 * w, -.92], [s * .5 * w, -.8], [s * .5 * w, -.2]]);
    if (F.top === 'tuft') for (const [x, y] of [[-.24, 1.13], [.03, 1.25], [.3, 1.13]]) spike([[x * .5 - .13, .9], [x, y], [x * .5 + .14, .9]].map(([a, b]) => [a * w, b]));
    else if (F.top === 'wisps') for (const [x, y] of [[-.2, 1.2], [.02, 1.3], [.24, 1.19]]) spike([[x * .4 - .045, .94], [x, y], [x * .4 + .045, .94]].map(([a, b]) => [a * w, b]));
    else if (F.top !== 'none') {
      const curve = (a, b, c0) => Array.from({length: 7}, (_, i) => { const t = i / 6, k = 1 - t; return [k * k * a[0] + 2 * k * t * b[0] + t * t * c0[0], k * k * a[1] + 2 * k * t * b[1] + t * t * c0[1]]; });
      spike([[-.28, .8], ...curve([-.2, .97], [.0, 1.2], [.27, 1.22]), ...curve([.27, 1.22], [.21, 1.14], [.205, 1.07]), ...curve([.205, 1.07], [.29, 1.1], [.39, 1.095]), ...curve([.39, 1.095], [.34, 1.02], [.34, .93]), [.3, .8]].map(([x, y]) => [x * w, y]));
    }
    if (front) {
      shape(both([[0, .13 + up], [.13, .33 + up], [.35, .43 + up], [.6, .3 + up], [.78, .02 + up], [.76, -.28], [.56, -.56], [.28, -.78], [0, -.82]]), F.skin);
      shape(both([[0, -.06 + up], [.13, .1 + up], [.36, .2 + up], [.58, .12 + up], [.75, -.08 + up], [.76, -.3], [.56, -.56], [.28, -.77], [0, -.82]]), F.dark);
      if (F.swept) shape([[-.3, .62], [.1, .72], [.6, .5], [.86, .02], [.72, .0], [.46, .2 + up], [.12, .3 + up], [-.14, .36 + up]], FUR);
      const Z = (F.eyeK || 1) * (F.eyeB || 1);
      for (const s of [-1, 1]) {
        const e = at(s * .265, -.2 + up), turnW = max(.25, e[2]) ** .5; if (e[2] < .04) continue;
        const local = (x, y) => [e[0] + ((x * turnW) * cr + y * sr) * R, e[1] + (y * cr - x * turnW * sr) * R], arcs = b => line([-1, -.6, -.2, .2, .6, 1].map(t => local(t * .13, b * (1 - t * t) - b * .5)), 2.1, INK);
        if (m.swirl) { egg(e, .19 * turnW, .19, '#fff'); line(Array.from({length: 24}, (_, i) => local(cos(i * .62 + clock * 9 * s) * i * .0068, sin(i * .62 + clock * 9 * s) * i * .0068)), 1.4, INK); }
        else if (m.glad) arcs(.12); else if (m.shut > .6) arcs(-.09);
        else { egg(e, .153 * Z * turnW, .165 * Z * (1 - m.shut), '#1d100a'); if (m.shut < .3) egg(local(.05 * Z, .06 * Z), .052 * Z * turnW ** .5, .052 * Z, '#fff'); }
        const b = at(s * .45, -.475 + up); if (b[2] > .1) egg(b, .108 * max(.3, b[2]) ** .5, .068, '#f59d83');
      }
      muzzle();
      const lip = (x, y) => { const X = x * J, Y = y * J * tall, sh = .3 * J * sn * Math.sqrt(max(0, 1 - (x / .41) ** 2)), xx = X * max(.35, cs) + sh; return [mz[0] + (xx * cr + Y * sr) * R, mz[1] + (Y * cr - xx * sr) * R]; };   // drawn on the front of his mouth
      for (const s of [-1, 1]) line([lip(s * .105, .305), lip(s * .055, .235)], 1.15, '#6b3a26');
      if (m.open > .08) { const q = lip(0, -.13); egg(q, (.07 + .13 * m.open) * max(.45, cs), .04 + .16 * m.open, '#6d2f30'); egg([q[0], q[1] - .09 * m.open * R], (.05 + .07 * m.open) * max(.45, cs), .065 * m.open, '#f28d95'); }
      else line([-1, -.75, -.5, -.25, 0, .25, .5, .75, 1].map(t => lip(t * .22 * (F.smile || 1), -.215 + .115 / tall ** 1.6 * t * t)), 1.15, '#6b3a26');
    }
    if (over) ear(-far);
  });
}

// ---- the three faces from before, on their own head ----
const MASK = [[[0, .3], [.17, .5], [.42, .52], [.65, .28], [.67, -.05], [.58, -.4], [.35, -.68], [0, -.78]], [[0, .3], [.14, .44], [.34, .47], [.52, .36], [.6, .12], [.56, -.2], [.4, -.5], [0, -.62]]];
function oldHead(c, nod, tilt, m) {   // m: shut, open, swirl and glad, each 0 to 1
  const L = look, plain = L.skin === '#e7a981', big = L.jawK || 1, e0 = L.old.eye, z = L.eyeK || 1, hue = plain ? {face: FACE, muz: MUZ, ear: EAR, rim: EARD} : {face: L.skin, muz: L.muz, ear: L.skin, rim: L.dark},
    F = {...L.old, eye: [e0[0], e0[1], e0[2] * z, e0[3] * z], ...(L.top === 'tuft' && {hair: 0}), ...(L.top === 'wisps' && {hair: 0, wisps: 1}), ...(L.top === 'none' && {bald: 1}), part: L.swept}, r = 27, h = painter(view(c), r, axes(nod, tilt)), f = h.front, wide = .62 + .38 * max(0, f), long = F.jaw, drop = v => -.1 + (v + .1) * long, glad = m.glad;
  const oval = (q, rx, ry, col) => { g.fillStyle = col; g.beginPath(); g.ellipse(q[0], -q[1], rx * wide, ry, -tilt, 0, 7); g.fill(); };
  const jaw = h.put(0, long ? drop(-.5) : -.2, long ? -.12 : .04);
  const ear = s => { const R = 9.4 * (L.earK || 1), e = h.put(s * (F.hair ? 1.1 : 1.04), F.hair ? -.02 : .04, -.08); disc(e, R, hue.rim); disc([e[0], e[1] + .5], R - .7, hue.ear); if (f > -.1) disc([e[0] - s * f * .8, e[1] - .6], R * .55, hue.rim); };
  const pear = (F.low ? [[-.26, .92, 10.5, 6.5], [-.42, .88, 13.5, 8.5], [-.6, .78, 14.8, 10], [-.8, .64, 12, 9.5]] : [[.02, .9, 8.5, 8], [-.2, .92, 11, 9.5], [-.42, .86, 14, 10.5], [-.62, .76, 15, 10.5], [-.84, .62, 12, 9.5]]).map(([v, w, a, b]) => [h.put(0, drop(v), w), a * mix(1, long, .35) * big, b * mix(1, long, .6) * mix(1, big, .6)]);
  const muzzle = () => {
    if (F.young) { const rows = [[-.36, .93, 8.5, 5.5], [-.5, .89, 13, 8], [-.66, .8, 14.8, 9.2], [-.8 * mix(.9, 1, max(0, long - .8) * 5), .68, 11.5, 8.2]].map(([v, w, a, b]) => [h.put(0, v, w), a * F.wide, b]);
      for (let k = 0; k < 3; k++) for (let i = 0; i <= 6; i++) { const [p, a, b] = rows[k], [q, d, e] = rows[k + 1], u = i / 6; oval(mix3(p, q, u), mix(a, d, u), mix(b, e, u), F.muz); } return; }
    if (long) { for (let k = 0; k < pear.length - 1; k++) for (let i = 0; i <= 5; i++) { const [p, a, b] = pear[k], [q, d, e] = pear[k + 1], u = i / 5; oval(mix3(p, q, u), mix(a, d, u), mix(b, e, u), hue.muz); } return; }
    oval(h.put(0, -.4, .82), 14 * big, 10 * big, hue.muz);
  };
  const tuft = ([u, v, w], [a, b, c], n) => { const p = h.put(u, v, w), q = h.put(a, b, c), dx = q[0] - p[0], dy = q[1] - p[1], d = hypot(dx, dy) || 1, X = -dy / d * n, Y = dx / d * n;
    g.fillStyle = L.fur; g.beginPath(); g.moveTo(p[0] - X, -(p[1] - Y)); g.quadraticCurveTo(p[0] - X * .9 + dx * .65, -(p[1] - Y * .9 + dy * .65), q[0], -q[1]); g.quadraticCurveTo(p[0] + X * .9 + dx * .65, -(p[1] + Y * .9 + dy * .65), p[0] + X, -(p[1] + Y)); g.fill(); };
  part(h.q[2], () => {
    const side = [-1, 1].sort((a, b) => h.put(a, 0, 0)[2] - h.put(b, 0, 0)[2]), over = h.put(side[1], 0, 0)[2] > .5, seen = f > -.3;
    if (!seen) muzzle();
    ear(side[0]); if (!over) ear(side[1]);
    if (F.hair) {
      for (const u of [-.5, -.17, .17, .5]) tuft([u, -.62, -.42], [u * 1.05, -1.16, -.3], 6.5);
      for (const s of [-1, 1]) for (const [p, q, n] of [[[.8, -.2, .02], [1.03, -.5, .02], 6], [[.74, -.38, .06], [.97, -.74, .08], 6.5], [[.64, -.52, .12], [.85, -.95, .16], 6.5], [[.54, -.6, .2], [.68, -1.1, .26], 6]]) tuft([s * p[0], p[1], p[2]], [s * q[0], q[1], q[2]], n);
    } else for (const s of [-1, 1]) for (const [p, q] of [[[.82, -.3, 0], [1.06, -.52, .02]], [[.7, -.5, 0], [.9, -.82, .04]]]) tuft([s * p[0], p[1], p[2]], [s * q[0], q[1], q[2]], 6);   // two soft cheek tufts
    for (let i = 0; i <= 10; i++) disc(mix3(h.q, jaw, i / 10), mix(r - .6, long ? mix(27, 19, long) : 24, i / 10), L.fur);
    if (F.bald) ;
    else if (F.wisps) for (const [a, b] of [[-.3, 1.16], [-.1, 1.27], [.12, 1.24], [.32, 1.12]]) tuft([a * .5, .9, .05], [a * 1.5, b, .05], 2);
    else if (F.hair) { tuft([-.16, .9, .1], [.1, 1.1, .1], 4); tuft([-.02, .9, .1], [.3, 1.05, .1], 4); }
    else for (const u of [-.16, 0, .16]) tuft([u, .9, .05], [u * 2.1 + .04, 1.2 - Math.abs(u) * .5, .05], 3.4);
    if (seen) {
      const half = F.mask || MASK[long ? 1 : 0];
      h.paint([...half, ...half.slice(1, -1).reverse().map(([u, v]) => [-u, v])], F.skin || hue.face);
      if (F.patch) h.paint([[0, .12], [.2, .24], [.44, .22], [.57, .02], [.52, -.2], [.3, -.26], [.1, -.14], [0, -.12], [-.1, -.14], [-.3, -.26], [-.52, -.2], [-.57, .02], [-.44, .22], [-.2, .24]], F.socket);   // the darker butterfly some chimps have round the eyes
      else if (F.young) for (const s of [-1, 1]) h.paint(ring(s * F.eye[0], F.eye[1] + .015, F.eye[2] + .055, F.eye[3] + .045), F.socket);
      muzzle();
      if (F.ridge) for (const s of [-1, 1]) h.paint(arc(s * .31, .345, .105, -.035), '#b97f5b', 2.4);   // a chimp's soft brow
      if (F.blush) for (const s of [-1, 1]) h.paint(ring(s * (F.chub ? .6 : F.young ? .52 : .53), F.young ? F.eye[1] - .3 : long ? -.14 : -.19, F.chub ? .13 : long ? .085 : .11, F.chub ? .095 : .07), '#ee9f86');
      if (F.freckles) for (const s of [-1, 1]) for (const [u, v] of [[.4, -.27], [.47, -.36], [.54, -.25], [.3, -.42], [.38, -.5]]) h.paint(ring(s * u, v, .02), '#b9805c');
      if (F.part) { h.paint([[-.25, .66], [.15, .66], [.62, .48], [.76, .1], [.6, .16], [.42, .27], [.16, .34], [-.1, .42]], L.fur); h.paint([[-.25, .66], [-.52, .54], [-.74, .12], [-.6, .18], [-.46, .32], [-.32, .44]], L.fur); }   // his fringe falls to both sides from a parting
      const [ex, ey, ew, eh] = F.eye;
      for (const s of [-1, 1]) {
        if (m.swirl) { h.paint(ring(s * ex, ey, .2), '#fff'); h.paint(Array.from({length: 26}, (_, i) => [s * ex + cos(i * .6 + clock * 9 * s) * i * .0068, ey + sin(i * .6 + clock * 9 * s) * i * .0068]), INK, 1.5); }
        else if (glad) h.paint(arc(s * ex, ey - .03, .12, -.1), INK, 2.2);
        else if (m.shut > .6) h.paint(arc(s * ex, ey - .04, .11, .07), INK, 2);
        else { h.paint(ring(s * ex, ey, ew, eh * (1 - m.shut)), F.young ? '#3b2013' : INK); if (F.young) h.paint(ring(s * ex, ey + .01, ew * .8, eh * .82 * (1 - m.shut)), INK); if (m.shut < .3) h.paint(ring(s * ex + ew * .32, ey + eh * .4, ew * .36), '#fff'); if (F.gleam && m.shut < .3) h.paint(ring(s * ex - ew * .35, ey - eh * .42, ew * .2), '#fff'); }
        if (F.brow && !m.swirl) h.paint(arc(s * ex, .36, .07, -.03), '#a86f4c', 1.8);
      }
      if (F.young) { const n = h.put(0, F.nose + .035, 1.02); if (n[2] > .1) oval(n, 4.6, 2.9, F.patch ? '#c99474' : '#dba888'); }   // small flat nose
      const top = F.young ? 1.05 : long ? 1.17 : 1.1, dot = q => { if (q[2] > .1) { g.fillStyle = INK; g.beginPath(); g.ellipse(q[0], -q[1], 1.6, 1.2, 0, 0, 7); g.fill(); } };
      for (const s of [-1, 1]) dot(h.put(s * .075, F.young ? F.nose : long ? drop(F.low ? -.2 : -.12) : -.2, top));
      const [lv, lw, lh] = F.young ? F.lip : long ? [drop(-.68), F.smile || .42, .1 * mix(1, long, .3)] : [-.5, .24, .1], open = m.open, out = long ? 1.02 : 1.08;
      if (open > .08) { const q = h.put(0, lv - .05, out); if (q[2] > .1) { oval(q, 3.5 + 4.5 * open, 1.5 + 6.5 * open, '#6d2f30'); oval([q[0], q[1] - 3.4 * open], 2.4 + 2.6 * open, 2.8 * open, '#f28d95'); } }
      else if (F.grin && !m.swirl && m.shut < .95) { const q = h.put(0, lv + .06, .96); if (q[2] > .1) { g.save(); g.translate(q[0], -q[1]); g.rotate(-tilt); g.scale(.25 + .75 * f, 1); g.beginPath(); g.moveTo(-9, -1); g.quadraticCurveTo(0, 2.5, 9, -1); g.bezierCurveTo(8, 9.5, -8, 9.5, -9, -1); g.fillStyle = '#6d2f30'; g.fill(); g.clip(); g.fillStyle = '#f28d95'; g.beginPath(); g.ellipse(0, 7.6, 5.5, 3.6, 0, 0, 7); g.fill(); g.restore(); } }
      else { const lip = Array.from({length: 13}, (_, i) => { const u = i / 6 - 1; return h.put(u * lw, lv + lh * u * u, out + .1 - .28 * u * u); }).filter(q => q[2] > .1); if (lip.length > 1) line(lip, 1.9, '#5a3424'); }
    }
    if (over) ear(side[1]);
  });
}


// the banana on the file
function banana(q, size, a) { g.save(); g.translate(q[0], -q[1]); g.rotate(a); g.scale(size, size); g.beginPath(); g.moveTo(-9, -4); g.quadraticCurveTo(0, 7, 10, -5); g.quadraticCurveTo(1, 1, -9, -4); g.lineJoin = 'round'; g.fillStyle = '#f6cf4a'; g.strokeStyle = '#d6a42b'; g.lineWidth = 2; g.stroke(); g.fill(); g.restore(); }

function ben(jim) {
  const sit = ease(pet.rest / .42), lie = ease((pet.rest - .42) / .58), w = pet.walk, t = pet.step, tp = pet.tap, m = dog.side, up = pet.up, E = n => ease(A[n]);
  const breath = still ? 0 : sin(clock * (lie > .5 ? 1.7 : 2.6)), R = ease(pet.run) * (1 - up), lazy = E('lazy'), gait = w * (1 - up);
  const bob = gait * Math.abs(sin(t)) * mix(4, 8, R) + up * dog.walk * Math.abs(sin(dog.step)) * mix(3, 7, pet.run), sway = gait * sin(t) * mix(1, 2.4, R);
  const hush = during(T.mute, .05, 2.4) * E('mute'), pick = during(T.mute, 2.6, 3.15, .4) * E('mute'), clap = E('clap'), dizzy = E('dizzy') * (1 - sit), shout = E('up') * Math.abs(sin(T.up * 5));
  const high = max(A.file, clap * during(T.clap, HIT - .14, HIT + .16, .12), tp < .5 ? ease(tp / .1) * (1 - ease((tp - .32) / .18)) : 0), wind = tp < .5 ? ease(tp / .08) * (1 - ease((tp - .1) / .07)) : 0;
  const wobble = dizzy * sin(clock * 8) * .16 + E('log') * sin(clock * 5) * .1 + E('tug') * sin(clock * 11) * .02, hipY = mix(42, 17, sit) + bob - R * 5 + up * 20 + sin(up * PI) * 14 - hush * 7 - pick * 16 + shout * 3;
  cam = {yaw: pet.yaw, roll: sway * .06 + wobble, pivot: hipY * (dizzy || A.log ? .2 : 1), off: place(E('tug') * max(0, -sin(pet.yaw)) * 36, 0)};   // straining to the left, he stands back so the dot stays clear of his face
  const strain = E('tug'), heave = strain * (1 + sin(clock * 6) * .12), hip = [0, hipY - strain * 5, up * -7 - strain * 5], chest = [sway * 1.5 + lie * m * 15 - high * 3 + hush * m * 5 + pick * m * 6, hipY + mix(mix(29, 31, sit), 27, lie) + breath * .5 - R * 3 - pick * 9 - heave * 8, 1 + heave * 21 + w * 5 + R * 7 + up * (-7 + pet.run * 7) + lazy * 9 + pick * 14];
  const head = add(chest, [sway + lie * m * 17 - high * 4 + hush * m * 2, mix(37, 24, lie) + breath * .6 - R * 4 - pick * 5 - heave * 11, 3 + heave * 10 + w * 2 + R * 5 + lazy * 3 + pick * 8]), front = turn([0, 0, 1])[2];
  const on = (x, u, z) => add(mix3(hip, chest, u), [x, 0, z]);   // a place on his body: u is 0 at the hip and 1 at the chest
  // a place on his clothes: a is the angle round him, 0 in front. What has turned away stops at his edge, so nothing floats beside him
  const seen = a => Math.abs(wrap(a + cam.yaw)) < 1.25, cloth = (a, u) => { const e = max(-PI / 2, min(PI / 2, wrap(a + cam.yaw))) - cam.yaw, r = mix(19.5, 14.5, min(1, u)) - .8; return on(sin(e) * r, u, cos(e) * r); };
  const panel = (a, w1, u1, w2, u2) => { if (Math.abs(wrap(a + cam.yaw)) < PI / 2 + w1 * .8) poly([-1, -.5, 0, .5, 1].map(i => cloth(a + i * w1, u1)).concat([1, .5, 0, -.5, -1].map(i => cloth(a + i * w2, u2))), DENIM); };
  const stitch = pts => { if (pts.every(p => seen(p[0]))) stroke(pts.map(p => cloth(...p)), 1.4, STITCH); };
  part((view(hip)[2] + view(chest)[2]) / 2, () => {
    const a = view(hip), b = view(chest), tube = (from, to, col, dx, trim) => { for (let i = from; i <= to; i++) { const q = mix3(a, b, i / 14); disc([q[0] + dx, q[1]], mix(19.5, 14.5, i / 14) - trim, col); } };
    tube(6, 14, SHIRTD, 0, 0); tube(7, 14, SHIRT, -.6, 1.1); tube(0, 7, DENIMD, 0, .4); tube(0, 7, DENIM, -.6, 1.6);
    panel(0, .82, .42, .8, .98); panel(PI, .82, .42, .34, .78);
    for (const s of [-1, 1]) {
      if (seen(s * .7)) { stroke([cloth(s * .7, .95), cloth(s * 1, 1.25)], 5.5, DENIM); disc(view(cloth(s * .62, .92)), 2.1, STITCH); }
      if (seen(PI + s * .25)) stroke([cloth(PI + s * .22, .74), cloth(PI + s * .9, 1.22)], 5.5, DENIM);
      stitch([[PI + s * .48 - .22, .12], [PI + s * .48 - .22, -.12], [PI + s * .48 + .22, -.12], [PI + s * .48 + .22, .12]]);
    }
    stitch([[-.38, .8], [-.36, .56], [.36, .56], [.38, .8], [-.38, .8]]); stitch([[0, .3], [0, -.1]]);
    hoop(on(-3, .5, 0), [16, 21, 0], [0, 0, 16.5], 3, BAGD);   // satchel strap, from one shoulder to the other hip
  });
  const scarf = () => {
    { const all = Array.from({length: 25}, (_, i) => view(add(on(0, 1.24, 1), [14.5 * cos(i * PI / 12), 0, 14 * sin(i * PI / 12)]))); line(all, 8.5, PINKD); disc([(all[0][0] + all[12][0]) / 2, (all[6][1] + all[18][1]) / 2 + 3], 11, look.fur); }   // the back of the scarf, and his neck
    if (front < 0) poly([on(-12, 1.22, -9), on(12, 1.22, -9), on(0, .74, -16)], PINK);
    hoop(on(0, 1.24, 1), [14.5, 0, 0], [0, -2, 14], 8.5, PINK);
    if (front > -.2) { poly([on(-3, 1.16, 16), on(-13, .84, 17), on(-5, .78, 18)], PINKD); poly([on(-3, 1.16, 16), on(5, .8, 18), on(-2, .72, 18.5)], PINK); disc(view(on(-3, 1.14, 17)), 4.2, PINKD); }
  };
  { const p = add(hip, [-23, 3, -3]), q = [0, 1].map(i => view(add(p, [0, 0, i * 12 - 6])));   // satchel
    part((q[0][2] + q[1][2]) / 2 + 3, () => { line(q, 18, BAGD); line(q.map(v => [v[0], v[1] + 1]), 15.5, BAG); line(q.map(v => [v[0], v[1] + 4.5]), 7.5, '#bd7446'); disc([(q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2 + .5], 1.8, STITCH); }); }
  for (const s of [-1, 1]) {   // legs: denim down to a turned-up cuff
    const p = t + (s > 0 ? PI : 0), a = add(hip, [s * 9.5, -5, 0]), near = up * 16 * max(0, turn([s, 0, 0])[2]);   // riding: only the leg on your side lies over James
    const step = mix3([s * mix(10, 16, R), 4 + max(0, cos(p)) * mix(10, 20, R) * w, sin(p) * mix(17, 20, R) * w + R * 3], [s * 14, 5, 27], sit);
    const [knee, foot] = bend(a, mix3(step, [s * 24, hipY - 33, 8 + pet.run * 6], up), 19, 19, [s * mix(mix(.35, 1.1, R), .8, up), .4 * sit, 1]);
    limb([a, knee, add(foot, mix3([0, 8, 0], [0, 3, -5], sit))], [13, 11.5, 10.5], u => u > .8 ? [CUFF, '#8da7c6'] : [DENIM, DENIMD], near, near);
    const h = view(add(foot, [0, -.5, 0])), toe = view(add(foot, [s * 1.5, sit * 2, 11])), big = view(add(foot, [-s * 5, sit * 2, 7]));
    part((h[2] + toe[2]) / 2 + 2 + near, () => { line([h, [h[0], h[1] + 3]], 12, look.furD); line([h, big], 6, PALM); line([h, toe], 12, PALM); });
    if (up < .5) feet.push([h, 0], [toe, 0]);
  }
  const yawn = max(E('yawn') * during(T.yawn, .2, 1.1, .3), E('wake') * during(T.wake, .1, .8));
  const lids = max(lie > .6 ? 1 : lie, yawn, clock % 4.3 < .13 ? .9 : 0);
  benHead(head, -.12 + w * .06 + lie * .15 - wind * .1 - shout * .25 + lazy * .1 + strain * .12 + yawn * -.2, sway * .05 - lie * m * .55 + high * .06 + E('pet') * -m * .12, {shut: max(lids, strain > .5 ? .9 : 0), open: max(shout, yawn), swirl: act === 'dizzy' && T.dizzy < 3.1, glad: A.pet > .5 || A.clap > .5 || A.ride > .5 && pet.run > .5});
  let grip, spare, collar = view(on(0, 1.2, 0))[2];
  for (const s of [-1, 1]) {
    const sh = add(chest, [s * 11.5, 2, 1]), p = t + (s > 0 ? 0 : PI), lead = max(0, s * pet.hand), mine = s === (m * cos(pet.yaw) > 0 ? 1 : -1);   // mine: the hand on James's side
    const hang = mix3([s * (s < 0 ? 27 : 22), hipY - 2, 6 + sin(p) * 15 * w], [s * 28, hipY + 10, 13 + sin(p) * 5 * w], lead);
    // running: the lead hand is pulled in at his tummy, the other arm is thrown out for balance
    const dash = lead > .5 ? [s * 3, hipY + 15 + sin(t * 2) * 1.5, 25] : [s * 37, hipY + 25 + sin(t * 2) * 5, 21];
    let to = mix3(mix3(hang, dash, R), [s * 15, 27, 27], sit); to = mix3(to, [s * 9 + m * 4, 24, 22], lie);
    const pose = (n, v) => { if (n > 0) to = mix3(to, v, n); }, mouth = add(head, [s * 5, -13, 29]);
    pose(up, [s * 9, hipY + 13 + sin(dog.step * 2) * 2 * dog.walk, 23]);
    pose(lazy, lead > .5 ? [s * 24, hipY + 9 + sin(t * 2) * 2, -24] : [s * 27, hipY + 22, 18 + sin(p) * 8]);
    pose(strain, lead > .5 ? [s * 17, hipY + 21, -32] : [s * 24, hipY - 6 + sin(clock * 6) * 3, 46]);
    pose(E('log'), [s * 45, hipY + 32 + sin(clock * 9 + s) * 7, 6]);
    pose(E('load'), [s * 7, hipY + 17, 26]);
    pose(E('up'), mine ? [s * 34, hipY + 58 + shout * 12, 8] : add(mouth, [s * 15, 4, 0]));
    pose(E('down'), mine ? hang : add(mouth, [-s * 4, 0, 2]));
    pose(dizzy, [s * 38, hipY + 22 + sin(clock * 8 + s) * 12, 8]); pose(E('dizzy') * sit, [s * 25, head[1] + 4, 12]);
    pose(max(E('wake'), E('yawn')) * during(act === 'wake' ? T.wake : T.yawn, .05, act === 'wake' ? .85 : 1.2, .25), [s * 25, hipY + 82, 6]);
    if (mine) {
      const at = (q, dx, dy, dz) => spotFor([q[0] + dx, q[1] + dy], q[2] + dz);
      pose(E('pet'), at(jim.crown, sin(clock * 5) * 6, 3 - Math.abs(sin(clock * 5)) * 1.5, 12));
      pose(hush, at(jim.mouth, 0, -1, 12));
      pose(pick, [m * 28, 5, 28]);
    } else pose(hush, mouth);
    if (high && s < 0) to = mix3(to, spotFor([SPOT[0] + wind * 14 + clap * 3, -SPOT[1] + wind * 12], 44), high);   // he taps with the hand on the left of the screen
    const lift = s < 0 ? high : 0, [el, end] = bend(sh, to, 27, 27, [s, -.5, -.7]), mid = (view(sh)[2] + view(el)[2]) / 2, under = min(0, view(head)[2] - 1.5 - mid);   // shoulders stay under the scarf, and the scarf under his chin
    limb([sh, el, end], [8.4, 7.2, 6], u => u < .72 ? [SHIRT, SHIRTD] : [look.fur, look.furD], under, lift * 60);
    collar = max(collar, mid + under + .6);
    const a = view(el), q = view(end), n = hypot(q[0] - a[0], q[1] - a[1]) || 1, u = [(q[0] - a[0]) / n, (q[1] - a[1]) / n], side = u[0] > 0 ? 1 : -1;
    part(q[2] + 9 + lift * 60, () => { line([[q[0] - u[1] * side * 3, q[1] + u[0] * side * 3], [q[0] - u[1] * side * 7 + u[0] * 2, q[1] + u[0] * side * 7 + u[1] * 2]], 4.8, PALM); line([q, [q[0] + u[0] * 2.6, q[1] + u[1] * 2.6]], 13.5, PALM); });
    const hold = {q, nx: -u[1], ny: u[0], deep: q[2] + 9.4 + lift * 60}; if (s === (pet.hand > 0 ? 1 : -1)) grip = hold; else spare = hold;
  }
  part(min(collar, view(head)[2] - .5), scarf);
  return {grip: E('pet') > .5 && (pet.hand > 0) === (m * cos(pet.yaw) > 0) ? spare : grip, head: view(head), lie, R, trunk: view(mix3(hip, chest, .5)), floor: view([m * 28, 3, 28])};
}

// ---- James ----
function dogHead(c, nod, tilt, m, pant) {
  const r = 22, h = painter(view(c), r, axes(nod, tilt)), f = h.front, shut = m.shut;
  const wide = .45 + .55 * Math.abs(f), oval = (q, rx, ry, col, up = 0) => { g.fillStyle = col; g.beginPath(); g.ellipse(q[0], -q[1] - up, rx * wide, ry, 0, 0, 7); g.fill(); };
  const face = () => {
    const chin = h.put(0, -.72, .6), snout = h.put(0, -.1, .82), n = h.put(0, .02, 1.06);
    oval(chin, 17, 12, COATD); oval(chin, 16.2, 11.2, COAT, .8);   // the big square jaw
    if (pant > .1) {   // a wide open smile, two little bottom teeth, and his tongue
      const q = h.put(0, -.52, .84); oval([q[0], q[1] - 2], 13, 8.5 * pant + 1.5, '#6d2f30'); oval([q[0], q[1] - 6 * pant], 7.5, 4.6 * pant, '#f28d95');
      for (const s of [-1, 1]) { const t = h.put(s * .36, -.78, .84); oval(t, 2.2, 2.6, '#fff'); }
    }
    for (const s of [-1, 1]) { const q = h.put(s * .43, -.36, .76); oval([q[0], q[1] - 1.2], 11, 9.4, COATD); oval(q, 10.6, 9, COAT); }   // jowls
    oval(snout, 9.5, 9, COAT);
    if (f > .1) { h.paint([[-.3, .2], [-.12, .3], [0, .27], [.12, .3], [.3, .2]], '#e3c3b2', 1.8); h.paint([[0, .4], [0, .6]], '#ecdccd', 1.8); }
    oval(n, 6.5, 4.6, '#2c2325'); disc([n[0] - 1.8 * wide, n[1] + 1.6], 1.2, '#8d8084');
    for (const s of [-1, 1]) for (const [u, v] of [[.4, -.34], [.52, -.26]]) if (f > .1) disc(h.put(s * u, v, .98), .8, '#cbb9a6');
  };
  part(h.q[2], () => {
    if (f < 0) face();
    for (const s of [-1, 1]) disc(h.put(s * .3, -.12, .05), r - 2.5, COATD); disc([h.q[0], h.q[1] - 1], r, COATD); for (const s of [-1, 1]) disc(h.put(s * .3, -.09, .05), r - 3, COAT); disc(h.q, r - .4, COAT);
    for (const s of [-1, 1]) {
      const e = [[.5, .84], [.92, .72], [1.16, .34], [.84, .46]].map(([u, v]) => h.put(s * u, v, .1));   // small folded ears
      g.fillStyle = f > 0 ? ROSE : COATD; g.strokeStyle = COATD; g.lineWidth = 2.5; g.lineJoin = 'round'; g.beginPath(); e.forEach((p, i) => i ? g.lineTo(p[0], -p[1]) : g.moveTo(p[0], -p[1])); g.closePath(); g.stroke(); g.fill();
      if (m.swirl) { h.paint(ring(s * .5, .28, .25), COATD); h.paint(ring(s * .5, .28, .23), '#fff'); h.paint(Array.from({length: 26}, (_, i) => [s * .5 + cos(i * .6 - clock * 9 * s) * i * .008, .28 + sin(i * .6 - clock * 9 * s) * i * .008]), INK, 1.5); }
      else if (m.glad) h.paint(arc(s * .52, .22, .14, -.11), INK, 2.2);
      else if (shut > .6) h.paint(arc(s * .52, .24, .13, .08), INK, 2);
      else { h.paint(ring(s * .5, .28, .11, .125 * (1 - shut)), INK); if (shut < .3) h.paint(ring(s * .5 + .04, .33, .038), '#fff'); }
    }
    if (f >= 0) face();
  });
  const spot = (u, v, w) => { const q = h.put(u, v, w); return [q[0], q[1], h.q[2] + q[2] * r]; };
  return {crown: spot(0, .92, .1), mouth: spot(0, -.5, 1), deep: h.q[2]};
}
function jim() {
  const E = n => ease(A[n]), l = ease(dog.lie), s = ease(dog.sit) * (1 - l), w = dog.walk, t = dog.step, breath = still ? 0 : sin(clock * (l > .5 ? 1.5 : 5));
  const R = ease(pet.run) * w, bob = w * Math.abs(sin(t)) * mix(3, 5, R), rx = dog.x - (pet.x - SPOT[0]), ry = dog.y - (pet.y - SPOT[1]);
  const hop = act === 'clap' || A.clap > A.paw ? 'clap' : 'paw', jt = T[hop], rear = E(hop) * during(jt, .1, HIT + .2, .16), top = HIT + (hop === 'clap' ? .06 : 0), J = rear * 46 * max(0, 1 - ((jt - top) / .27) ** 2);
  const tugged = E('tug'), bow = max(E('wake') * during(T.wake, .15, .85, .25), tugged * .35), bark = E('up') * Math.abs(sin(T.up * 5 + .6)), low = E('down') * .5, reel = E('dizzy') * (1 - l) * sin(clock * 8 + 1), stand = E('log');
  let rump = [reel * 5, mix(28, 17, max(s, l)) + bob - R * sin(t) * 5 + bow * 5 - low * 7, -18 + s * 6 - R * 2 + stand * 5], chest = [reel * -4, mix(mix(30, 36, s), 18, l) + bob + breath * .5 + R * sin(t) * 5 - bow * 13 - low * 12 + bark * 6, 12 - s * 3 + R * 2 - stand * 5];
  rump = mix3(rump, [0, 26 + J, -9], rear); chest = mix3(chest, [0, 49 + J, 5], rear);
  cam = {yaw: dog.yaw, roll: w * sin(t) * .07 + reel * .06, pivot: 20, off: place(rx, ry)};
  const nuzzle = E('pet'), sq = E('mute') * during(T.mute, .2, 2.5);
  const head = add(chest, mix3(mix3(mix3(mix3([0, 17, 19], [0, 11, 23], R), [0, 25, 11], s), [0, 5, 24], l), [0, 19, 13], rear));
  const body = (view(rump)[2] + view(chest)[2]) / 2, ax = unit(add(chest, rump.map(v => -v))), over = unit(cross(ax, [1, 0, 0]));
  part(body, () => {
    const a = view(rump), b = view(chest);
    for (const [col, up, trim] of [[COATD, 0, 0], [COAT, 1.2, 1.3]]) for (let i = 0; i <= 12; i++) { const q = mix3(a, b, i / 12); disc([q[0], q[1] + up], mix(18, 21, i / 12) - trim, col); }
    hoop(add(rump, ax.map(v => v * 24)), [20.6, 0, 0], over.map(v => v * 20.6), 4.6, STRAP);
    if (turn([0, 0, 1])[2] > 0) stroke([add(chest, [0, 10, 19]), add(chest, [0, -4, 20]), add(chest, [0, -15, 14])], 4.6, STRAP);
  });
  // legs: each is one piece, sorted by which side of his body it is on, so a leg never cuts into him
  for (const d of [-1, 1]) {
    const step = (o, dash) => { const p = t + mix(o, dash + d * .35, R); return [max(0, cos(p)) * mix(7, 10, R) * w, sin(p) * mix(11, 18, R) * w * (1 - stand * .6)]; }, coat = () => [COAT, COATD];
    const [fy, fz] = step(d > 0 ? 0 : PI, 0), [by, bz] = step(d > 0 ? PI : 0, 2.6), slide = E('lazy') * 9;
    let ff = [d * mix(12, 14, l), 5 + fy, chest[2] + mix(mix(3, 8, s), 22, l) + fz + slide + bow * 14], bf = [d * mix(12, 16, max(s, l)), 5 + by, rump[2] + mix(-2, 17, max(s, l)) + bz];
    const sh = add(chest, [d * 12, -6, 3]), hp = add(rump, [d * 11, -4, 0]), aside = turn([d * 26, 0, 0])[2];
    if (rear) {
      const q = view(sh), dot = hop === 'clap' ? [SPOT[0] - 5, -SPOT[1] - (d > 0 ? 0 : 13)] : d > 0 ? [SPOT[0], -SPOT[1]] : [q[0] + 8, q[1] + 14];   // the front paw lands on the dot itself
      ff = mix3(ff, spotFor(dot, q[2] + 14), rear); bf = mix3(bf, [d * 13, 5 + J * .85, -10 - J * .25], rear);
    }
    for (const [a, b, hint, z] of [[sh, ff, [d * .3, 0, -1], chest[2]], [hp, bf, [d * .5, .3, 1], rump[2]]]) {
      const [k, e] = bend(a, b, 14 + rear * 3, 15 + rear * 3, hint), deep = body + aside + turn([0, 0, z])[2] + (a === sh && rear ? 60 * rear : 0);
      limb([a, k, e], [9.5, 8.5, 7.5], coat, 0, 0, deep);
      const q = view(add(e, [0, -.5, 5])); part(deep + .5, () => { disc([q[0], q[1] - .6], 7.4, COATD); disc([q[0], q[1] + .3], 6.9, COAT); });
      feet.push([q, 1]);
    }
  }
  const wag = still ? 0 : sin(clock * (nuzzle > .5 ? 22 : 13)) * 5 * (1 - l) * (1 - sq);
  bone([add(rump, [0, 9, -15]), add(rump, [wag, 14, -20])], 7, COATD, 0);
  const h = dogHead(head, -.1 + s * -.12 + l * .12 - bark * .2 + rear * -.15 + low * .3, w * sin(t) * .06 + (still ? 0 : sin(clock * .9) * .07 * s) + nuzzle * (dog.side * .16 + sin(clock * 5) * .05),
    {shut: tugged > .3 ? (clock % 2.6 < .12 ? .9 : .3) : l > .6 ? 1 : bow > .4 ? 1 : clock % 3.7 < .12 ? .9 : 0, swirl: act === 'dizzy' && T.dizzy < 3.1, glad: nuzzle > .5 || rear > .6}, sq > .4 || tugged > .4 ? 0 : (1 - l) * mix(.75 + breath * .18, .25 + bark * .95, E('up')));
  // the lead clips to the harness on the side facing Pan: over his tail when Pan is behind, at his neck when they face each other
  const way = Math.atan2(-rx, -ry / FLAT) - dog.yaw, lx = sin(way), lz = cos(way), behind = ease(-lz * 1.3), rein = pet.up;
  const clip = mix3(add(add(rump, ax.map(v => v * 24)), [lx * 20, 10 + 10 * (1 - Math.abs(lx)), 0]), add(rump, [lx * 9, 16, -6]), behind);
  const own = cam, flank = (x, y, z) => { cam = own; return view(add(mix3(rump, chest, .42), [x + ax[0] * z + over[0] * y, ax[1] * z + over[1] * y, ax[2] * z + over[2] * y])); };
  const side = (x, y, z) => { cam = own; return view([x, y, z]); };
  return {...h, side, clip: mix3(view(mix3(clip, add(chest, [0, 15, 12]), rein)), h.mouth, tugged), facing: lz > .25 && rein < .5 && tugged < .5, body, flank, away: turn(ax)[2], J, R, rx, ry};
}

// ---- the blue backpack: strapped to James, or on Pan's back while he rides ----
function pack(j) {
  const up = ease(pet.up), shake = j.R * (1 - pet.up), t = dog.step * .5;
  // while Pan rides, it hangs off James by one strap and bumps along the ground
  const n = [sin(dog.bag), cos(dog.bag)], bump = dog.walk * Math.abs(sin(dog.step + .6)) * mix(3, 8, pet.run), lean = dog.walk * sin(dog.step * .5) * .3 + .16;
  const hung = (x, y, z) => { const v = y - 22, X = x * cos(lean) - v * sin(lean), Y = v * cos(lean) + x * sin(lean); return j.side(n[0] * (33 - z * .7) + n[1] * X, 12 + Y + bump, -15 + n[1] * (33 - z * .7) - n[0] * X); };
  // it slides right round his side, swings back over the top and bounces off his back, held by two straps
  const roll = shake * (sin(t) * 1.25 + sin(t * 2.3) * .25), lift = shake * (4 + Math.abs(cos(t)) * 17), flap = shake * (.35 + .65 * Math.abs(sin(t * 2 + .5))), tip = shake * sin(t * 2 + 1) * .7;
  const at = (x, y, z) => { const Y = y + lift + z * tip, X = x * cos(roll) + Y * sin(roll), V = Y * cos(roll) - x * sin(roll), p = j.flank(X, V, z); return up ? mix3(p, hung(x, y, z), up) : p; };
  const away = mix(j.away, -cos(dog.bag + dog.yaw), up), order = away > 0 ? [-6, -3, 0, 3, 6] : [6, 3, 0, -3, -6], mid = at(0, 24, 0), deep = up > .5 ? mid[2] : mix(j.body, mid[2], .5) + mix(6, 0, Math.abs(roll) / 1.2) + (mid[2] - j.body) * .9;
  const slab = (y, hw, w, col, dy = 0, dz = 0) => { for (const z of order) line([-hw, hw].map(x => { const q = at(x, y, z + dz); return [q[0], q[1] + dy]; }), w, col); };
  if (shake > .05) for (const s of [-1, 1]) { const from = j.flank(s * 17, 10, 6), to = at(s * 11, 16, 2); part(deep - .5, () => line([from, to], 3.4, STRAP)); }
  if (up > .5) { const from = j.side(n[0] * 19, 36, -8 + n[1] * 12), to = at(0, 33, 0); part(deep - .5, () => line([from, to], 3.6, STRAP)); const q = j.side(n[0] * 33, 0, -15 + n[1] * 33); part(-1e3, () => { g.fillStyle = `rgba(35,66,28,${.2 - bump * .012})`; g.beginPath(); g.ellipse(q[0], -q[1] + 2, 19, 6, 0, 0, 7); g.fill(); }); }
  part(deep, () => {
    if (flap > .1) slab(30 + flap * 7, 9.5, 12, '#4f79b3', 0, away > 0 ? 6 : -6);   // the flap flung open behind
    slab(22, 10, 21, DENIMD, -1); slab(23, 10, 19, DENIM);
    if (flap > .1) slab(31, 9, 5, DENIMD); else slab(30, 10.5, 13, '#4f79b3');
    if (away < -.25) { const z = -15; line([at(-9, 25, z), at(9, 25, z)], 1.4, STITCH); line([at(-6, 18, z), at(6, 18, z)], 9, DENIMD); line([at(-6, 18.8, z), at(6, 18.8, z)], 7, DENIM); disc(at(0, 24, z), 2, STITCH); }
  });
}

// ---- words, hearts and stars ----
function word(s, x, y, size, col, a = 0, k = 1) { if (k <= 0) return; const F = pet.x - SPOT[0], half = size * s.length * .31 + 5; x = max(half - F, min(W / S - half - F, x)); g.save(); g.translate(x, y); g.rotate(a); g.scale(k, k); g.font = `800 ${size}px "Baloo 2",system-ui,sans-serif`; g.textAlign = 'center'; g.lineJoin = 'round'; g.lineWidth = size * .3; g.strokeStyle = '#fff'; g.strokeText(s, 0, 0); g.fillStyle = col; g.fillText(s, 0, 0); g.restore(); }
function heart(x, y, k) { g.save(); g.translate(x, y); g.scale(k, k); g.fillStyle = PINK; g.beginPath(); g.moveTo(0, 5); g.bezierCurveTo(-9, -2, -5, -8, 0, -4); g.bezierCurveTo(5, -8, 9, -2, 0, 5); g.fill(); g.restore(); }
function star(x, y, r, col) { g.fillStyle = col; g.beginPath(); for (let i = 0; i < 10; i++) { const a = i * PI / 5 - PI / 2, k = i % 2 ? r * .45 : r; g.lineTo(x + cos(a) * k, y + sin(a) * k); } g.closePath(); g.fill(); }
const pop = t => t < 0 ? 0 : min(1, t / .1) * (1 + .25 * max(0, 1 - Math.abs(t - .12) / .1));
const paw = (x, y, a, k) => { g.save(); g.translate(x, y); g.scale(k, k * .55); g.rotate(a); g.beginPath(); g.ellipse(0, 2, 5, 4.2, 0, 0, 7); for (const [u, v] of [[-5, -3.5], [-1.8, -6.2], [1.8, -6.2], [5, -3.5]]) { g.moveTo(u + 1.9, v); g.arc(u, v, 1.9, 0, 7); } g.fill(); g.restore(); };

function drawLog(k) {   // scrolling: they trot on top of a log, and it rolls the way you scroll
  const x = dog.side * 39, half = 88, y = 15 + (1 - k) * 30, r = 18;
  g.save(); g.globalAlpha = k;
  g.fillStyle = 'rgba(35,66,28,.26)'; g.beginPath(); g.ellipse(x, y + r, half + 10, 8, 0, 0, 7); g.fill();
  g.fillStyle = '#7d5230'; g.beginPath(); g.roundRect(x - half, y - r, half * 2, r * 2, 10); g.fill(); g.save(); g.clip();
  g.fillStyle = '#946439'; g.fillRect(x - half, y - r, half * 2, 13);
  g.lineCap = 'round'; g.lineWidth = 3;
  const lane = (a, w, col, marks) => { const v = y - r * cos(a), d = sin(a); if (d < .08) return; g.strokeStyle = col; g.lineWidth = w * d; g.beginPath(); for (const [u, n] of marks) { g.moveTo(x + u, v); g.lineTo(x + u + n, v); } g.stroke(); };
  for (let i = 0; i < 6; i++) lane(i * PI / 3 - log.roll, 3, '#623e22', [[-70 + i * 5, 22], [-20 + i * 7 % 23, 26], [34 - i * 3, 24]]);
  for (const a of [.5, .5 + PI]) lane(a - log.roll, 9, '#86b552', [[-78, 34], [-26, 12], [12, 44]]);   // two mossy strips, easy to follow as it turns
  g.restore();
  // the cut end turns with it
  const ex = x + half - 3, spin = log.roll; g.fillStyle = '#e0b57e'; g.beginPath(); g.ellipse(ex, y, 8, r - 1, 0, 0, 7); g.fill();
  g.strokeStyle = '#b98650'; g.lineWidth = 1.6; for (const q of [.68, .36]) { g.beginPath(); g.ellipse(ex, y, 8 * q, (r - 1) * q, 0, 0, 7); g.stroke(); }
  g.strokeStyle = '#8a5a2e'; g.lineWidth = 2.6; g.beginPath(); g.moveTo(ex, y); g.lineTo(ex + sin(spin) * 6.5, y - cos(spin) * (r - 4)); g.stroke();
  // leaves are thrown the way it rolls: down the grass towards you, or up behind them
  if (!still) for (let i = 0; i < 7; i++) { const u = (clock * 1.5 + i / 7) % 1, lx = x - half + 14 + (i * 53 % 150), ly = log.way > 0 ? y + r + 2 + u * 34 : y - r - 4 - u * 40; g.globalAlpha = k * (1 - u); g.fillStyle = i % 2 ? '#6fae45' : '#e6b84c'; g.beginPath(); g.ellipse(lx + sin(u * 6 + i) * 4, ly, 5, 2.6, u * 7 + i, 0, 7); g.fill(); }
  g.restore();
}

let feet;
function draw() {
  parts = []; feet = [];
  const j = jim(), b = ben(j), {head, lie, R} = b, F = [pet.x - SPOT[0], pet.y - SPOT[1]], E = n => ease(A[n]);
  pack(j);
  // on mute the lead drops, lies on the grass, and is picked up again
  const down = A.mute > .3 && T.mute > .22 && T.mute < 3.08, fall = down ? min(1, ((T.mute - .22) / .34) ** 2) : 0, bounce = down ? Math.abs(sin(max(0, T.mute - .56) * 11)) * 7 * max(0, 1 - (T.mute - .56) / .5) * (fall === 1) : 0;
  const fist = b.grip, end = Math.sign((j.clip[0] - fist.q[0]) * fist.nx + (j.clip[1] - fist.q[1]) * fist.ny) || 1;   // the lead leaves his hand on the side nearer James
  const grip = mix3([fist.q[0] + fist.nx * end * 5, fist.q[1] + fist.ny * end * 5, fist.q[2]], b.floor, fall); grip[1] += bounce;
  // the lead hangs between them, never sinks into the grass, and goes behind whatever is really in front of it
  const ground = q => -q[2] * Math.tan(PITCH) + 3, gap = hypot(grip[0] - j.clip[0], grip[1] - j.clip[1]), sag = max(4, 46 - gap * .28) * (1 - lie * .6) * (1 - R * .93) * (1 - pet.up * .8) * (1 - A.lazy * .9) * (1 - A.load * .95) * (1 - A.tug * .97), N = 22;
  const level = q => q[2] * cos(PITCH) - q[1] * sin(PITCH), before = level(fist.q) > level(b.trunk);   // is the hand on the near side of him, or the far side?
  const rope = Array.from({length: N + 1}, (_, i) => { const u = i / N, q = mix3(grip, j.clip, u); q[1] = max(min(q[1], ground(q)), q[1] - sag * 4 * u * (1 - u)); if (j.facing && u > .35) q[2] = min(q[2], j.deep - 3, j.body - 3); if (Math.abs(q[0] - b.trunk[0]) < 26 && !fall) q[2] = before ? max(q[2], b.trunk[2] + 3) : min(q[2], b.trunk[2] - 3); return q; });
  for (let i = 0; i < N; i++) part((rope[i][2] + rope[i + 1][2]) / 2 + 2, () => { line([rope[i], rope[i + 1]], 5, LEAD); const m = mix3(rope[i], rope[i + 1], .5); line([[m[0] - 1, m[1] - 1.2], [m[0] + 1, m[1] + 1.2]], 1.6, LEADL); });
  if (!fall) part(fist.deep, () => { const at = k => [fist.q[0] + fist.nx * k, fist.q[1] + fist.ny * k]; line([at(-4.6), at(4.6)], 5, LEAD); line([at(-2.6), at(2.6)], 1.6, LEADL); });
  else part(grip[2] + 10, () => { g.strokeStyle = LEAD; g.lineWidth = 4.4; g.beginPath(); g.ellipse(grip[0] - dog.side * 7, -grip[1], 8, 4.5, 0, 0, 7); g.stroke(); });
  const drawFile = () => { const x = file.x - F[0], y = file.y - F[1]; g.fillStyle = 'rgba(35,66,28,.18)'; g.beginPath(); g.roundRect(x, y + 2, FW, FH, 7); g.fill(); g.fillStyle = '#fff'; g.beginPath(); g.roundRect(x, y, FW, FH, 7); g.fill(); g.strokeStyle = '#c9d6bd'; g.lineWidth = 3; g.lineCap = 'round'; g.beginPath(); g.moveTo(x + 9, y + 11); g.lineTo(x + 31, y + 11); g.moveTo(x + 9, y + 17); g.lineTo(x + 23, y + 17); g.stroke(); banana([x + 20, -(y + 34)], 1.3, 0); };
  if (A.file > .02) part(j.deep - 1, drawFile);

  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cv.width, cv.height);
  g.setTransform(DPR * S, 0, 0, DPR * S, (ANCHOR[0] - SPOT[0] * S) * DPR, (ANCHOR[1] - SPOT[1] * S) * DPR);
  if (A.file <= .02) drawFile();
  if (A.load > .02) for (let i = 0; i < 12; i++) {   // loading: a ring of paw prints, freshest just behind James
    const a = i * PI / 6, old = ((dog.ring - a) % (2 * PI) + 2 * PI) % (2 * PI); g.fillStyle = `rgba(63,102,40,${E('load') * (.12 + .75 * (1 - old / 6.3) ** 1.5)})`; paw(cos(a) * RING, sin(a) * RING * FLAT + 2, a + PI, 1.25);
  }
  if (A.tug > .02) {   // James on his stepping stone, in a puddle
    const K = E('tug'); g.globalAlpha = K; g.fillStyle = '#7fb9d6'; g.beginPath(); g.ellipse(j.rx, j.ry + 9, 68 * K, 21 * K, 0, 0, 7); g.fill();
    g.strokeStyle = '#d3ebf5'; g.lineWidth = 1.8; g.lineCap = 'round'; for (let i = 0; i < 2; i++) { const u = still ? .5 : (clock * .5 + i / 2) % 1; g.globalAlpha = K * (1 - u); g.beginPath(); g.ellipse(j.rx, j.ry + 9, 50 + u * 16, 15 + u * 5, 0, .3, 2.7); g.stroke(); }
    g.globalAlpha = K; for (const [y, col] of [[11, '#8d887c'], [4, '#bab4a5']]) { g.fillStyle = col; g.beginPath(); g.roundRect(j.rx - 47, j.ry + y - 13, 94, 23, 9); g.fill(); } g.globalAlpha = 1;
  }
  const L = E('log'); if (L > .02) drawLog(L);
  // each shadow is as big as the feet that make it, and fades while they are in the air
  for (const who of [0, 1]) {
    const f = feet.filter(q => q[1] === who).map(q => q[0]); if (!f.length || L > .5) continue;
    const xs = f.map(q => q[0]), x0 = min(...xs), x1 = max(...xs), air = who ? j.J : 0, y = who ? j.ry : 0, sit = who ? 0 : ease(pet.rest / .42);
    g.fillStyle = `rgba(35,66,28,${.24 * (1 - air / 70)})`; g.beginPath(); g.ellipse((x0 + x1) / 2, y + 3 + sit * 3, max(who ? 24 : 28, (x1 - x0) / 2 + 11) * (1 - air / 130), 9 + who * 2 + sit * 2, 0, 0, 7); g.fill();
  }
  if ((A.lazy > .5 || R > .5 || pet.up > .8 && dog.walk > .5) && !still) for (let i = 0; i < 4; i++) { const u = (clock * 2 + i / 4) % 1, x = j.rx - Math.sign(pet.vx) * (R > .5 ? 24 : -14); g.fillStyle = `rgba(247,250,226,${.75 * (1 - u)})`; g.beginPath(); g.arc(x - Math.sign(pet.vx) * u * 26, j.ry - u * 9 + i, 3 + u * 6, 0, 7); g.fill(); }   // dust
  parts.sort((a, b) => a[0] - b[0]).forEach(p => p[1]());

  const hit = pet.tap < .5 ? pet.tap - .14 : act === 'paw' || act === 'clap' ? T[act] - HIT : -1;   // every click bursts on the exact dot
  if (!desktop && hit > 0 && hit < .36) { const u = hit / .36, n = act === 'clap' ? 9 : 6; g.lineWidth = 3; g.lineCap = 'round'; for (let i = 0; i < n; i++) { const a = i * 2 * PI / n + .3, r = 12 + u * (act === 'clap' ? 16 : 9); g.strokeStyle = act === 'clap' && i % 2 ? `rgba(246,190,40,${1 - u})` : `rgba(234,76,134,${1 - u})`; g.beginPath(); g.moveTo(SPOT[0] + cos(a) * r, SPOT[1] + sin(a) * r); g.lineTo(SPOT[0] + cos(a) * (r + 6), SPOT[1] + sin(a) * (r + 6)); g.stroke(); } }
  drawDesktopBurst?.();
  if (!desktop && lie < .5) { g.fillStyle = '#fff'; g.beginPath(); g.arc(...SPOT, 5, 0, 7); g.fill(); g.fillStyle = PINK; g.beginPath(); g.arc(...SPOT, 3.2, 0, 7); g.fill(); }
  const jh = j.crown, m = dog.side;
  if (A.tug > .5) {   // sweat off Pan, and one firm no from James
    if (!still) for (let i = 0; i < 3; i++) { const u = (clock * 1.3 + i / 3) % 1; g.globalAlpha = 1 - u; g.fillStyle = '#8fd0ee'; g.beginPath(); g.ellipse(head[0] + (i - 1) * 16 + (i - 1) * u * 14, -head[1] - 27 - sin(u * PI) * 14, 2.3, 3.6, (i - 1) * .5, 0, 7); g.fill(); g.globalAlpha = 1; }
    word('NOPE.', jh[0], -jh[1] - 14, 15, '#2f6fe0', 0, pop(T.tug - .5));
  }
  if (act === 'clap' && T.clap > HIT) word('CLAP!', SPOT[0], SPOT[1] - 28, 21, '#e2701a', -.1, pop(T.clap - HIT));
  if (act === 'up') {   // both of them shout, taking turns
    ['OOH!', 'OOH!', 'AAAH!!'].forEach((s, i) => word(s, head[0] - m * (40 + i * 5), -head[1] - 10 - i * 23, 17 + i * 6, ['#e0457b', '#c93570', '#a8215a'][i], -m * .12, pop(T.up - .1 - i * .42)));
    ['WOOF!', 'WOOF!!'].forEach((s, i) => word(s, jh[0] + m * (24 + i * 6), -jh[1] - 14 - i * 25, 19 + i * 6, ['#2f6fe0', '#1d50b0'][i], m * .1, pop(T.up - .35 - i * .5)));
  }
  if (act === 'down') { word('shh…', head[0] - m * 44, -head[1] - 16, 15, '#c93570', 0, pop(T.down - .2)); word('woof…', jh[0] + m * 26, -jh[1] - 8, 10, '#2f6fe0', 0, pop(T.down - .7)); }
  if (act === 'mute' && T.mute < 2.5) { word('mmf…', head[0] - m * 40, -head[1] - 4, 13, '#7a8a70', 0, pop(T.mute - .7)); word('mmf…', jh[0] + m * 32, -jh[1] + 2, 11, '#7a8a70', 0, pop(T.mute - 1.1)); }
  if (A.pet > .5) for (let i = 0; i < 3; i++) { const u = still ? (i + .5) / 3 : (clock * .5 + i / 3) % 1; g.globalAlpha = sin(u * PI); heart(jh[0] + m * (10 + sin(u * 5 + i) * 8), -jh[1] - 12 - u * 36, .8 + u * .5); g.globalAlpha = 1; }
  if (act === 'dizzy') for (const [q, n, y] of [[head, 4, 34], [jh, 3, 6]]) for (let i = 0; i < n; i++) { const a = clock * 4 + i * 2 * PI / n; star(q[0] + cos(a) * 25, -q[1] - y + sin(a) * 7, 4.6 + sin(a), i % 2 ? '#f6be28' : '#fff3b0'); }
  if (lie > .9) for (let i = 0; i < 3; i++) { const z = still ? (i + .5) / 3 : (clock * .3 + i / 3) % 1; g.globalAlpha = sin(z * PI); g.fillStyle = '#fff'; g.font = `800 ${12 + z * 13}px system-ui`; g.textAlign = 'left'; g.fillText('z', head[0] - m * (6 + z * 20), -head[1] - 32 - z * 40); g.globalAlpha = 1; }
  const SAY = {paw: 'James jumps for it!', clap: 'High five!', up: 'Louder!', down: 'Quieter…', mute: T.mute < 2.6 ? 'Not a sound!' : 'Picking up the lead', dizzy: 'So dizzy…', log: log.way > 0 ? 'Rolling up' : 'Rolling down', wake: 'Good morning! Big stretch', load: 'Loading…'};
  const say = pet.spin ? 'Have a look round' : pet.tap < .5 ? 'Pan taps!' : SAY[act] || (tug ? 'James won’t budge!' : file.got ? 'Moving it together' : pet.walk > .3 ? A.ride > .5 ? pet.run > .5 ? 'Pan gallops on James!' : 'Pan rides James' : A.lazy > .5 ? 'James won’t walk…' : pet.run > .5 ? 'James drags Pan along!' : 'Out for a walk' : A.pet > .5 ? 'Good boy' : A.yawn > .5 ? 'Sleepy…' : pet.rest > .8 ? 'Asleep…' : pet.rest > .3 ? 'Having a rest' : 'Move, click, scroll or shake');
  if (label.textContent !== say) label.textContent = say;
}

// ---- the clearing: dark cedars behind, bright leaves in front ----
function scene() {
  const c = bg.getContext('2d'); bg.width = W * DPR; bg.height = H * DPR; c.scale(DPR, DPR);
  let n = 7; const rnd = () => (n = n * 16807 % 2147483647) / 2147483647, edge = H * .36;
  const sky = c.createLinearGradient(0, 0, 0, edge); sky.addColorStop(0, '#1f5a3f'); sky.addColorStop(1, '#3a7d50'); c.fillStyle = sky; c.fillRect(0, 0, W, edge + 40);
  for (const [col, w, k] of [['#2c6b48', 26, 9], ['#235a3d', 34, 6]]) for (let i = 0; i < k * max(1, W / 700); i++) { c.fillStyle = col; const x = rnd() * W; c.beginPath(); c.roundRect(x, -20, w * (.6 + rnd() * .5), edge + 60, 8); c.fill(); }
  for (let i = 0; i < W / 26; i++) { c.fillStyle = ['#2f7a4c', '#27694a', '#3b8a55'][i % 3]; c.beginPath(); c.ellipse(rnd() * W, rnd() * edge * .2 - 10, 60 + rnd() * 50, 24 + rnd() * 20, 0, 0, 7); c.fill(); }
  c.fillStyle = '#a8d37d'; c.fillRect(0, edge + 14, W, H);
  for (let x = -20; x < W + 30; x += 26) { c.fillStyle = x / 26 % 2 | 0 ? '#8fc468' : '#9bcc70'; c.beginPath(); c.ellipse(x, edge + 16 + rnd() * 8, 26, 15 + rnd() * 9, 0, 0, 7); c.fill(); }
  c.fillStyle = '#a8d37d'; c.beginPath(); c.ellipse(W / 2, edge + 60, W * .8, 38, 0, 0, 7); c.fill();
  c.fillStyle = '#b7dd90'; c.beginPath(); c.ellipse(W / 2, H * .68, min(W * .62, 560), H * .13, 0, 0, 7); c.fill();
  for (let i = 0; i < W * H / 9000; i++) { const x = rnd() * W, y = edge + 60 + rnd() * (H - edge - 60), k = .7 + (y / H) * .8; c.fillStyle = rnd() > .5 ? '#8cc265' : '#7fb859'; for (const a of [-.6, 0, .6]) { c.save(); c.translate(x, y); c.rotate(a); c.beginPath(); c.ellipse(0, -8 * k, 3.4 * k, 8 * k, 0, 0, 7); c.fill(); c.restore(); } }
}
function size() {
  const [vw, vh, vd] = window.__viewport();
  const first = !W; W = vw; H = vh; DPR = min(vd || 1, 3); S = baseScale;
  if (first) { goal.x = pet.x = W / 2 / S - 40 + SPOT[0]; goal.y = pet.y = H * .66 / S + SPOT[1]; dog.x = pet.x - SPOT[0] + 86; dog.y = pet.y - SPOT[1] + 5; file.x = W / S - FW - 14; file.y = H * .3 / S; }
}
addEventListener('resize', size); size();

const onButton = e => e.target.closest && e.target.closest('nav');
const aimAt = e => { lap = 0; goal.x = e.clientX / S; goal.y = e.clientY / S; goal.slow = e.pointerType !== 'mouse'; pace = 170; };
let swing = 0, turns = [];
function shaken(dx) {   // four quick changes of direction make them dizzy
  if (dx * swing < 0) { if (Math.abs(swing) > 40) turns.push(clock); swing = 0; }
  swing += dx; turns = turns.filter(t => clock - t < .9);
  if (turns.length >= 4 && act !== 'dizzy' && !file.grab) { turns = []; start('dizzy'); }
}
let press = null;
addEventListener('pointermove', e => {
  if (onButton(e) && !file.grab && !tug) return;
  if (press && !tug && hypot(e.clientX - press[0], e.clientY - press[1]) > 30) { tug = {x: dog.x, y: dog.y}; }   // held and dragged: James stays put
  if (e.pointerType === 'mouse' || e.buttons) { if (!tug) shaken(e.movementX || 0); aimAt(e); } });
addEventListener('pointerdown', e => {
  if (onButton(e)) return;
  aimAt(e); const x = goal.x - file.x, y = goal.y - file.y;
  if (e.button === 0 && x > -4 && y > -4 && x < FW + 4 && y < FH + 4) { file.grab = [x, y]; goal.tap = goal.slow = false; act = ''; return; }
  if (goal.slow) goal.tap = true; else { click(e.button); if (e.button === 0) press = [e.clientX, e.clientY]; }
});
const drop = () => { press = null; if (!tugFor) tug = null; if (file.got) { file.x = max(4, min(W / S - FW - 4, file.x)); file.y = max(4, min(H / S - FH - 90, file.y)); } file.grab = null; file.got = false; };
addEventListener('pointerup', drop); addEventListener('pointercancel', drop);
addEventListener('contextmenu', e => e.preventDefault());
addEventListener('mousedown', e => { if (e.button === 1) e.preventDefault(); });
const scroll = way => { if (act !== 'log') start('log'); T.log = 0; log.way = way; };
addEventListener('wheel', e => { if (!onButton(e) && e.deltaY) scroll(e.deltaY < 0 ? 1 : -1); }, {passive: true});
document.getElementById('moves').addEventListener('click', e => {
  const what = e.target.dataset.do; if (!what) return;
  lap = pet.spin = busy = tugFor = 0; tug = null; act = hold = ''; goal.tap = false; goal.x = pet.x; goal.y = pet.y; idle = 0;
  const go = {walk: ['lead', 125], ride: ['ride', 140], lazy: ['lazy', 115], run: ['lead', 270], gallop: ['ride', 280]}[what];
  if (go) { style = go[0]; pace = go[1]; lap = 8; moving = false; }
  else if (what === 'tug') { tug = {x: dog.x, y: dog.y}; tugFor = 4.5; goal.slow = true; pace = 130; const to = pet.x - dog.side * 85; goal.x = max(30 + SPOT[0], min(W / S - 30 + SPOT[0], to)); }
  else if (what === 'tap') click(0); else if (what === 'paw') click(2); else if (what === 'clap') click(1);
  else if (what === 'turn') pet.spin = 5; else if (what === 'load') { busy = 7; dog.ring = dog.side > 0 ? 0 : PI; }
  else if (what === 'rollup' || what === 'rolldown') { scroll(what === 'rollup' ? 1 : -1); T.log = -1.6; }
  else if (/sit|sleep|pet/.test(what)) hold = what; else start(what);
});
const tabs = document.getElementById('tabs'), options = document.getElementById('options');
let tab = 'Face';
try { const old = JSON.parse(localStorage.getItem('pan-look-2')); for (const k in PARTS) if (PARTS[k][old[k]]) pick[k] = old[k]; } catch {}
function thumb(c, p) {   // a small Pan wearing these choices
  const own = g, was = look; g = c.getContext('2d'); g.setTransform(1.6, 0, 0, 1.6, 66, 62); look = lookOf(p); parts = []; cam = {yaw: -.12, roll: 0, pivot: 0, off: [0, 0, 0]};
  benHead([0, 0, 0], -.12, 0, {shut: 0, open: 0}); parts.forEach(q => q[1]()); g = own; look = was;
}
function choose() {
  look = lookOf(pick); try { localStorage.setItem('pan-look-2', JSON.stringify(pick)); } catch {}
  tabs.innerHTML = '<button data-random>Surprise me</button>' + Object.keys(PARTS).map(k => `<button data-tab="${k}" aria-pressed="${k === tab}">${k}</button>`).join('') + '<button data-reset>Start again</button>';
  options.innerHTML = PARTS[tab].map(([n], i) => `<button data-n="${i}" aria-pressed="${i === pick[tab]}"><canvas width="132" height="132" aria-hidden="true"></canvas>${n}</button>`).join('');
  options.querySelectorAll('canvas').forEach((c, i) => thumb(c, {...pick, [tab]: i}));
}
tabs.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; const x = tabs.scrollLeft;
  if (b.dataset.tab) tab = b.dataset.tab; else for (const k in PARTS) pick[k] = 'random' in b.dataset ? Math.floor(Math.random() * PARTS[k].length) : 0;
  choose(); tabs.scrollLeft = x; });
options.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; const x = options.scrollLeft; pick[tab] = +b.dataset.n; choose(); options.scrollLeft = x; });
choose();
window.film = {pet, dog, goal, A, T, log, file, PARTS, pick, SPOT, ANCHOR, choose, update, draw, click, start, scroll, get S() { return S; }, get act() { return act; }, get style() { return style; }, get mode() { return mode; }, get moving() { return moving; }, get tug() { return tug; }, get busy() { return busy; }, get walkModes() { return walkModes; },
  setScale(k) { baseScale = k; S = k; },
  resize() { size(); },
  setLook(arr) { const keys = Object.keys(PARTS); keys.forEach((k, i) => { const n = Number(arr && arr[i]); pick[k] = Number.isInteger(n) && n >= 0 && n < PARTS[k].length ? n : 0; }); look = lookOf(pick); },
  setWalkModes(list) {
    const m = (Array.isArray(list) ? list : []).filter(x => x === 'lazy' || x === 'ride' || x === 'gallop');
    walkModes = m.length ? m : ['lazy'];
    if (!walkModes.includes(mode)) {
      walkIndex = -1; mode = '';
      if (moving) { walkIndex = 0; mode = walkModes[0]; style = mode === 'lazy' ? 'lazy' : 'ride'; }
    } else walkIndex = walkModes.indexOf(mode);
  },
  reset() { press = null; tug = null; tugFor = 0; file.grab = null; file.got = false; pet.tap = 9; pet.spin = 0; pet.run = 0; pet.walk = 0; dog.walk = 0; act = ''; hold = ''; goal.tap = false; lap = 0; busy = 0; moving = false; idle = 0; mode = ''; walkIndex = -1; for (const n in A) { A[n] = 0; T[n] = 99; } },
  set: o => { if ('hold' in o) hold = o.hold; if ('lap' in o) lap = o.lap; if ('pace' in o) pace = o.pace; if ('style' in o) style = o.style; if ('busy' in o) busy = o.busy; if ('tug' in o) tug = o.tug; if ('idle' in o) idle = o.idle; }, run: n => { while (n--) update(1 / 60); draw(); }};
let last = performance.now();
function frame(n) { update(min(.04, max(.001, (n - last) / 1000))); last = n; draw(); requestAnimationFrame(frame); }
if (!location.hash.includes('film')) requestAnimationFrame(frame);
}

    })(page, room, innerWidth, innerHeight, devicePixelRatio, on, () => 0, {hash: '#film'}, {getItem: () => null, setItem() {}});


    const james = room.film;
    window.__mcPanJames = james;
    james.file.x = -1e5; james.file.y = -1e5;

    let activeCharacter = 'punch';
    let jamesActive = false, paused = false, loadingOn = false;
    let jamesSize = 'medium', jamesLook = [0, 0, 0, 0, 0, 0, 0];
    const jamesWalk = {lazy: true, ride: true, gallop: true};
    let currentScale = BASE_SCALE;

    const scaleFor = size => BASE_SCALE * (SCALES[size] || 1);
    const walksEnabled = () => ['lazy', 'ride', 'gallop'].filter(k => jamesWalk[k]);
    let lastClient = null;
    const pointerX = () => lastClient ? lastClient.x : (Number.isFinite(appPet.x) ? appPet.x : innerWidth / 2);
    const pointerY = () => lastClient ? lastClient.y : (Number.isFinite(appPet.y) ? appPet.y : innerHeight / 2);

    function applyLook() { james.setLook(jamesLook); }
    function applyWalks() { james.setWalkModes(walksEnabled()); }

    function applyScale(next) {
      if (!james || !next || next === currentScale) return;
      const old = currentScale, pet = james.pet, goal = james.goal, dog = james.dog, sp = james.SPOT;
      const px = pet.x * old, py = pet.y * old;
      const rx = dog.x - (pet.x - sp[0]), ry = dog.y - (pet.y - sp[1]);
      james.setScale(next);
      pet.x = goal.x = px / next; pet.y = goal.y = py / next;
      dog.x = pet.x - sp[0] + rx; dog.y = pet.y - sp[1] + ry;
      james.set({tug: null});
      currentScale = next;
    }

    function sizeCanvas(w, h) {
      const d = Math.min(devicePixelRatio || 1, 3);
      const bw = Math.max(1, Math.floor(w * d)), bh = Math.max(1, Math.floor(h * d));
      if (appCv.width !== bw || appCv.height !== bh) { appCv.width = bw; appCv.height = bh; }
      const ws = w + 'px', hs = h + 'px';
      if (appCv.style.width !== ws) appCv.style.width = ws;
      if (appCv.style.height !== hs) appCv.style.height = hs;
      if (appCv.style.left !== '0px') appCv.style.left = '0px';
      if (appCv.style.top !== '0px') appCv.style.top = '0px';
    }

    // while James is being dragged (and until he has returned) draw over the whole
    // monitor viewport so the stationary James and the lead are never clipped
    function canvasNeedsRoom() {
      const j = james;
      const rx = j.dog.x - (j.pet.x - j.SPOT[0]), ry = j.dog.y - (j.pet.y - j.SPOT[1]);
      return !!j.tug || j.A.tug > .02 || Math.hypot(rx, ry) > 115;
    }

    function layoutCanvas() {
      const j = james, s = currentScale, px = j.pet.x * s, py = j.pet.y * s;
      if (canvasNeedsRoom()) {
        sizeCanvas(Math.max(1, Math.round(innerWidth)), Math.max(1, Math.round(innerHeight)));
        j.ANCHOR[0] = px; j.ANCHOR[1] = py;
        appCv.style.transform = 'translate(0px,0px)';
      } else {
        sizeCanvas(CANVAS_W, CANVAS_H);
        j.ANCHOR[0] = BASE_ANCHOR[0]; j.ANCHOR[1] = BASE_ANCHOR[1];
        appCv.style.transform = `translate(${px - BASE_ANCHOR[0]}px,${py - BASE_ANCHOR[1]}px)`;
      }
    }

    function syncCanvas() {
      james.resize();                  // updates the engine's W/H/DPR/S; the canvas stays local
      layoutCanvas();
    }

    function ensureCanvas() { layoutCanvas(); }

    function placeAt(x, y) {
      const sp = james.SPOT, s = currentScale;
      james.pet.x = james.goal.x = x / s;
      james.pet.y = james.goal.y = y / s;
      james.pet.vx = james.pet.vy = 0; james.pet.walk = 0; james.pet.tap = 9; james.pet.rest = 0; james.pet.spin = 0;
      james.dog.x = james.pet.x - sp[0] + 86; james.dog.y = james.pet.y - sp[1] + 5;
      james.dog.vx = james.dog.vy = 0; james.dog.walk = 0; james.dog.sit = 0; james.dog.lie = 0;
      james.file.x = james.file.y = -1e5; james.file.grab = null; james.file.got = false;
    }

    function activateJames() {
      jamesActive = true; window.__mcBurstPink = true;
      currentScale = scaleFor(jamesSize);
      james.setScale(currentScale);
      syncCanvas();
      applyLook();
      applyWalks();
      james.reset();
      placeAt(pointerX(), pointerY());
      james.set({busy: loadingOn ? 1e9 : 0});
    }

    function deactivateJames() {
      jamesActive = false; window.__mcBurstPink = false;
      appPet.x = appGoal.x; appPet.y = appGoal.y; appPet.vx = appPet.vy = 0;
      if (window.__mcPunchApplyGeometry) window.__mcPunchApplyGeometry();
      else {
        appCv.style.width = '640px'; appCv.style.height = '560px';
        appCv.width = 640 * DPR; appCv.height = 560 * DPR;
      }
    }

    function relaxDuringPause() {
      if (jamesActive) james.reset();
    }

    function jamesVolume(say) {
      if (![-1, 0, 1].includes(say) || !appSettings.volume || paused) return;
      james.start(say > 0 ? 'up' : say < 0 ? 'down' : 'mute');
    }

    const baseSettings = window.__mcSettings;
    window.__mcSettings = s => {
      if (!s || typeof s !== 'object') return baseSettings(s);
      if (['james', 'punch', 'spider'].includes(s.character)) activeCharacter = s.character;
      if (['small', 'medium', 'large'].includes(s.jamesSize)) jamesSize = s.jamesSize;
      if (Array.isArray(s.jamesLook)) jamesLook = s.jamesLook;
      if (s.jamesWalks && typeof s.jamesWalks === 'object') {
        for (const k of ['lazy', 'ride', 'gallop']) if (typeof s.jamesWalks[k] === 'boolean') jamesWalk[k] = s.jamesWalks[k];
      }
      const out = baseSettings(s);      // Punch engine: handles punchStyle/size/walks/volume and its own geometry
      const wantJames = activeCharacter === 'james';
      if (wantJames) {
        if (!jamesActive) activateJames();
        else {
          applyLook(); applyWalks(); applyScale(scaleFor(jamesSize));
          ensureCanvas();
        }
      } else if (jamesActive) deactivateJames();
      appSettings.character = activeCharacter;
      return out;
    };

    const baseUpdate = window.update;
    window.update = function update(dt) {
      if (jamesActive) { clock += dt; return james.update(dt); }   // bridge heartbeat reads the page clock
      return baseUpdate.apply(this, arguments);
    };
    const baseDraw = window.draw;
    window.draw = function draw() {
      if (jamesActive) {
        ensureCanvas();
        james.draw();
        return;
      }
      return baseDraw.apply(this, arguments);
    };

    const baseStartScroll = window.startScroll;
    window.startScroll = function startScroll(way, from) {
      if (jamesActive) { if (!paused) james.scroll(way); return; }
      return baseStartScroll.apply(this, arguments);
    };
    const baseStartVoice = window.startVoice;
    window.startVoice = function startVoice(say, system) {
      if (jamesActive) { jamesVolume(say); return; }
      return baseStartVoice.apply(this, arguments);
    };
    const baseVolume = window.__mcVolume;
    window.__mcVolume = function (say) {
      if (jamesActive) { jamesVolume(say); return; }
      return baseVolume ? baseVolume(say) : undefined;
    };
    const baseLoading = window.__mcLoading;
    window.__mcLoading = function (on) {
      loadingOn = !!on;
      if (jamesActive && !paused) james.set({busy: on ? 1e9 : 0});
      return baseLoading ? baseLoading(on) : undefined;
    };
    const baseSetPaused = window.__mcSetPaused;
    window.__mcSetPaused = function (on) {
      paused = !!on;
      if (paused) relaxDuringPause();
      return baseSetPaused ? baseSetPaused(on) : undefined;
    };

    const normEvent = (e, dx = 0) => ({
      clientX: e.clientX, clientY: e.clientY, button: e.button, buttons: e.buttons,
      pointerType: e.pointerType || 'mouse', movementX: e.movementX || dx || 0,
      target: {closest: () => null}
    });
    const fireJames = (type, ev) => { for (const fn of handlers[type] || []) fn(ev); };
    let lastClientX = null;
    addEventListener('pointermove', e => {
      const dx = lastClientX == null ? 0 : e.clientX - lastClientX;
      lastClientX = e.clientX;
      lastClient = {x: e.clientX, y: e.clientY};
      if (jamesActive) fireJames('pointermove', normEvent(e, dx));
    });
    addEventListener('pointerdown', e => {
      lastClientX = e.clientX;
      lastClient = {x: e.clientX, y: e.clientY};
      if (jamesActive) fireJames('pointerdown', normEvent(e));
    });
    addEventListener('pointerup', e => { if (jamesActive) fireJames('pointerup', normEvent(e)); });
    addEventListener('pointercancel', e => { if (jamesActive) fireJames('pointercancel', normEvent(e)); });
    addEventListener('resize', () => {
      if (!jamesActive) return;
      james.set({tug: null});          // new monitor: re-anchor drag on its pointer, never draw across monitors
      placeAt(pointerX(), pointerY());
      syncCanvas();
    });
  }

  const boot = () => {
    install();
    if (!window.__mcPanJamesInstalled) setTimeout(boot, 0);
  };
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', boot, {once: true}); else boot();
})();
