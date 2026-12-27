// Injected on macOS only, before bridge.js. The window is only as big as Punch's canvas and
// follows him, and frames slow down when he is still or asleep. Art and moves are untouched.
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
  addEventListener('DOMContentLoaded', () => {
    // frame() clamps each step to 40 ms; take the real time in those steps so slow frames do not slow him down
    const step = update;
    let at = performance.now();
    update = () => {
      const now = performance.now();
      let left = Math.min(.25, Math.max(.001, (now - at) / 1000));
      at = now;
      for (; left > 1e-6; left -= .04) step(Math.min(.04, left));
    };
    const paint = draw;
    let wx, wy, frames = 0, since = performance.now();
    draw = () => {
      paint();
      const x = Math.round(pet.x - ROOT[0] - SPOT[0]), y = Math.round(pet.y - ROOT[1] - SPOT[1]);
      if (x !== wx || y !== wy) {
        wx = x; wy = y;
        // cancels the canvas's own offset and keeps the click burst in place. Never move the body:
        // index.html clips it, which cut Punch off
        for (const c of document.querySelectorAll('canvas')) c.style.translate = `${-x}px ${-y}px`;
        window.__TAURI__.core.invoke('follow', {x, y}).catch(() => {});
      }
      const busy = Math.hypot(pet.vx, pet.vy) > 5 || pet.walk > .02 || pet.tap < .6 || pet.scroll < HANG || pet.high || pet.set
        || pet.voice < VOICE || pet.dizzy < DAZED || pet.wake < WOKEN || grab || desktopButtons || pet.load;
      gap = busy ? 24 : pet.rest > .99 ? 90 : 40;   // about 30, 20 and 10 frames a second: moving the window costs most
      frames++;
      const span = performance.now() - since;
      if (span >= 10000) {
        window.__TAURI__.core.invoke('perf', {fps: frames * 1000 / span}).catch(() => {});
        frames = 0; since += span;
      }
    };
  });
})();
