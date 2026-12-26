// Injected into the overlay only. Windows handles the cursor and click delivery.
(() => {
  window.monkeyCursorDesktop = true;
  const BESIDE = [36, 10];
  const BURST_SIZE = 56;
  let left = 0, top = 0, scale = 1, burst = null;
  function setup() {
    const s = document.createElement('style');
    s.textContent = 'html,body{background:transparent!important}main,nav,#file{display:none!important}';
    document.head.appendChild(s);
    // The burst can be outside Punch's canvas while he is chasing the pointer.
    const canvas = document.createElement('canvas');
    canvas.style.cssText = 'position:fixed;left:0;top:0;pointer-events:none;display:none';
    canvas.style.width = canvas.style.height = `${BURST_SIZE}px`;
    document.body.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    drawDesktopBurst = () => {
      if (!burst) return;
      const age = (clock - burst.start) / .3;
      if (age >= 1) {
        canvas.style.display = 'none';
        burst = null;
        return;
      }
      const half = BURST_SIZE / 2, size = Math.round(BURST_SIZE * scale);
      if (canvas.width !== size) canvas.width = canvas.height = size;
      canvas.style.transform = `translate(${(burst.x - left) / scale - half}px,${(burst.y - top) / scale - half}px)`;
      canvas.style.display = 'block';
      ctx.setTransform(size / BURST_SIZE, 0, 0, size / BURST_SIZE, 0, 0);
      ctx.clearRect(0, 0, BURST_SIZE, BURST_SIZE);
      drawBurst(ctx, half, half, age);
    };
  }
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', setup); else setup();

  let buttons = 0, lastX, lastY, petX = 0, petY = 0, busy = false, invoke = null;
  // The web handler checks DOM ancestry, so dispatch on the body.
  const fire = (type, extra) => document.body.dispatchEvent(new PointerEvent(type, {bubbles: true, cancelable: true, pointerType: 'mouse', clientX: petX, clientY: petY, ...extra}));
  function feed(s) {
    const [x, y, l, t, fallback, dpr] = s;
    left = l; top = t; scale = dpr;
    petX = (x - l) / dpr + (fallback ? BESIDE[0] : 0);
    petY = (y - t) / dpr + (fallback ? BESIDE[1] : 0);
    if (petX !== lastX || petY !== lastY) {
      lastX = petX; lastY = petY;
      fire('pointermove', {buttons});
    }
    for (let i = 6; i < s.length; i += 3) {
      const [edge, clickX, clickY] = [s[i], s[i + 1], s[i + 2]];
      const button = Math.abs(edge) - 1, down = edge > 0, bit = [1, 4, 2][button];
      buttons = down ? buttons | bit : buttons & ~bit;
      desktopButtons = buttons;
      fire(down ? 'pointerdown' : 'pointerup', {button, buttons});
      if (down) {
        burst = {x: clickX, y: clickY, start: clock};
        invoke('note', {msg: `click button=${button} paw=${pet.paw} tap=${pet.tap.toFixed(3)} phys=(${clickX},${clickY})`}).catch(() => {});
      }
    }
  }
  function start() {
    invoke = window.__TAURI__.core.invoke;
    const loop = () => {
      if (!busy) {
        busy = true;
        invoke('tick', {clock, px: petX, py: petY, iw: innerWidth, ih: innerHeight, dpr: devicePixelRatio, run: +pet.running, moving: +pet.moving})
          .then(s => { busy = false; feed(s); }, () => { busy = false; });
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', start); else start();
})();
