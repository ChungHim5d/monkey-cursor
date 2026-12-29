// Injected on macOS only, before bridge.js. The window is only as big as Punch's canvas and is
// moved natively (mac.rs), so his canvas stays at the window's corner. Frames slow down when he
// is still or asleep. Art and moves are untouched.
(() => {
  const raf = window.requestAnimationFrame.bind(window), caf = window.cancelAnimationFrame.bind(window);
  let gap = 0, next = 1;               // gap: ms to wait before the next frame
  const waiting = new Map();
  window.requestAnimationFrame = cb => {
    const id = next++, w = {};
    const go = () => { w.frame = raf(t => { waiting.delete(id); cb(t); }); };
    waiting.set(id, w);
    if (gap) w.timer = setTimeout(go, gap); else go();
    return id;
  };
  window.cancelAnimationFrame = id => {
    const w = waiting.get(id);
    if (w) { clearTimeout(w.timer); caf(w.frame); waiting.delete(id); }
  };
  // WebKit still sends real mouse events as the window moves under the pointer, in window
  // coordinates, which sent Punch to the wrong place. Only bridge.js's own events may pass.
  for (const type of ['pointermove', 'pointerdown', 'pointerup', 'pointercancel']) {
    addEventListener(type, e => { if (e.isTrusted) e.stopImmediatePropagation(); }, true);
  }
  // The small window is 640x640 and sits so the click point is (254, innerHeight - 350): the
  // taller window gives Spider Large's top and bottom scroll poses room without moving the timer.
  // The engines place their canvases in pointer coordinates; the overlay window moves instead.
  const wide = window.__mcWide === true;
  const anchor = () => [254, innerHeight - 350];
  let wideDragStarted = false, mainDragSent = false, mainHidden = false;

  function who() {
    if (window.__mcBurstPink === true && window.__mcPanJames) return 'james';
    if (window.__mcSpider && cv.style.width === '800px' && cv.style.height === '720px') return 'spider';
    return 'punch';
  }
  function clickPoint() {
    const now = who();
    if (now === 'james') {
      const j = window.__mcPanJames, m = new DOMMatrix(getComputedStyle(cv).transform);
      return [m.e + j.ANCHOR[0], m.f + j.ANCHOR[1]];
    }
    if (now === 'spider') {
      const s = window.__mcSpider, m = new DOMMatrix(getComputedStyle(cv).transform);
      return [m.e + 344, m.f + 326];
    }
    return [pet.x, pet.y];
  }
  function place() {
    if (wide) return;
    const [ax, ay] = anchor(), [cx, cy] = clickPoint();
    for (const c of document.querySelectorAll('canvas')) {
      if (c === cv) c.style.translate = `${ax - cx}px ${ay - cy}px`;
      else c.style.translate = `${ax - goal.x}px ${ay - goal.y}px`;
    }
  }
  function busyNow() {
    const now = who();
    if (now === 'james') {
      const j = window.__mcPanJames, p = j.pet;
      return Math.hypot(p.vx || 0, p.vy || 0) > 5 || (p.walk || 0) > .02 || (p.tap ?? 9) < .7 || (p.spin || 0) > 0
        || !!(j.moving || j.tug || j.busy || j.act)
        || Object.entries(j.A || {}).some(([k, v]) => k !== 'pet' && k !== 'yawn' && v > .01);
    }
    if (now === 'spider') {
      const s = window.__mcSpider, p = s.pet;
      return Math.hypot(p.vx || 0, p.vy || 0) > 5 || (p.tap ?? 9) < .7 || (p.dizzy ?? 9) < 3.4 || (p.wake ?? 9) < 1.9
        || (p.scroll ?? 9) < .7 || (p.voice ?? 9) < 2.3 || (p.load || 0) > 0 || (p.high || 0) > .01 || (p.rope || 0) > .01
        || p.moving || p.running || Object.entries(s.onPose || {}).some(([k, v]) => k !== 'sleep' && v > .01);
    }
    return Math.hypot(pet.vx, pet.vy) > 5 || pet.walk > .02 || pet.tap < .6 || pet.scroll < HANG || pet.high || pet.set
      || pet.voice < VOICE || pet.dizzy < DAZED || pet.wake < WOKEN || grab || desktopButtons || pet.load
      || pet.lean > .01 || (pet.prop >= 0 && pet.prop < 3);
  }
  function asleepNow() {
    const now = who();
    if (now === 'james') return !!(window.__mcPanJames && window.__mcPanJames.pet.rest > .99);
    if (now === 'spider') return !!(window.__mcSpider && window.__mcSpider.state === 'sleep');
    return pet.rest > .99;
  }
  function integrate() {
    const j = window.__mcPanJames;
    window.__mcWideOverlay = on => {
      mainHidden = !!on;
      document.documentElement.style.visibility = on ? 'hidden' : '';
    };
    if (wide) {
      window.__mcDragInit = (x, y, dx, dy) => {
        const pan = window.__mcPanJames;
        if (!pan) return;
        pan.reset();
        const s = pan.S, px = (x + 36) / s, py = (y - 6) / s;
        pan.pet.x = pan.goal.x = px; pan.pet.y = pan.goal.y = py;
        pan.pet.vx = pan.pet.vy = 0; pan.pet.walk = 0; pan.pet.tap = 9; pan.pet.spin = 0; pan.pet.run = 0; pan.pet.rest = 0; pan.pet.up = 0;
        pan.goal.tap = false;
        pan.dog.x = px + dx / s; pan.dog.y = py + dy / s;
        pan.dog.vx = pan.dog.vy = 0; pan.dog.walk = 0; pan.dog.sit = 0; pan.dog.lie = 1;
        pan.set({tug: {x: pan.dog.x, y: pan.dog.y}});
        wideDragStarted = true;
      };
    }
    if (!wide && j && !j.__mcMacDraw) {
      // the Mac window is always the 640x560 canvas, so keep Pan's click point at ANCHOR even
      // when his engine asks for a full-viewport drag canvas
      const drawJames = j.draw.bind(j);
      j.draw = function () {
        j.ANCHOR[0] = 240; j.ANCHOR[1] = 270;
        return drawJames();
      };
      j.__mcMacDraw = true;
    }
    window.__mcMacSettings = true;
    if (!window.__mcMacUpdate) {
      // frame() clamps each step to 40 ms; take the real time in those steps so slow frames do not slow him down
      const step = window.update;
      let at = performance.now();
      window.update = function () {
        const now = performance.now();
        let left = Math.min(.25, Math.max(.001, (now - at) / 1000));
        at = now;
        for (; left > 1e-6; left -= .04) step(Math.min(.04, left));
      };
      window.__mcMacUpdate = true;
    }
    if (!window.__mcMacDraw) {
      const paint = window.draw;
      let frames = 0, since = performance.now();
      window.draw = function () {
        if (!mainHidden) { paint(); place(); }
        const inv = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
        if (wide) {
          if (wideDragStarted && window.__mcPanJames && !window.__mcPanJames.tug) {
            wideDragStarted = false;
            if (inv) inv('wide_drag', {on: false, dx: 0, dy: 0}).catch(() => {});
          }
        } else {
          const pan = window.__mcPanJames;
          if (who() === 'james' && pan) {
            const want = !!pan.tug;
            if (mainDragSent !== want) {
              mainDragSent = want;
              const args = want ? {on: true, dx: (pan.tug.x - pan.pet.x) * pan.S, dy: (pan.tug.y - pan.pet.y) * pan.S} : {on: false, dx: 0, dy: 0};
              if (inv) inv('wide_drag', args).catch(() => { if (mainDragSent === want) mainDragSent = null; });
            }
          } else mainDragSent = false;
        }
        // every frame while busy, about 25 while still and 10 asleep
        gap = busyNow() ? 0 : (asleepNow() ? 90 : 40);
        frames++;
        const span = performance.now() - since;
        if (span >= 10000) {
          window.__TAURI__.core.invoke('perf', {fps: frames * 1000 / span}).catch(() => {});
          frames = 0; since += span;
        }
      };
      window.__mcMacDraw = true;
    }
    if (window.__mcInitial) {
      const initial = window.__mcInitial;
      window.__mcInitial = null;
      window.__mcSettings(initial);
    }
    if (wide && !window.__mcReadySent) {
      window.__mcReadySent = true;
      const inv = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
      if (inv) inv('wide_ready').catch(() => {});
    }
  }
  addEventListener('DOMContentLoaded', () => setTimeout(integrate, 0));
})();
