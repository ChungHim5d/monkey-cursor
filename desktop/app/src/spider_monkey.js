// Desktop-owned Spider Monkey engine for the Windows overlay.
// windows.rs injects this file after pan_james.js; index.html stays untouched.
(() => {
  const SIZES = {small: .7, medium: 1, large: 1.4};

  function install() {
    if (window.__mcSpiderInstalled) return;
    if (typeof window.draw !== 'function' || typeof window.update !== 'function' ||
        typeof window.__mcSettings !== 'function' || typeof window.startScroll !== 'function') return;
    window.__mcSpiderInstalled = true;

    const appCv = cv;
    const appPet = pet;
    const appGoal = goal;
    const appSettings = settings;
    const realDoc = document;
    const el = tag => realDoc.createElement(tag);
    let proxyW = 0, proxyH = 0;
    const canvasProxy = {
      get width() { return proxyW; }, set width(v) { proxyW = v; },
      get height() { return proxyH; }, set height(v) { proxyH = v; },
      get style() { return appCv.style; },
      getContext(type) { return appCv.getContext(type); }
    };
    const fileEl = el('div');
    const parts = {pet: canvasProxy, bg: el('canvas'), state: el('p'), file: fileEl, tabs: el('div'), options: el('div'), moves: el('div')};
    const page = {getElementById: id => parts[id]};
    const handlers = {};
    const on = (type, fn) => { (handlers[type] ||= []).push(fn); };
    const room = {};

    (function (document, window, innerWidth, innerHeight, devicePixelRatio, addEventListener, requestAnimationFrame, location, localStorage) {

const cv = document.getElementById('pet'), bg = document.getElementById('bg'), label = document.getElementById('state');
let g = cv.getContext('2d');
const W = 800, H = 720, ROOT = [400, 420], BASE_SZ = 1.3, SPOT = [-56, -94]; let SZ = BASE_SZ;   // feet in the canvas; click point relative to the feet, the same as Punch's
const DPR = Math.min(devicePixelRatio || 1, 3);
cv.width = W * DPR; cv.height = H * DPR;
const FURS = {   // paw: his hands and feet, a little lighter so they show against his fur
  black: {cap: '#574a43', head: '#332b27', mask: '#332b27', body: '#75675b', limb: '#332b27', paw: '#5a4c44', shade: '#28211e', belly: '#d3c7b6', skin: '#f3c0a6'},
  brown: {cap: '#96562f', head: '#96562f', mask: '#3b2a22', body: '#96562f', limb: '#3b2a22', paw: '#62473a', shade: '#2e201a', belly: '#d9a877', skin: '#f2b295'},
  golden: {cap: '#d39a4c', head: '#d39a4c', mask: '#4a3424', body: '#d39a4c', limb: '#b67a33', paw: '#7a5030', shade: '#996428', belly: '#f3dba8', skin: '#f5c3a4'},
  silver: {cap: '#8d9096', head: '#8d9096', mask: '#43444a', body: '#a5a8ad', limb: '#6b6e75', paw: '#46484e', shade: '#595c63', belly: '#e6e4df', skin: '#f0bfae'},
  // from the owner's photos. tail: its colour at the root and at the tip. cheek: the fur at the sides of his face
  chest: {cap: '#29262c', head: '#29262c', mask: '#1c1a1e', body: '#3d393f', limb: '#29262c', paw: '#4d484f', shade: '#1d1b20', belly: '#ebe3d2', cheek: '#cfb78f', skin: '#f3c0a6'},
  honey: {cap: '#d97f2c', head: '#d97f2c', mask: '#2b2422', body: '#f0cd94', limb: '#e3b876', paw: '#352c29', shade: '#c99a5a', belly: '#f9ebcb', cheek: '#f6dcaa', tail: ['#e3b876', '#cf742a'], skin: '#f3c0a6'},
  rust: {cap: '#3f2d26', head: '#3f2d26', mask: '#2a1f1b', body: '#c65a20', limb: '#3f2d26', paw: '#624a3f', shade: '#2d1f1a', belly: '#e6bf90', cheek: '#dfbb8d', tail: ['#8a4320', '#3f2d26'], skin: '#f3c0a6'},
  jet: {cap: '#2b292f', head: '#2b292f', mask: '#1b191e', body: '#3a373f', limb: '#2b292f', paw: '#4b4851', shade: '#1d1b21', belly: '#4a4650', cheek: '#3a373f', skin: '#f3c0a6'},
  amber: {cap: '#6a4433', head: '#6a4433', mask: '#2a2320', body: '#dd8a38', limb: '#40322e', paw: '#64524b', shade: '#2f2421', belly: '#f6edd8', cheek: '#fbf5e6', tail: ['#dd8a38', '#40322e'], skin: '#f3c0a6'},
};
let C = FURS.black, parts;
const INK = '#1f120b', ORD = '#c95a12', VINE = '#8a5f38', LEAF = '#3f8a45';
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;

// ---- maths: x = his side, y = up, z = the way he faces ----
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
const view = p => { const q = turn([p[0], p[1] - cam.pivot, p[2]]); return [q[0] + cam.shift, q[1] + cam.pivot * cos(PITCH), q[2]]; };
function bend(a, b, l1, l2, hint) {   // where the elbow or knee goes
  const v = b.map((n, i) => n - a[i]), len = hypot(...v) || 1, d = min(len, l1 + l2 - .01), u = v.map(n => n / len);
  const along = (l1 * l1 - l2 * l2 + d * d) / (2 * d), out = Math.sqrt(max(0, l1 * l1 - along * along));
  const dot = hint[0] * u[0] + hint[1] * u[1] + hint[2] * u[2], h = hint.map((n, i) => n - dot * u[i]), hl = hypot(...h) || 1;
  return [a.map((n, i) => n + u[i] * along + h[i] / hl * out), a.map((n, i) => n + u[i] * d)];
}

const ground = ([x, y, z]) => [x, y * cos(PITCH) - z * sin(PITCH), z * cos(PITCH) + y * sin(PITCH)];

let rim = 1;   // how far out a shape is held once it has turned out of sight
function drawBurst(ctx, x, y, b) {
  ctx.strokeStyle = `rgba(201,90,18,${1 - b})`; ctx.lineWidth = 3; ctx.lineCap = 'round';
  for (let i = 0; i < 6; i++) { const a = i * PI / 3 + .3, r = 11 + b * 8; ctx.beginPath(); ctx.moveTo(x + cos(a) * r, y + sin(a) * r); ctx.lineTo(x + cos(a) * (r + 5), y + sin(a) * (r + 5)); ctx.stroke(); }
}
const part = (d, fn) => parts.push([d, fn]);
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
// paint a flat shape onto a round head, so it slides round as he turns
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
      if (t[2] > 0) seen++; else { const n = hypot(t[0], t[1]) || 1; t[0] *= rim / n; t[1] *= rim / n; }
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
const SWIRL = Array.from({length: 25}, (_, i) => { const a = i / 24 * 3.5 * PI, r = .03 + i / 24 * .18; return [r * cos(a), r * sin(a)]; });   // dizzy eye, like ๑
function scene(W = innerWidth, H = innerHeight) {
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

// ---- body parts ----
function limb(ps, radii, lift1 = 0, lift2 = 0) {   // one soft curve with a shaded underside, as on Punch
  const [a, b, c] = ps.map(view), k = b.map((v, i) => v * 1.7 - (a[i] + c[i]) * .35), N = 20;
  const at = Array.from({length: N + 1}, (_, i) => { const t = i / N, u = 1 - t; return a.map((v, j) => u * u * v + 2 * u * t * k[j] + t * t * c[j]); });
  const r = i => i < N / 2 ? mix(radii[0], radii[1], i / N * 2) : mix(radii[1], radii[2], i / N * 2 - 1);
  const half = (from, to, d) => [[-.3, C.shade, 0], [0, C.limb, 1]].forEach(([back, col, lit]) => part(d + back, () => {
    for (let i = max(0, from - lit * 5); i < min(N, to + lit * 3); i++) { const up = lit * 1.2 * ease((i / N - .1) / .45); line([at[i], at[i + 1]].map(q => [q[0], q[1] + up]), r(i) + r(i + 1) - up * 2, col); }
  }));
  half(0, N / 2, (a[2] + b[2]) / 2 + lift1); half(N / 2, N, (b[2] + c[2]) / 2 + lift2);
}
function paw(from, p, grip, lift, big = 1) {   // a soft mitten, longer than Punch's and with no thumb, ending in three round fingertips held together
  const a = view(from), q = view(p), f = turn([0, 0, 1]), flat = ease((13 - p[1]) / 6);
  let u = [q[0] - a[0], q[1] - a[1]]; const n = hypot(...u) || 1; u = u.map((v, i) => mix(v / n, f[i], flat));
  const m = max(.5, hypot(...u)), k = hypot(...u) || 1; u = u.map(v => v / k);
  const at = (along, side) => [q[0] + u[0] * along - u[1] * side, q[1] + u[1] * along + u[0] * side], long = mix(5.5, 2.5, grip) * m * big;
  part(q[2] + lift, () => {
    line([at(-1, 0), at(long, 0)], 11.5 * big, C.paw);
    for (const s of [-1, 1, 0]) line([at(0, s * 3), at(long + (s ? 2.2 : 3.6) * m, s * 3.5)], 5.2 * big, C.paw);
  });
}
const blendCol = (a, b, t) => '#' + [1, 3, 5].map(i => Math.round(mix(parseInt(a.slice(i, i + 2), 16), parseInt(b.slice(i, i + 2), 16), t)).toString(16).padStart(2, '0')).join('');
function tail(ps, lift) {   // a smooth line through the points, cut into short pieces so it can pass behind him and in front again
  const q = ps.map(view), pts = [];
  for (let i = 0; i < q.length - 1; i++) for (let j = 0; j < 8; j++) {
    const t = j / 8, [a, b, c, d] = [q[max(0, i - 1)], q[i], q[i + 1], q[min(q.length - 1, i + 2)]];
    pts.push(b.map((v, k) => .5 * (2 * v + (c[k] - a[k]) * t + (2 * a[k] - 5 * v + 4 * c[k] - d[k]) * t * t + (3 * v - a[k] - 3 * c[k] + d[k]) * t ** 3)));
  }
  pts.push(q[q.length - 1]);
  for (let i = 0; i < pts.length - 1; i++) part((pts[i][2] + pts[i + 1][2]) / 2 + lift * ease(i / pts.length * 2 - .4), () => line([pts[i], pts[i + 1]], mix(10, 7.2, i / pts.length), C.tail ? blendCol(...C.tail, ease(i / pts.length * 1.7 - .35)) : C.limb));
}
// ---- his looks: the first choice in each list is the usual one ----
// a type, one from each of the owner's photos, brings a hair and a fur. Its own face and eye colours show only until he picks others, which then stay on every type
const PARTS = {
  Type: [['Natural', {}, 'Natural', 'Black'], ['Fringe', {skin: '#e0935f'}, 'Fringe', 'Cream chest'], ['Honey', {skin: '#7d726e'}, 'Halo', 'Honey'], ['Rust', {skin: '#fbd9c2'}, 'Natural', 'Rust'], ['Woolly', {skin: '#b9aca6', iris: '#7fb0e6', pupil: .42}, 'Woolly', 'Jet black'], ['Amber', {skin: '#7d726e'}, 'Whiskers', 'Amber'], ['Bowl cut', {skin: '#d9705a'}, 'Bowl cut', 'Jet black']],
  Face: [['Rings', {}], ['Heart', {face: 'heart'}], ['Goggles', {face: 'goggles'}], ['Dark', {face: 'dark'}], ['Baby', {face: 'baby'}]],
  'Face colour': [['Own', {}], ['Peach', {skin: '#f3c0a6'}], ['Light', {skin: '#fbd9c2'}], ['Rose', {skin: '#ee9f93'}], ['Deep', {skin: '#c98a62'}], ['Orange', {skin: '#e0935f'}], ['Red', {skin: '#d9705a'}], ['Grey', {skin: '#b9aca6'}], ['Charcoal', {skin: '#7d726e'}]],
  Mouth: [['Smile', {}], ['Grumpy', {mouth: 'grumpy'}], ['Grin', {mouth: 'grin'}], ['Tongue', {mouth: 'tongue'}], ['Whistle', {mouth: 'whistle'}]],
  Ears: [['Medium', {}], ['Small', {ears: .72}], ['Big', {ears: 1.4}]],
  Eyes: [['Medium', {}], ['Small', {eyes: .8}], ['Big', {eyes: 1.2}], ['Sleepy', {lid: 1}]],
  'Eye colour': [['Own', {}], ['Dark', {iris: 0, pupil: 0}], ['Brown', {iris: '#8a4b22', pupil: 0}], ['Blue', {iris: '#7fb0e6', pupil: .42}], ['Green', {iris: '#7fbf6a', pupil: .42}], ['Amber', {iris: '#e8a52e', pupil: .42}]],
  Hair: [['Natural', {}], ['Fringe', {hair: 'fringe'}], ['Halo', {hair: 'halo'}], ['Woolly', {hair: 'woolly'}], ['Whiskers', {hair: 'whiskers'}], ['Bowl cut', {hair: 'bowl'}], ['Messy', {hair: 'messy'}], ['Fluffy', {hair: 'fluffy'}], ['Mohawk', {hair: 'mohawk'}], ['Parted', {hair: 'parted'}], ['Swept', {hair: 'swept'}], ['Long', {hair: 'long'}], ['Tuft', {hair: 'tuft'}], ['Curl', {hair: 'curl'}], ['Smooth', {hair: 'none'}]],
  Fur: [['Black', FURS.black], ['Brown', FURS.brown], ['Golden', FURS.golden], ['Silver', FURS.silver], ['Cream chest', FURS.chest], ['Honey', FURS.honey], ['Rust', FURS.rust], ['Jet black', FURS.jet], ['Amber', FURS.amber]],
};
const pick = Object.fromEntries(Object.keys(PARTS).map(k => [k, 0]));
const lookOf = p => Object.assign({}, FURS.black, ...['Fur', ...Object.keys(PARTS).filter(k => k !== 'Fur')].map(k => PARTS[k][p[k]][1]));
const withType = (p, i) => ({...p, Type: i, Hair: PARTS.Hair.findIndex(h => h[0] === PARTS.Type[i][2]), Fur: PARTS.Fur.findIndex(f => f[0] === PARTS.Type[i][3])});
const crownOf = (list, long) => list.map((d, i) => { const v = unit(d); return [v, v.map((n, j) => n * (long + (i % 3) * .07) + (j ? 0 : i % 2 ? .07 : -.07)), .24]; });
const TOP9 = [[-.95, .5, .1], [-.72, .8, .15], [-.38, 1, .2], [0, 1.08, .25], [.36, 1, .2], [.72, .8, .15], [.95, .5, .1], [-.5, .85, -.4], [.5, .85, -.4], [0, .95, -.45]];
// each lock is [root, tip, half its width], on a head of radius 1: x his side, y up, z forward
const HAIR = {
  messy: crownOf(TOP9, 1.2),
  mohawk: [.75, .4, 0, -.4, -.8].map((a, i) => [[0, cos(a), sin(a)], [i % 2 ? .06 : -.06, cos(a) * 1.55, sin(a) * 1.5 - .06], .3]),
  parted: [-1, 1].flatMap(s => [[[s * .8, .6, .15], [s * 1.42, .3, .1], .26], [[s * .78, .62, -.3], [s * 1.36, .42, -.3], .26]]),
  swept: [[[-.55, .8, .2], [.1, 1.36, .25], .34], [[-.15, .97, .2], [.62, 1.36, .2], .34], [[.3, .93, .2], [1.08, 1.12, .1], .34], [[.65, .74, .15], [1.32, .72, .05], .3], [[0, .9, -.45], [.62, 1.25, -.5], .32]],
  long: crownOf([[-.55, .9, .2], [-.2, 1.06, .2], [.2, 1.06, .2], [.55, .9, .2], [0, .95, -.45]], 1.1),
  tuft: [[[-.16, .96, .2], [-.36, 1.42, .2], .16], [[0, .98, .2], [.02, 1.58, .2], .17], [[.16, .96, .2], [.4, 1.4, .2], .16]],
  none: [], fluffy: [], curl: [],
};
// the owner's photo: a smooth cap combed down from a point on his forehead, and pale cheek fur sticking out at the sides
const CHEEKS = [-1, 1].flatMap(s => [[[.8, .3], [1.2, .72], .24], [[.88, .1], [1.36, .36], .28], [[.9, -.16], [1.34, -.04], .3], [[.84, -.4], [1.2, -.46], .28], [[.62, -.64], [.92, -.9], .24]].map(([a, b, w]) => [[s * a[0], a[1], .12], [s * b[0], b[1], .06], w]));
const both = h => [...h, ...h.slice(1, -1).reverse().map(([x, y]) => [-x, y])];
const PEAK = [[0, .8], [.1, .62], [.34, .47], [.66, .44], [.82, .2], [.8, -.2], [.6, -.6], [.3, -.9], [0, -.95]];
const CHEEK = [[.8, .3], [1.04, .34], [1.12, -.05], [1.02, -.48], [.78, -.86], [.42, -1], [.3, -.86], [.46, -.62], [.62, -.36], [.75, -.08]];
const longer = (k, n = 1) => CHEEKS.map(([a, b, w]) => [a, a.map((v, i) => mix(v, b[i], k)), w * n]);
const TOPKNOT = [[[-.1, .97, 0], [.12, 1.13, 0], .15], [[.1, .97, 0], [.34, 1.09, 0], .15]];
const sharp = pts => pts.flatMap(p => [p, p]);   // painted shapes have round corners unless a point is there twice
const CROWN = Array.from({length: 13}, (_, i) => { const a = (12 + i * 13) * PI / 180; return [cos(a) * 1.04, sin(a) * 1.04]; });   // over the top of his head, right to left
const OVAL = ring(0, -.12, .76, .78);
// top: locks on the crown. cheeks: locks at the sides, pale with a pale patch in front, or in the colour of his cap. fringe: painted over his forehead last
const FURRY = {
  natural: {top: TOPKNOT, cheeks: CHEEKS, pale: 1, front: both(PEAK)},
  fringe: {top: crownOf(TOP9, 1.12), cheeks: longer(.62), pale: 1, front: OVAL, fringe: sharp([[-.97, .1], [-.8, .34], [-.68, .2], [-.5, .43], [-.34, .3], [-.18, .5], [.02, .27], [.16, .47], [.38, .3], [.5, .45], [.7, .22], [.8, .36], [.97, .1]])},
  halo: {top: crownOf([[-.95, .35, 0], [-.85, .62, .05], [-.62, .85, .05], [-.32, 1, .05], [0, 1.05, .05], [.32, 1, .05], [.62, .85, .05], [.85, .62, .05], [.95, .35, 0]], 1.1).map(([a, b]) => [a, b, .26]), cheeks: longer(.85, 1.1), pale: 1, front: OVAL},
  woolly: {puffs: 1, top: [], cheeks: longer(.5), front: both(PEAK)},
  whiskers: {top: TOPKNOT.slice(0, 1), cheeks: longer(1.5, 1.15), pale: 1, front: OVAL},
  bowl: {top: [], straps: 1, cheeks: [], front: OVAL, fringe: [[-1.02, .02], [-.9, -.12], [-.8, .06], [-.7, .26], [-.5, .4], [-.2, .45], [.1, .4], [.4, .3], [.62, .16], [.8, -.06], [.9, -.2], [1.02, .02]]},
};
const FUZZ = [[-.98, -.3], [-1.02, 0], [-.98, .3], [-.85, .6], [-.62, .86], [-.32, 1.03], [0, 1.1], [.32, 1.03], [.62, .86], [.85, .6], [.98, .3], [1.02, 0], [.98, -.3]];
const PUFFS = [[-1, .3, 0], [-.86, .72, .1], [-.5, 1, .15], [0, 1.14, .15], [.5, 1, .15], [.86, .72, .1], [1, .3, 0], [-.5, .9, -.5], [.5, .9, -.5], [0, .75, -.8]];
const HEART = [[0, .34], [.2, .5], [.5, .52], [.74, .3], [.72, -.04], [.52, -.32], [.46, -.6], [.2, -.8], [0, -.82]];
function monkeyHead(c, nod, tilt, shut, dazed, mouth, wide) {
  const r = 24, q = view(c), y = cam.yaw, L = C;
  if (Math.abs(y) < 1.4) cam.yaw *= .62;   // going sideways he still looks at you
  const h = painter(q, r, axes(nod, tilt)); cam.yaw = y;
  const F = L.face || 'rings', eyeY = F === 'baby' ? -.04 : .04, apart = F === 'baby' ? .38 : .34, mY = F === 'baby' ? -.5 : -.46;
  part(h.q[2] + 4, () => {
    const style = L.hair || 'natural', furry = FURRY[style], top = furry ? L.cap : L.head, cheek = L.cheek || L.belly;
    const E = L.ears || 1, front = h.front > -.1;
    if (!furry || E > 1) for (const s of [-1, 1]) { const e = h.put(s * (.97 + (E - 1) * .22), (E - 1) * .2 - .02, -.05); disc(e, 6.6 * E, L.mask); if (front) disc(e, 3.7 * E, L.skin); }
    if (furry?.puffs) for (const [x, y] of FUZZ) { disc(h.put(x * .94, y * .94, .1), 5.6, top); disc(h.put(x * .8, y * .84, -.45), 6, top); }
    if (furry?.straps) for (const s of [-1, 1]) for (const z of [.15, -.2]) line(Array.from({length: 9}, (_, i) => { const t = i / 8; return h.put(s * (.8 + .22 * sin(t * PI * .8)), .55 - t * 1.2, z); }), 10, top);
    if (style === 'fluffy') for (const p of PUFFS) disc(h.put(...p.map(v => v * .96)), 7.6, L.head);
    if (style === 'parted') for (const s of [-1, 1]) for (const [x, y, z, k] of [[.42, .84, .25, 11.5], [.72, .62, .2, 9.5], [.5, .72, -.4, 11]]) disc(h.put(s * x, y, z), k, L.head);   // two soft halves with a dip between them
    if (style === 'long') for (const s of [-1, 1]) for (const [z, end] of [[.12, -1.02], [-.3, -1.12]]) line([h.put(s * .8, .5, z), h.put(s * 1.04, 0, z), h.put(s * 1.08, -.55, z), h.put(s * .96, end, z)], 11, L.head);
    if (style === 'curl') { const a = Array.from({length: 22}, (_, i) => { const t = i / 21, w = t * 5.4, k = .3 * (1 - t * .75); return h.put(.24 - k * cos(w) * 1 + .06, 1.18 + k * sin(w) * 1 - (1 - t) * .16, .15); }); line([h.put(-.02, .9, .15), ...a], 5, L.head); }
    for (const [a, tip, w, col = top] of furry ? [...furry.top, ...furry.cheeks.map(l => [...l, furry.pale ? cheek : top])] : HAIR[style]) {   // each lock is a soft-pointed triangle standing on his head
      const base = h.put(...a.map(v => v * .84)), end = h.put(...tip), d = [end[0] - base[0], end[1] - base[1]], n = hypot(...d) || 1, sx = -d[1] / n * w * r, sy = d[0] / n * w * r;
      g.fillStyle = g.strokeStyle = col; g.lineWidth = 2.5; g.lineJoin = 'round'; g.beginPath(); g.moveTo(base[0] + sx, -base[1] - sy); g.lineTo(end[0], -end[1]); g.lineTo(base[0] - sx, -base[1] + sy); g.closePath(); g.fill(); g.stroke();
    }
    disc(h.q, r, top);
    if (furry) {
      h.paint(furry.front, L.mask);
      if (furry.pale) for (const s of [-1, 1]) { rim = 1.07; h.paint(CHEEK.map(([u, v]) => [s * u, v]), cheek); rim = 1; }
    } else if (L.mask !== L.head) h.paint(ring(0, -.12, .74, .72), L.mask);
    const S = L.skin;
    if (F === 'heart') h.paint(both(HEART), S);
    else {
      const [rx, ry] = {rings: [.33, .35], goggles: [.42, .45], dark: [.27, .3], baby: [.35, .37]}[F];
      for (const s of [-1, 1]) h.paint(ring(s * (F === 'goggles' ? .39 : apart + .02), eyeY, rx, ry), S);
      if (F === 'dark') h.paint(ring(0, -.49, .36, .28), S);
      else { h.paint(ring(0, mY, F === 'baby' ? .33 : .4, F === 'baby' ? .27 : .33), S); h.paint(ring(0, -.2, .15, .2), S); }
    }
    if (furry?.fringe) h.paint([...furry.fringe, ...CROWN], top);
    if (F === 'baby') for (const s of [-1, 1]) h.paint(ring(s * .5, -.3, .12, .08), '#ee8f86');
    const K = (L.eyes || 1) * (1 + wide * .15) * (F === 'baby' ? 1.1 : F === 'dark' ? .92 : 1), lid = L.lid && !wide;
    for (const s of [-1, 1]) {
      const ex = s * apart;
      if (shut > .6) h.paint(arc(ex, eyeY - .02, .15, .1), INK, 2);
      else if (dazed) h.paint(SWIRL.map(([u, v]) => [ex + u, eyeY + v]), INK, 1.6);
      else {
        const rx = .175 * K, ry = .2 * K * (1 - shut);
        if (L.iris) { const k = L.pupil ? .82 : 1; if (L.pupil) h.paint(ring(ex, eyeY, rx * 1.08, ry * 1.08), INK); h.paint(ring(ex, eyeY, rx * k, ry * k), L.iris); h.paint(ring(ex, eyeY, rx * (L.pupil || .62), ry * (L.pupil || .62)), INK); } else h.paint(ring(ex, eyeY, rx, ry), INK);
        if (shut < .3) h.paint(ring(ex + .06, eyeY + (lid ? -.07 : .08), lid ? .04 : .055), '#fff');
        if (lid) { const to = eyeY - ry * .12, ti = eyeY + ry * .3, o = s * rx; h.paint([[ex - o * 1.4, eyeY + ry * 1.3], [ex + o * 1.4, eyeY + ry * 1.3], [ex + o * 1.5, to], [ex, (to + ti) / 2 + .03], [ex - o * 1.5, ti]], S); h.paint([[ex - o * 1.05, ti - .01], [ex, (to + ti) / 2 + .03], [ex + o * 1.05, to]], INK, 1.6); }
      }
      h.paint(ring(s * .075, F === 'dark' ? -.36 : -.29, .04), INK);
    }
    const M = L.mouth || 'smile', my = F === 'dark' ? -.54 : F === 'baby' ? -.52 : -.5;
    if (mouth > .1) { h.paint(ring(0, -.55, .11 + mouth * .07, mouth * .19), '#5b2a22'); h.paint(ring(0, -.55 - mouth * .09, .1 * mouth, .07 * mouth), '#e58f86'); }
    else if (M === 'grumpy') h.paint(arc(0, my - .07, .16, -.08), INK, 1.7);
    else if (M === 'grin') { h.paint([[-.22, my + .04], [0, my + .02], [.22, my + .04], [.16, my - .1], [0, my - .17], [-.16, my - .1]], '#5b2a22'); h.paint([[-.17, my + .02], [0, my + .01], [.17, my + .02], [.13, my - .05], [0, my - .06], [-.13, my - .05]], '#fff'); }
    else if (M === 'whistle') h.paint(ring(0, my - .05, .06, .07), '#5b2a22');
    else { if (M === 'tongue') h.paint(ring(.05, my - .13, .075, .1), '#e5736f'); h.paint(arc(0, my, .17, .08), INK, 1.7); }
  });
}

// ---- state ----
const now = () => performance.now() / 1000;
const pet = {x: innerWidth / 2, y: innerHeight / 2, vx: 0, vy: 0, yaw: -.25, step: 0, dist: 0, sway: 0, swayV: 0, tap: 9, paw: -1, dizzy: 9, wake: 9, scroll: 9, way: 1, high: 0, rope: 0, load: 0, voice: 9, say: 0, moving: false, mode: 'walk', running: false, hold: 0, dir: -1};
const POSES = ['walk', 'upright', 'swing', 'run', 'sleep', 'dizzy', 'loud', 'soft', 'mute', 'climb', 'hang', 'load'];
const on = Object.fromEntries(POSES.map(p => [p, 0]));   // how much of each pose he is in, 0 to 1
const goal = {x: pet.x, y: pet.y, slow: false, tap: false};
const fileEl = document.getElementById('file'), file = {x: innerWidth * .16, y: innerHeight * .34};
let grab = null, got = false, idle = 1, clock = 0, stroll = 0, lap = 'walk', state = 'sit';
const WALKS = ['walk', 'upright', 'swing'], CALLS = {louder: 1, softer: -1, mute: 0}; let walkModes = WALKS.slice();
const SAYS = {sit: 'Sitting', walk: 'Walking…', upright: 'Walking upright…', swing: 'Swinging…', run: 'Running…', sleep: 'Zzz…', dizzy: 'Dizzy…', loud: 'Volume up…', soft: 'Volume down…', mute: 'Muted…', climb: 'Climbing…', hang: 'Hanging by his tail…', load: 'Loading…'};
const SPEED = {dizzy: 7, sleep: 3.5, climb: 9, hang: 8, load: 8};
const DAZED = 3.4, WOKEN = 1.9, VOICE = 2.3, WORDS = [.3, .65, 1], HANG = .7, TOP = still ? 0 : 100, SLEEPY = 6;
const heading = (vx, vy) => { const a = Math.atan2(vx, vy); return Math.abs(a) < 2 ? a * .68 : a; };
const busyNow = () => pet.dizzy < DAZED;
function calm() { pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; }
function stay() { stroll = 0; goal.x = pet.x; goal.y = pet.y; goal.tap = false; }
function startTap(paw = -1) { pet.tap = 0; pet.paw = paw; idle = 1; }   // left click -1: a hand. Right click 1: his tail. Middle click 0: both hands
function startScroll(way, from = 0) { if (grab || busyNow()) return; if (goal.slow) stay(); stroll = 0; pet.scroll = from; pet.way = way; pet.tap = pet.wake = 9; }
function startDizzy() { if (grab) return; if (goal.slow) stay(); stroll = 0; calm(); pet.dizzy = 0; pet.tap = 9; }

function update(dt) {
  clock += dt; idle += dt;
  if (stroll > 0) {
    stroll -= dt; const a = clock * (lap === 'run' ? 2.6 : 1.5), rx = min(innerWidth * .3, 220), ry = lap === 'swing' ? 0 : min(innerHeight * .14, 110);
    goal.x = innerWidth / 2 - 10 + cos(a) * rx; goal.y = innerHeight * .46 + sin(a) * ry; goal.slow = true;
  }
  pet.tap += dt; pet.dizzy += dt; pet.wake += dt; pet.scroll += dt; pet.voice += dt; pet.load = max(0, pet.load - dt);
  const dx = goal.x - pet.x, dy = goal.y - pet.y, far = hypot(dx, dy), ox = pet.x, oy = pet.y;
  const go = grab && !got ? min(far, 1100 * dt) : goal.slow ? min(far, (pet.running ? 600 : 260) * dt) : far * (1 - Math.exp(-dt * 30));   // a mouse is followed closely, a finger is walked to
  if (far > .01) { pet.x += dx / far * go; pet.y += dy / far * go; }
  if (grab && !got && far < 3) got = true;
  if (got) { idle = 1; file.x = pet.x - grab[0]; file.y = pet.y - grab[1]; }
  pet.hold += ((got ? 1 : 0) - pet.hold) * (1 - Math.exp(-dt * 16));
  if (goal.tap && far < 2) { goal.tap = false; startTap(); }
  const k = 1 - Math.exp(-dt * 14), px = pet.vx;
  pet.vx = mix(pet.vx, (pet.x - ox) / dt, k); pet.vy = mix(pet.vy, (pet.y - oy) / dt, k);
  const speed = hypot(pet.vx, pet.vy), dizzy = busyNow(), scrolling = pet.scroll < HANG, tapping = pet.tap < .5;
  if (speed > 25) { if (idle > SLEEPY && !goal.slow && !grab) pet.wake = 0; idle = 0; }
  if (dizzy || scrolling || pet.voice < VOICE || pet.load || pet.wake < WOKEN) idle = 1;
  const canWalk = walkModes.length > 0 || !!got || stroll > 0;
  if (speed > 30 && !dizzy && !scrolling && pet.wake > WOKEN && canWalk) {   // each time he sets off he swaps to the next enabled walking style
    if (!pet.moving) { const at = walkModes.indexOf(pet.mode); pet.mode = got ? 'walk' : stroll > 0 ? lap : walkModes.length ? walkModes[(at + 1) % walkModes.length] : pet.mode; pet.moving = true; }
  } else if (idle > .3 || !canWalk) pet.moving = false;
  pet.running = pet.moving && !grab && (stroll > 0 ? lap === 'run' : speed > (pet.running ? 400 : 900));
  if (Math.abs(pet.vx) > 30) pet.dir = Math.sign(pet.vx);
  const across = Math.abs(pet.vx) > Math.abs(pet.vy) * .8 || lap === 'swing' && stroll > 0;   // a rope only goes sideways
  state = dizzy ? 'dizzy' : scrolling ? pet.way > 0 ? 'climb' : 'hang' : pet.moving ? pet.running ? 'run' : pet.mode === 'swing' && !across || pet.mode === 'run' ? 'walk' : pet.mode
    : tapping || grab ? 'sit' : pet.voice < VOICE ? pet.say > 0 ? 'loud' : pet.say ? 'soft' : 'mute' : pet.load ? 'load' : idle > SLEEPY ? 'sleep' : 'sit';
  for (const p of POSES) on[p] += ((p === state ? 1 : 0) - on[p]) * (1 - Math.exp(-dt * (p === 'sleep' && state !== 'sleep' ? 7 : SPEED[p] || 10)));
  pet.high += ((scrolling ? TOP : 0) - pet.high) * (1 - Math.exp(-dt * (scrolling ? 3 : 9)));
  if (scrolling && !still) pet.rope += dt * (pet.way > 0 ? 105 : -190);
  pet.step += dt * 2 * PI * (state === 'load' ? .8 : state === 'swing' ? min(1.5, .7 + speed / 700) : state === 'run' ? 2.3 : min(2.2, .8 + speed / 330)) * (still ? 0 : 1);
  pet.dist += pet.x - ox;
  const aim = tapping || got && speed < 40 ? -.25 : dizzy || scrolling ? (state === 'climb' ? -.9 : -.2) : pet.wake < WOKEN ? -.2 : pet.moving && speed > 40 ? state === 'swing' ? pet.dir * .85 : heading(pet.vx, pet.vy) * (state === 'upright' && Math.abs(pet.vx) > Math.abs(pet.vy) ? .6 : 1) : state === 'load' ? .55 : state === 'sleep' ? .9 : idle > .4 ? -.25 : pet.yaw;
  pet.yaw = wrap(pet.yaw + wrap(aim - pet.yaw) * (1 - Math.exp(-dt * (tapping ? 22 : state === 'sleep' ? 5 : 10))));
  pet.swayV += (-pet.sway * 130 - pet.swayV * 9 + max(-900, min(900, (pet.vx - px) / dt)) * .035) * dt; pet.sway = max(-.7, min(.7, pet.sway + pet.swayV * dt));
}

// ---- poses, in his own space: x his side, y up, z forward. Pairs are [left on screen, right on screen] ----
const pair = f => [f(-1), f(1)];
const blend = (a, b, t) => t < .002 ? a : typeof a === 'number' ? mix(a, b, t) : Array.isArray(a) ? a.map((v, i) => blend(v, b[i], t)) : Object.fromEntries(Object.keys(a).map(k => [k, blend(a[k], b[k] ?? a[k], t)]));
const onto = q => add(unturn([q[0] - cam.shift, q[1] - cam.pivot * cos(PITCH), q[2]]), [0, cam.pivot, 0]);   // from a place on the screen to a place on him
const ROPE = -SPOT[1], RR = hypot(SPOT[0], SPOT[1] + 62), VZ = 32;
function poses() {
  const t = pet.step, c = still ? 0 : clock, sw = sin(c * 1.7), breath = sin(c * 2.4), P = s => t + (s > 0 ? PI : 0);
  const legs = pair(s => [s * .7, .8, 1]), arms = pair(s => [s * .55, -.2, -1]);
  const grips = (s, at) => { const p = (((t / 2 / PI + (s > 0 ? .5 : 0)) % 1) + 1) % 1, u = p < .58 ? mix(1, -1, p / .58) : mix(-1, 1, ease((p - .58) / .42)); return at(u, p < .58 ? 0 : sin((p - .58) / .42 * PI)); };   // hand over hand
  const sit = {hip: [0, 16, 0], chest: [0, 48 + breath * .6, 3], head: [0, 75 + breath * .9, 9], nod: -.22, tilt: sw * .03, belly: [0, 0, 1], shut: 0, mouth: 0, wide: 0, grip: 0, swung: 0,
    hand: pair(s => [s * 17, 24, 25]), foot: pair(s => [s * 19, 5, 22]), arms, legs,
    tail: [[14, 8, -20], [36, 6, -22], [56, 14, -16], [63 + sw * 2, 34, -12], [55 + sw * 5, 52, -10], [41 + sw * 6, 51, -10], [40 + sw * 6, 41, -10]]};
  const four = (f, b, y, up) => ({...sit, hip: [0, 45 + y, -21], chest: [0, 46 - y * .6, 15], head: [0, 63 - y * .5, 33], nod: -.12, tilt: 0, belly: [0, -1, 0], hand: pair(f), foot: pair(b),
    arms: pair(s => [s * .5, .3, -1]), legs: pair(s => [s * .4, .2, 1]),
    tail: up ? [[0, 56, -38], [0, 74, -50], [3, 95, -52], [6 + sw * 2, 112, -42], [8 + sw * 3, 113, -27], [8 + sw * 4, 101, -23], [6 + sw * 4, 96, -31]] : [[0, 55, -40], [0, 63, -56], [0, 66 + sin(t) * 4, -73], [0, 70 + sin(t - .6) * 6, -90], [0, 80 + sin(t - 1.2) * 8, -103], [0, 92 + sin(t - 1.6) * 8, -102], [0, 93 + sin(t - 1.6) * 8, -92]]});
  const step = (p, len, high) => [sin(p) * len, max(0, cos(p)) * high];
  const all = {
    walk: four(s => { const [z, y] = step(P(s), 19, 11); return [s * 11, 5 + y, 27 + z]; }, s => { const [z, y] = step(P(-s) + .5, 17, 10); return [s * 11, 5 + y, -20 + z]; }, sin(t * 2) * 1.6, true),
    run: four(s => { const [z, y] = step(t + s * .3, 31, 16); return [s * 11, 6 + y, 27 + z]; }, s => { const [z, y] = step(t + PI * .85 + s * .3, 28, 15); return [s * 12, 6 + y, -14 + z]; }, cos(t) * 5, false),
    upright: {...sit, hip: [sin(t) * 2, 43 + Math.abs(cos(t)) * 3, 0], chest: [sin(t) * 5, 69 + Math.abs(cos(t)) * 3, 4], head: [sin(t) * 6, 94 + Math.abs(cos(t)) * 3, 9], nod: -.15, tilt: sin(t) * -.08,
      hand: pair(s => [s * 38 + sin(t) * 5, 96 + sin(t * 2 + s) * 5, 4]), arms: pair(s => [s, -1, -.2]), foot: pair(s => { const [z, y] = step(P(s), 15, 10); return [s * 10, 5 + y, z]; }), legs: pair(s => [s * .5, .2, 1]),
      tail: [[0, 36, -20], [4, 28, -36], [8, 36, -52], [10, 56, -58], [8, 72, -50], [4, 72, -39], [4, 63, -40]]},
    swing: {...sit, hip: [0, 1 + cos(t * 2) * 2, -9 + sin(t * 2) * 6], chest: [0, 31 + cos(t * 2) * 3, 0], head: [0, 52 + cos(t * 2) * 3, 13], nod: -.02, grip: 1, swung: 1,
      hand: pair(s => grips(s, (u, off) => onto([pet.dir * (u * 27 + 3), ROPE - 3 - off * 13, 8]))), arms: pair(s => [s, -.4, -.3]),
      foot: pair(s => [s * 9, -30 + s * 4, -12 + sin(t * 2 - .8) * 12 + s * 7]), legs: pair(s => [s * .3, .4, 1]),
      tail: [[0, -2, -28], [0, 2, -45], [0, 20, -59], [0, 42, -61], [0, 57, -52], [0, 55, -41], [0, 46, -44]]},
    sleep: {...sit, hip: [0, 17 + breath * .5, -18], chest: [0, 16 + breath * .8, 9], head: [0, 30 + breath * .5, 30], nod: -.05, tilt: -.2, belly: [0, -1, 0], shut: 1, hand: pair(s => [s * 15, 5, 44]), arms: pair(s => [s * 1.4, .1, -.4]), foot: pair(s => [s * 19, 5, 0]), legs: pair(s => [s * .8, .5, .6]),
      tail: [[-6, 9, -38], [-22, 6, -38], [-34, 5, -22], [-37, 5, 0], [-36, 5, 20], [-32, 5, 38], [-22, 6, 50]]},
    dizzy: (() => { const down = ease((pet.dizzy - .9) / .3), l = sin(c * 8) * mix(1, .45, down), thud = still ? 0 : sin(PI * min(1, max(0, (pet.dizzy - 1.1) / .3))) * 5;
      return {...sit, hip: [l * 6, mix(43, 15, down) - thud * .4, 0], chest: [l * 11, mix(68, 39, down) - thud, 4], head: [l * 15, mix(92, 64, down) - thud * 1.4, 9], tilt: -l * .3, nod: -.1, mouth: .35,
        hand: pair(s => [s * mix(40, 31, down) + l * 5, mix(70 - s * l * 16, 6, down), mix(4, 2, down)]), arms: pair(s => [s, .3, -.3]), foot: pair(s => [s * mix(12, 20, down), 5, mix(2, 27, down)]),
        tail: [[14, mix(30, 7, down), -20], [36, 6, -22], [58, 5, -14], [70, 5, 2], [60, 5, 16], [46, 5, 10], [52, 5, 0]]}; })(),
    loud: {...sit, hip: [0, 44, 0], chest: [0, 70, 3], head: [0, 95, 7], nod: -.4, hand: pair(s => [s * 40, 112 + sin(c * 22 + s) * 3 * shout(), 4]), arms: pair(s => [s, -.8, -.2]), foot: pair(s => [s * 14, 5, 3]), legs: pair(s => [s, .2, .8]),
      tail: [[8, 40, -20], [24, 32, -32], [44, 36, -32], [56, 54, -26], [54 + sin(c * 9) * 3, 76, -22], [42 + sin(c * 9) * 4, 82, -20], [36 + sin(c * 9) * 4, 73, -20]]},
    soft: {...sit, chest: [0, 45, 6], head: [2, 68, 14], nod: -.08, tilt: .1, hand: [[-20, 60, 34], [17, 24, 25]], arms: [[-1, -1, .2], arms[1]]},
    mute: {...sit, wide: 1, head: [0, 74, 9], nod: -.16, tail: [[22, 13, -14], [38, 26, -8], [42, 46, 6], [31, 63, 26], [8, 67, 39], [-13, 67, 36], [-29, 63, 22]]},
    climb: (() => { const cyc = (top, low, off) => { const q = (((pet.rope / 62 + off) % 1) + 1) % 1; return q < .6 ? mix(top, low, q / .6) : mix(low, top, ease((q - .6) / .4)); };
      return {...sit, hip: [0, 37, 0], chest: [0, 62, 4], head: [0, 84, 4], nod: -.3, grip: 1, hand: pair(s => [s * 2, cyc(124, 84, s > 0 ? 0 : .5), VZ]), arms: pair(s => [s, -.8, -.2]), foot: pair(s => [s * 4, cyc(38, 12, s > 0 ? .5 : 0), VZ - 3]), legs: pair(s => [s, .5, .5]),
        tail: [[0, 26, -18], [0, 10, -24], [0, -6, -14], [0, -14, 6], [4, -12, VZ - 6], [6, -5, VZ + 7], [-6, 0, VZ + 4]]}; })(),
    hang: (() => { const a = sin(c * 2.6) * 7;
      return {...sit, hip: [a * .3, 80, 0], chest: [a * .8, 54, 3], head: [a * 1.2, 30, 7], nod: -.1, tilt: PI + a * .015, mouth: .55, grip: .3, hand: pair(s => [s * 24 + a * 2, -14 + s * sin(c * 2.6 + 1) * 4, 8]), arms: pair(s => [s, .2, -.2]), foot: pair(s => [s * 21, 62 + s * 2, 14]), legs: pair(s => [s, .9, .3]),
        tail: [[a * .1, 96, -8], [0, 110, -10], [6, 120, -12], [5, 128, -20], [-6, 131, -14], [-6, 137, -6], [6, 141, -12]]}; })(),
    load: {...sit, hip: [0, 49 + cos(t * 2) * 2, -4 + sin(t * 2) * 4], chest: [0, 74 + cos(t * 2) * 2, 2], head: [0, 92 + cos(t * 2) * 2, 13], nod: -.1, grip: 1,
      hand: pair(s => grips(s, (u, off) => onto([sin(u * .5) * (RR - off * 14), RR - 2 + cos(u * .5) * (RR - off * 14), 8]))), arms: pair(s => [s, -.4, -.2]), foot: pair(s => [s * 10, 24 + s * 2, -6 + sin(t * 2 - .8) * 9 + s * 5]), legs: pair(s => [s * .3, .4, 1]),
      tail: [[0, 40, -20], [0, 28, -30], [0, 16, -36], [2, 11, -48], [4, 19, -57], [4, 30, -52], [4, 28, -44]]},
  };
  let p = sit;
  for (const n of POSES) p = blend(p, all[n], on[n]);
  return p;
}
const shout = () => pet.say && pet.voice < VOICE ? max(...WORDS.map((at, i) => ease((pet.voice - at) / .08) * (1 - ease((pet.voice - at - (i > 1 ? .75 : .2)) / .12)) * (pet.say > 0 ? .7 + i * .25 : .5 - i * .1))) : 0;

function draw() {
  const vz = mix(VZ, -10, on.hang / (on.hang + on.climb + .001)), S = min(1, on.climb + on.hang);
  cam = {yaw: pet.yaw, roll: 0, pivot: 40, shift: S * (SPOT[0] - vz * sin(pet.yaw))};
  parts = [];
  const T = pet.tap, tapOn = T < .5 ? ease(T / .1) * (1 - ease((T - .3) / .2)) : 0, wind = ease(T / .08) * (1 - ease((T - .1) / .07));
  const p = poses(), spot = d => onto([SPOT[0] + wind * 14, -SPOT[1] + wind * 14, d]);
  const awake = pet.wake < WOKEN ? ease(pet.wake / .4) * (1 - ease((pet.wake - 1.4) / .4)) * (1 - S) : 0;   // yawn and stretch, arms right up
  if (awake) { p.hand = p.hand.map((h, i) => mix3(h, [(i ? 1 : -1) * 26, 112, -2], awake)); p.mouth = max(p.mouth, awake); p.shut = max(p.shut, awake); }
  const mine = [pet.paw < 1 ? tapOn : 0, pet.paw === 0 ? tapOn : 0], byTail = max(pet.hold, pet.paw > 0 ? tapOn : 0);
  p.hand = p.hand.map((h, i) => mix3(h, add(spot(30), [pet.paw ? 0 : (i ? 1 : -1) * mix(4, 20, wind), 0, 0]), mine[i]));
  if (byTail) {   // the tail comes up and over his head to the click point
    const h = view(p.hip), top = view(p.head)[1] + 30, over = [[h[0] + 24, h[1] + 4, -24], [h[0] + 46, h[1] + 24, -22], [h[0] + 46, mix(h[1], top, .72), -16], [h[0] + 24, top + 8, -6], [-14, top + 15, 6], [SPOT[0] + 16, max(top + 6, 112), 18], [SPOT[0] + wind * 16, -SPOT[1] + wind * 16, 26]].map(onto);
    p.tail = p.tail.map((q, i) => mix3(q, over[i], byTail));
  }
  p.tail = p.tail.map((q, i) => add(q, [pet.sway * i * (1 - byTail) * -2.5, 0, 0]));
  const bump = [0, 1, 2].map(i => p.chest[i] - p.hip[i]), up = unit(bump), back = p.belly.map(v => -v);

  { const a = view(p.hip), b = view(p.chest); part((a[2] + b[2]) / 2, () => { for (let i = 0; i <= 12; i++) { const u = i / 12; disc(mix3(a, b, u), mix(16.5, 15.5, u) - sin(u * PI) * 1.6, C.body); } }); }
  { const a = view(add(mix3(p.hip, p.chest, .12), p.belly.map(v => v * 6))), b = view(add(mix3(p.hip, p.chest, .85), p.belly.map(v => v * 5.5))); part((a[2] + b[2]) / 2, () => { for (let i = 0; i <= 10; i++) disc(mix3(a, b, i / 10), 10.6 - i * .15, C.belly); }); }
  tail([add(p.hip, add(back.map(v => v * 9), up.map(v => v * -5))), ...p.tail], byTail * 40);
  [-1, 1].forEach((s, i) => {
    const a = add(p.hip, [s * 9.5, 0, 0]), l = max(27, hypot(...p.foot[i].map((v, j) => v - a[j])) / 2 + .3), [knee, end] = bend(a, p.foot[i], l, l, p.legs[i]);
    limb([a, knee, end], [10.5, 8, 5.8]); paw(knee, end, p.grip, 1, 1.05);
    const sh = add(p.chest, [s * 11.5, 0, 1]), m = max(33, hypot(...p.hand[i].map((v, j) => v - sh[j])) / 2 + .3), [el, hd] = bend(sh, p.hand[i], m, m, mix3(p.arms[i], [s, -.6, -.2], mine[i]));   // long arms, and they always reach the point
    const lift = (i ? -26 : 40) * mine[i] - 45 * on.climb + on.soft * (i ? 0 : 14);
    limb([sh, el, hd], [9, 7.2, 5.4], 2 + (i ? -30 * mine[i] : 0) - 45 * on.climb, lift); paw(el, hd, p.grip, 2 + lift + 45 * on.climb);
  });
  const E = on.dizzy > .5, blink = !still && clock % 4.3 < .13 ? .95 : 0;
  monkeyHead(p.head, p.nod - shout() * .12, p.tilt, E ? 0 : max(p.shut, blink), E, max(p.mouth, shout()), p.wide);
  if (E) for (let i = 0; i < 3; i++) {
    const a = (still ? 0 : clock * 5) + i * PI * 2 / 3, c = view(p.head), q = [c[0] + cos(a) * 31, c[1] + 24 - sin(a) * 8], r = 6.5 * on.dizzy;
    part(c[2] + sin(a) * 34, () => line(Array.from({length: 11}, (_, k) => { const b = k * PI / 5 + PI / 2, m = k % 2 ? r * .5 : r; return [q[0] + cos(b) * m, q[1] + sin(b) * m]; }), 2, '#f2b632', true));
  }
  const leaf = (a, u, v, k) => { g.fillStyle = LEAF; g.beginPath(); g.moveTo(a[0], -a[1]); g.quadraticCurveTo(a[0] + u * 7 - v * 7, -a[1] - v * 7 - u * 7, a[0] + u * 16 * k, -a[1] - v * 16 * k); g.quadraticCurveTo(a[0] + u * 7 + v * 7, -a[1] - v * 7 + u * 7, a[0], -a[1]); g.fill(); };
  if (S > .02) {   // the vine he climbs, through the click point
    const foot = -pet.high / cos(PITCH), at = y => { const q = view([0, y, vz]); return [SPOT[0], q[1], q[2] - 3]; }, w = y => 5.5 * S * ease((235 - y) / 50) * ease((y - foot + 8) / 10);
    for (let y = foot; y < 235; y += 8) { const a = at(y), b = at(y + 8); part(a[2], () => line([a, b], w(y) + .01, VINE)); }
    for (let i = 1; i < 9; i++) { const n = Math.floor((pet.rope + foot) / 46) + i, y = n * 46 - pet.rope, s = n % 2 ? 1 : -1, k = S * ease((235 - y) / 50) * ease((y - foot) / 20), a = at(y); part(a[2] - 60, () => leaf(a, s * .85 * k, .5 * k, 1)); }
  }
  if (on.swing > .02) {   // the vine he swings along
    const L = 150 * ease(on.swing), sag = x => ROPE - 3 * (1 - (x / 150) ** 2) + 3, w = x => 5.5 * ease((L - Math.abs(x)) / 40);
    part(-1, () => { for (let x = -L; x < L; x += 6) line([[x, sag(x)], [x + 6, sag(x + 6)]], w(x + 3) + .01, VINE); });
    for (let i = 0; i < 7; i++) { const x = ((((i * 46 - pet.dist) % 322) + 322) % 322) - 161, k = ease((L - Math.abs(x)) / 45); if (k > .02) part(-2, () => leaf([x, sag(x)], .5 * k, -.85 * k, 1)); }
  }

  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W * DPR, H * DPR);
  g.setTransform(DPR * SZ, 0, 0, DPR * SZ, (ROOT[0] + SPOT[0] * (1 - SZ)) * DPR, (ROOT[1] + SPOT[1] * (1 - SZ)) * DPR);   // bigger round the click point, so that stays exact
  const long = on.walk + on.run + on.sleep, air = 1 - .35 * (on.swing + on.load + S), mid = view(mix3(p.hip, p.chest, .5));
  g.fillStyle = 'rgba(47,59,37,.13)'; g.beginPath(); g.ellipse(mid[0], 3 + pet.high + on.swing * 36, (31 + long * 20 * Math.abs(sin(pet.yaw))) * air, 9 * air, 0, 0, 7); g.fill();
  if (on.load > .02) {   // the loading ring: he swings along the inside of it
    const K = ease(on.load), r = RR * K, a = still ? -1 : clock * 5.2; g.lineWidth = 9 * K; g.lineCap = 'round';
    for (const [col, turn] of [['#c9d6bd', 7], [ORD, 2]]) { g.strokeStyle = col; g.beginPath(); g.arc(0, 2 - r, r, a, a + turn); g.stroke(); }
  }
  parts.sort((a, b) => a[0] - b[0]).forEach(q => q[1]());
  if (!desktop && T > .16 && T < .46) drawBurst(g, ...SPOT, (T - .16) / .3);
  drawDesktopBurst?.();
  if (!desktop && tapOn < .1) { disc([SPOT[0], -SPOT[1]], 5, '#fff'); disc([SPOT[0], -SPOT[1]], 3.2, ORD); }
  if (on.sleep > .9) for (let i = 0; i < 3; i++) {
    const z = still ? (i + .5) / 3 : (clock * .3 + i / 3) % 1;
    g.globalAlpha = sin(z * PI); g.fillStyle = '#4a5a3a'; g.font = `700 ${11 + z * 12}px system-ui`; g.fillText('z', 36 + z * 24 + sin(z * 6) * 3, -58 - z * 44); g.globalAlpha = 1;
  }
  if (pet.say && pet.voice < VOICE && !pet.moving) WORDS.forEach((at, i) => {
    const loud = pet.say > 0, u = pet.voice - at; if (u <= 0) return;
    const size = (loud ? [19, 27, 44] : [18, 14, 10])[i] * (still ? 1 : ease(u / .12)), [x, y, turn] = (loud ? [[-92, -60, .1], [-104, -122, -.12], [-20, -168, -.05]] : [[-74, -44, .1], [-104, -58, 0], [-126, -74, -.1]])[i];
    const word = (loud ? ['EEK', 'EEK', 'YAAAH!'] : ['eek', 'eek', 'yaah…'])[i], shake = loud && !still ? sin(clock * 50 + i) * 1.2 * (u < .8) : 0;
    g.save(); g.font = `800 ${size}px system-ui`; g.textAlign = 'center'; g.lineJoin = 'round'; g.globalAlpha = 1 - ease((pet.voice - VOICE + .3) / .3);
    const half = g.measureText(word).width / 2 + 6; g.translate(max(x, half - pet.x / SZ + SPOT[0]) + shake, max(y, size + 4 - pet.y / SZ + SPOT[1])); g.rotate(turn);
    g.lineWidth = 5; g.strokeStyle = '#fff'; g.strokeText(word, 0, 0); g.fillStyle = ORD; g.fillText(word, 0, 0); g.restore();
  });
  cv.style.transform = `translate(${pet.x - ROOT[0] - SPOT[0]}px,${pet.y - ROOT[1] - SPOT[1]}px)`;
  const [gx, gy] = grab || [38, 20];
  fileEl.style.transformOrigin = `${gx}px ${gy}px`;
  fileEl.style.transform = `translate(${file.x}px,${file.y}px) rotate(${pet.sway * pet.hold * 28}deg)`;
  const m = got ? 'Moving your file…' : T < .5 ? pet.paw > 0 ? 'Tail tap!' : pet.paw ? 'Tap!' : 'Clap!' : pet.wake < WOKEN ? 'Waking up…' : SAYS[state]; if (label.textContent !== m) label.textContent = m;
}

// ---- input ----
const onButton = e => e.target.closest && e.target.closest('nav');
let from = [0, 0], at = [0, 0], flips = [];
function shake(e) {   // four quick reversals of more than 60px, in any direction
  const p = [e.clientX, e.clientY], run = [at[0] - from[0], at[1] - from[1]];
  if (run[0] * (p[0] - at[0]) + run[1] * (p[1] - at[1]) < 0) { if (hypot(...run) > 60) flips.push(e.timeStamp); from = at; }
  at = p; flips = grab || busyNow() ? [] : flips.filter(t => e.timeStamp - t < 800);
  if (flips.length > 3) startDizzy();
}
addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { shake(e); stroll = 0; goal.x = e.clientX; goal.y = e.clientY; goal.slow = false; } else if (!onButton(e)) { stroll = 0; goal.x = e.clientX; goal.y = e.clientY; } });
addEventListener('pointerdown', e => {
  calm();   // a press always wins
  if (onButton(e) && e.pointerType !== 'mouse') return;
  stroll = 0; goal.x = e.clientX; goal.y = e.clientY; goal.slow = e.pointerType !== 'mouse';
  if (fileEl.contains(e.target) && e.button === 0) { grab = [e.clientX - file.x, e.clientY - file.y]; got = false; goal.slow = goal.tap = false; return; }
  if (goal.slow) goal.tap = true; else startTap([-1, 0, 1][e.button]);
});
addEventListener('contextmenu', e => e.preventDefault());
addEventListener('wheel', e => { if (e.deltaY && !e.ctrlKey) startScroll(e.deltaY < 0 ? 1 : -1); }, {passive: true});
function drop() {
  if (got) { file.x = max(0, min(innerWidth - 76, goal.x - grab[0])); file.y = max(0, min(innerHeight - 84, goal.y - grab[1])); }
  grab = null; got = false;
}
addEventListener('pointerup', drop); addEventListener('pointercancel', drop);
document.getElementById('moves').addEventListener('click', e => {
  const what = e.target.dataset.do;
  if (!what) return;
  calm(); pet.load = 0;
  if (what === 'dizzy') startDizzy();
  if (WALKS.includes(what) || what === 'run') { lap = pet.mode = what; pet.moving = false; stroll = 8.4; }
  const hand = {tap: -1, middle: 0, right: 1}[what];
  if (hand !== undefined) { stay(); startTap(hand); }
  if (what === 'up' || what === 'down') startScroll(what === 'up' ? 1 : -1, -2.4);
  if (what in CALLS) { stay(); pet.tap = 9; pet.voice = 0; pet.say = CALLS[what]; }   // a page cannot see the volume keys
  if (what === 'load') { stay(); pet.tap = 9; pet.load = 8; }
  if (what === 'sleep') { stay(); pet.tap = 9; idle = SLEEPY; }
  if (what === 'wake') { stay(); pet.tap = 9; pet.wake = 0; }
});

const tabs = document.getElementById('tabs'), options = document.getElementById('options');
let tab = 'Type';
try {
  const kept = localStorage.getItem('spider-look-4'), old = JSON.parse(kept || localStorage.getItem('spider-look-3'));
  if (!kept) delete old.Eyes;   // the eyes were split into size and colour
  for (const k in PARTS) if (PARTS[k][old[k]]) pick[k] = old[k];
} catch {}
function thumb(c, p) {   // his head wearing these choices
  const own = [g, C, cam, parts]; g = c.getContext('2d'); C = lookOf(p); parts = []; cam = {yaw: -.12, roll: 0, pivot: 0, shift: 0};
  g.setTransform(1.75, 0, 0, 1.75, 66, 76); monkeyHead([0, 0, 0], -.15, 0, 0, false, 0, 0); parts.forEach(q => q[1]()); [g, C, cam, parts] = own;
}
function choose() {
  C = lookOf(pick); try { localStorage.setItem('spider-look-4', JSON.stringify(pick)); } catch {}
  tabs.innerHTML = '<button data-reset>Back to default</button><button data-random>Surprise me</button>' + Object.keys(PARTS).map(k => `<button data-tab="${k}" aria-pressed="${k === tab}">${k}</button>`).join('');
  const list = PARTS[tab].map(([n], i) => [n, tab === 'Type' ? withType(pick, i) : {...pick, [tab]: i}]);
  options.innerHTML = list.map(([n], i) => `<button data-n="${i}" aria-pressed="${i === pick[tab]}"><canvas width="132" height="132" aria-hidden="true"></canvas>${n}</button>`).join('');
  options.querySelectorAll('canvas').forEach((c, i) => thumb(c, list[i][1]));
}
tabs.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; const x = tabs.scrollLeft;
  if (b.dataset.tab) tab = b.dataset.tab; else for (const k in PARTS) pick[k] = 'random' in b.dataset ? Math.floor(Math.random() * PARTS[k].length) : 0;
  choose(); tabs.scrollLeft = x; });
options.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; const x = options.scrollLeft; if (tab === 'Type') Object.assign(pick, withType(pick, +b.dataset.n)); else pick[tab] = +b.dataset.n; choose(); options.scrollLeft = x; });
choose();
window.film = { pet, goal, file, PARTS, pick, SPOT, update, draw,
  setLook(arr) { const keys = Object.keys(PARTS); keys.forEach((k, i) => { const n = Number(arr && arr[i]); pick[k] = Number.isInteger(n) && n >= 0 && n < PARTS[k].length ? n : 0; }); C = lookOf(pick); },
  setWalkModes(list) { walkModes = (Array.isArray(list) ? list : []).filter(x => x === 'walk' || x === 'upright' || x === 'swing'); },
  setSize(k) { SZ = BASE_SZ * (Number(k) || 1); },
  setGrab(on, held) { if (on) { grab = [38, 20]; got = !!held; goal.slow = false; pet.tap = 9; } else { grab = null; got = false; } },
  setLoad(on) { if (on) { stay(); pet.tap = 9; pet.load = 1e9; } else pet.load = 0; },
  volume(say) { calm(); pet.load = 0; stay(); pet.tap = 9; pet.voice = 0; pet.say = say; },
  reset() { calm(); pet.tap = 9; pet.load = 0; pet.high = 0; pet.rope = 0; pet.hold = 0; pet.moving = false; pet.running = false; pet.say = 0; pet.voice = 9; pet.paw = -1; pet.mode = 'walk'; grab = null; got = false; goal.tap = false; stroll = 0; idle = 1; lap = walkModes[0] || 'walk'; for (const p of POSES) on[p] = 0; from = [0, 0]; at = [0, 0]; flips = []; },
  doScroll(way, from = 0) { startScroll(way, from); },
  get SZ() { return SZ; }, get state() { return state; }, get mode() { return pet.mode; }, get grabOn() { return !!grab; }, get gotFile() { return got; }, get onPose() { return on; }, get colors() { return C; } };

