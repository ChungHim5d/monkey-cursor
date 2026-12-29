// Injected into the overlay only. Windows handles the cursor and click delivery.
(() => {
  window.monkeyCursorDesktop = true;
  const BESIDE = [36, 10];
  const BURST_SIZE = 56;
  let left = 0, top = 0, scale = 1, burst = null, burstCanvas = null;
  // Paused from the tray: hold the page's animation frame and stop the bridge loop, so
  // Punch stops completely. Resume releases the held frame and starts fresh.
  const nativeRAF = window.requestAnimationFrame.bind(window);
  const nativeCAF = window.cancelAnimationFrame.bind(window);
  let paused = false, looping = false, loopId = 0, held = [], loading = false;
  const pendingFrames = new Map();
  window.requestAnimationFrame = cb => {
    if (paused) { held.push(cb); return 0; }
    let id = 0;
    id = nativeRAF(t => { pendingFrames.delete(id); cb(t); });
    pendingFrames.set(id, cb);
    return id;
  };
  window.cancelAnimationFrame = id => { if (pendingFrames.delete(id)) nativeCAF(id); };
  function holdFrames(on) {
    paused = on;
    if (on) {
      for (const [id, cb] of pendingFrames) { nativeCAF(id); held.push(cb); }
      pendingFrames.clear();
    } else {
      const frames = held; held = [];
      for (const cb of frames) window.requestAnimationFrame(cb);
    }
  }
  function setup() {
    const s = document.createElement('style');
    s.textContent = 'html,body{background:transparent!important}main,nav,#file{display:none!important}';
    document.head.appendChild(s);
    // The burst can be outside Punch's canvas while he is chasing the pointer.
    const canvas = document.createElement('canvas');
    canvas.style.cssText = 'position:fixed;left:0;top:0;pointer-events:none;display:none';
    burstCanvas = canvas;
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
      if (window.__mcBurstPink) {
        ctx.strokeStyle = `rgba(234,76,134,${1 - age})`; ctx.lineWidth = 3; ctx.lineCap = 'round';
        for (let i = 0; i < 6; i++) {
          const a = i * Math.PI / 3 + .3, r = 11 + age * 8;
          ctx.beginPath(); ctx.moveTo(half + Math.cos(a) * r, half + Math.sin(a) * r);
          ctx.lineTo(half + Math.cos(a) * (r + 5), half + Math.sin(a) * (r + 5)); ctx.stroke();
        }
      } else drawBurst(ctx, half, half, age);
    };
  }
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', setup); else setup();

  let buttons = 0, lastX, lastY, petX = 0, petY = 0, busy = false, invoke = null;
  // Any left-button drag: pressed while held, starts only after > ~12 physical px movement.
  let press = null, dragging = false, osLeft = null, osUpTicks = 0;
  const DRAG_PX = 12;
  // The web handler checks DOM ancestry, so dispatch on the body.
  const fire = (type, extra) => document.body.dispatchEvent(new PointerEvent(type, {bubbles: true, cancelable: true, pointerType: 'mouse', clientX: petX, clientY: petY, ...extra}));
  function feed(s) {
    if (paused) return;
    const [x, y, l, t, fallback, dpr] = s;
    left = l; top = t; scale = dpr;
    petX = (x - l) / dpr + (fallback ? BESIDE[0] : 0);
    petY = (y - t) / dpr + (fallback ? BESIDE[1] : 0);
    if (petX !== lastX || petY !== lastY) {
      lastX = petX; lastY = petY;
      fire('pointermove', {buttons});
    }
    let gotDown = false;
    for (let i = 6; i < s.length; i += 3) {
      const [edge, clickX, clickY] = [s[i], s[i + 1], s[i + 2]];
      if (edge === 100 || edge === -100) { wheelScroll(edge > 0 ? 1 : -1); continue; }
      if (edge === 99) {
        const downNow = clickX !== 0;
        osUpTicks = downNow ? 0 : (osLeft === false ? osUpTicks + 1 : 1);
        osLeft = downNow;
        continue;
      }
      const button = Math.abs(edge) - 1, down = edge > 0, bit = [1, 4, 2][button];
      buttons = down ? buttons | bit : buttons & ~bit;
      desktopButtons = buttons;
      // Other buttons stay away from the page mid-drag: a tap would freeze over the drag pose, its release would drop it.
      if (!(dragging && button)) fire(down ? 'pointerdown' : 'pointerup', {button, buttons});
      if (down) {
        burst = {x: clickX, y: clickY, start: clock};
        invoke('note', {msg: `click button=${button} paw=${pet.paw} tap=${pet.tap.toFixed(3)} phys=(${clickX},${clickY})`}).catch(() => {});
        if (button === 0) { press = {x: clickX, y: clickY}; gotDown = true; osUpTicks = 0; }
      } else if (button === 0) {
        press = null;
        endDrag("release");
      }
    }
    // Missed release: Raw Input up edge never arrived but Windows has said the button is
    // up for two ticks (not on the same tick as the down edge, which could lag one sample).
    if (!gotDown && osLeft === false && osUpTicks >= 2 && (buttons & 1)) {
      buttons &= ~1;
      desktopButtons = buttons;
      fire('pointerup', {button: 0, buttons});
      press = null;
      endDrag("button up");
    }
    // Any left-button drag: only while left is still held and the pointer moved > ~12 px
    // since pressing. Normal clicks and double-clicks stay under the threshold.
    if ((buttons & 1) && press && !dragging && Math.hypot(s[0] - press.x, s[1] - press.y) > DRAG_PX) {
      startDrag();
    }
  }
  // Approved file-drag pose (one hand on the red dot, the other dragging the toy; the file
  // element stays hidden in the overlay) reused for every left-button drag. Reads only
  // button state and position; never touches the real drag/drop.
  function startDrag() {
    if (paused || grab || pet.dizzy < DAZED) return;
    pet.tap = 9;                      // a tap that turned into a drag is no longer a click
    grab = [38, 20];
    got = true;
    if (pet.drag < .1) pet.trail = [88, -18];
    dragging = true;
    invoke('note', {msg: "drag start"}).catch(() => {});
  }
  function endDrag(reason) {
    if (!dragging) return;
    dragging = false;
    grab = null;
    got = false;
    invoke('note', {msg: `drag end ${reason}`}).catch(() => {});
  }
  // Real mouse/touchpad wheel from the Raw Input watcher in main.rs. Every turn goes
  // through index.html's approved startScroll exactly like the page's own wheel handler:
  // repeated turns keep pet.scroll under HANG (one continuous climb/slide), a direction
  // change updates pet.way at once without dropping to the ground, and the page brings
  // him down 0.5 s after the last turn. A click already interrupts it in index.html.
  function wheelScroll(way) {
    if (paused || !invoke || grab || pet.dizzy < DAZED) return;
    const fresh = pet.scroll >= HANG;
    startScroll(way);
    if (fresh) invoke('note', {msg: `scroll start way=${way}`}).catch(() => {});
  }
  function loop() {
    if (paused) { looping = false; loopId = 0; return; }
    if (!busy) {
      busy = true;
      invoke('tick', {clock, px: petX, py: petY, iw: innerWidth, ih: innerHeight, dpr: devicePixelRatio, run: +pet.running, moving: +pet.moving})
        .then(s => { busy = false; if (!paused) feed(s); }, () => { busy = false; });
    }
    loopId = nativeRAF(loop);
  }
  function start() {
    invoke = window.__TAURI__.core.invoke;
    startLoop();
  }
  function startLoop() {
    if (looping || paused || !invoke) return;
    looping = true;
    loopId = nativeRAF(loop);
  }
  // Core Audio reports changes without taking over the pointer or the volume keys.
  window.__mcVolume = say => {
    if (!paused && invoke && startSystemVoice(say)) {
      invoke('note', {msg: `volume start say=${say}`}).catch(() => {});
    }
  };
  // Windows busy pointer from the loading watcher in windows.rs. Uses index.html's own
  // loading state (pet.load) and approved ring/jog/toy animation unchanged. One call starts
  // and one ends a continuous loading reaction; repeated calls while active are ignored.
  window.__mcLoading = on => {
    if (paused || !invoke || on === loading) return;
    loading = on;
    pet.load = on ? 1e9 : 0;
    invoke('note', {msg: `loading ${on ? 'start' : 'end'}`}).catch(() => {});
  };
  window.__mcSetPaused = on => {
    if (on === paused) return;
    if (on) {
      holdFrames(true);
      if (loopId) { nativeCAF(loopId); loopId = 0; }
      looping = false;
      buttons = 0; desktopButtons = 0;
      burst = null;
      if (burstCanvas) burstCanvas.style.display = 'none';
      pet.tap = 9;     // drop any half-drawn click animation; Resume starts fresh
      pet.voice = 9;   // and cancel any half-drawn volume reaction
      pet.scroll = 9; pet.high = 0; pet.vine = 0; pet.set = 0; pet.slide = 0;   // and any scroll
      loading = false; pet.load = 0;   // and any loading reaction (nothing while paused)
      press = null; dragging = false; grab = null; got = false; osLeft = null; osUpTicks = 0;   // and any drag pose
    } else {
      lastX = lastY = undefined;   // first tick sends a fresh pointer position
      press = null; osLeft = null; osUpTicks = 0;
      holdFrames(false);
      startLoop();
    }
  };
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', start); else start();
})();