let last = now();
function frame() { const n = now(); update(min(.04, max(.001, n - last))); last = n; draw(); requestAnimationFrame(frame); }
if (!location.hash.includes('film')) frame();

    })(page, room, innerWidth, innerHeight, devicePixelRatio, on, () => 0, {hash: '#film'}, {getItem: () => null, setItem() {}});


    const spider = room.film;
    window.__mcSpider = spider;

    let activeCharacter = 'punch';
    let spiderActive = false, paused = false, loadingOn = false, spiderDragging = false;
    let spiderSize = 'medium', spiderLook = [0,0,0,0,0,0,0,0,0];
    const spiderWalk = {walk: true, upright: true, swing: true};
    let lastClient = null;
    const pointerX = () => lastClient ? lastClient.x : (Number.isFinite(appPet.x) ? appPet.x : innerWidth / 2);
    const pointerY = () => lastClient ? lastClient.y : (Number.isFinite(appPet.y) ? appPet.y : innerHeight / 2);
    const walkList = () => ['walk', 'upright', 'swing'].filter(k => spiderWalk[k]);

    function applySpiderConfig() {
      spider.setLook(spiderLook);
      spider.setWalkModes(walkList());
      spider.setSize(SIZES[spiderSize] || 1);
    }

    function syncSpiderCanvas() {
      const d = Math.min(devicePixelRatio || 1, 3), w = 800, h = 720;
      const bw = Math.max(1, Math.floor(w * d)), bh = Math.max(1, Math.floor(h * d));
      if (appCv.width !== bw || appCv.height !== bh) { appCv.width = bw; appCv.height = bh; }
      appCv.style.width = w + 'px'; appCv.style.height = h + 'px';
      appCv.style.left = '0px'; appCv.style.top = '0px';
    }

    function placeSpiderAt(x, y) {
      spider.pet.x = spider.goal.x = x; spider.pet.y = spider.goal.y = y;
      spider.pet.vx = spider.pet.vy = 0; spider.pet.yaw = -.25; spider.pet.step = 0;
      spider.file.x = -1e5; spider.file.y = -1e5;
    }

    function activateSpider() {
      spiderActive = true; spiderDragging = false;
      syncSpiderCanvas();
      applySpiderConfig();
      spider.reset();
      placeSpiderAt(pointerX(), pointerY());
      if (loadingOn && !paused) spider.setLoad(true);
    }

    function deactivateSpider(targetJames) {
      spiderActive = false; spiderDragging = false;
      if (!targetJames) {
        appPet.x = appGoal.x; appPet.y = appGoal.y; appPet.vx = appPet.vy = 0;
        if (window.__mcPunchApplyGeometry) window.__mcPunchApplyGeometry();
      }
    }

    function spiderVolume(say) {
      if (![-1, 0, 1].includes(say) || !appSettings.volume || paused) return;
      spider.volume(say);
    }

    const baseSettings = window.__mcSettings;
    window.__mcSettings = s => {
      if (!s || typeof s !== 'object') return baseSettings(s);
      if (['james', 'punch', 'spider'].includes(s.character)) activeCharacter = s.character;
      if (Array.isArray(s.spiderLook)) spiderLook = s.spiderLook;
      if (['small', 'medium', 'large'].includes(s.spiderSize)) spiderSize = s.spiderSize;
      if (s.spiderWalks && typeof s.spiderWalks === 'object') {
        for (const k of ['walk', 'upright', 'swing']) if (typeof s.spiderWalks[k] === 'boolean') spiderWalk[k] = s.spiderWalks[k];
      }
      const target = activeCharacter, wantSpider = target === 'spider', wasSpider = spiderActive;
      if (!wantSpider && wasSpider) spiderActive = false;
      const out = baseSettings(s);      // Punch/James layer handles its own activation and geometry
      if (wantSpider) {
        if (!wasSpider) activateSpider();
        else { applySpiderConfig(); syncSpiderCanvas(); }
      } else if (wasSpider) {
        deactivateSpider(target === 'james');
      }
      return out;
    };

    const baseUpdate = window.update;
    window.update = function update(dt) {
      if (spiderActive) {
        clock += dt;                     // bridge heartbeat reads the page clock
        const dragging = !!grab;         // app/bridge drag state (file icon is hidden in the overlay)
        if (dragging !== spiderDragging) { spiderDragging = dragging; spider.setGrab(dragging, true); }
        return spider.update(dt);
      }
      return baseUpdate.apply(this, arguments);
    };
    const baseDraw = window.draw;
    window.draw = function draw() {
      if (spiderActive) { syncSpiderCanvas(); spider.draw(); return; }
      return baseDraw.apply(this, arguments);
    };

    const baseStartScroll = window.startScroll;
    window.startScroll = function startScroll(way, from) {
      if (spiderActive) { if (!paused) spider.doScroll(way, from || 0); return; }
      return baseStartScroll.apply(this, arguments);
    };
    const baseStartVoice = window.startVoice;
    window.startVoice = function startVoice(say, system) {
      if (spiderActive) { spiderVolume(say); return; }
      return baseStartVoice.apply(this, arguments);
    };
    const baseVolume = window.__mcVolume;
    window.__mcVolume = function (say) {
      if (spiderActive) { spiderVolume(say); return; }
      return baseVolume ? baseVolume(say) : undefined;
    };
    const baseLoading = window.__mcLoading;
    window.__mcLoading = function (on) {
      loadingOn = !!on;
      if (spiderActive && !paused) spider.setLoad(on);
      return baseLoading ? baseLoading(on) : undefined;
    };
    const baseSetPaused = window.__mcSetPaused;
    window.__mcSetPaused = function (on) {
      paused = !!on;
      if (paused && spiderActive) { spider.reset(); spiderDragging = false; }
      return baseSetPaused ? baseSetPaused(on) : undefined;
    };

    const fireSpider = (type, ev) => { for (const fn of handlers[type] || []) fn(ev); };
    addEventListener('pointermove', e => {
      lastClient = {x: e.clientX, y: e.clientY};
      if (spiderActive) fireSpider('pointermove', e);
    });
    addEventListener('pointerdown', e => {
      lastClient = {x: e.clientX, y: e.clientY};
      if (spiderActive) fireSpider('pointerdown', e);
    });
    addEventListener('pointerup', e => { if (spiderActive) fireSpider('pointerup', e); });
    addEventListener('pointercancel', e => { if (spiderActive) fireSpider('pointercancel', e); });
    addEventListener('resize', () => { if (spiderActive) syncSpiderCanvas(); });
  }

  const boot = () => {
    install();
    if (!window.__mcSpiderInstalled) setTimeout(boot, 0);
  };
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', boot, {once: true}); else boot();
})();
