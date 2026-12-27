# Monkey Cursor: notes for agents

The whole app is `index.html`: plain HTML, CSS and JavaScript on one canvas, with no libraries and no build step.

## Where files go
- Top level: only `index.html`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `LICENSE` and `.gitignore`.
- `docs/`: the plan, the pose sheet and other notes. `tests/`: checks.
- Stage 2 only: the desktop app's code goes in its own folder, not at the top level.
- No copies like `index-v2.html`. Git keeps the old versions.
- Windows-only desktop code lives in its own file, behind one `#[cfg(target_os = "windows")]`. Do not scatter `#[cfg]` lines through shared code. Shared files carry no Windows code or Windows file paths. Windows crates go under `[target.'cfg(windows)'.dependencies]`. Other platforms get small placeholders that do nothing and never hide the normal pointer.

## Design the owner has approved. Do not change it unasked
- Simple, flat, rounded cartoon. Not pixel art, not realistic, no outline around him.
- Punch: grey-brown fur, peach face, dot eyes, two small ears half covered by fur.
- Punch's body: slightly pear-shaped. Arms and legs are soft and chubby, full at the shoulder and thigh and slimmer at the end, in the same colour as his body. Big hands with a thumb, long feet with a separate big toe. Never thin sticks or a different limb colour. The limb shading is soft and stays inside the limb's edge, never a dark outline.
- The toy: an orange orangutan, bigger than Punch when stretched out. It never leaves him, except while he scrolls (see Scrolling below).
- No heart. (An earlier version had one and it was removed.)
- Three walks, all kept: drag (toy pulled along the ground behind him), carry (toy held level across his body), hug.
- Sleep: the toy lies flat on the ground as a pillow; he sits curled against it with his head resting on it. Nothing may look like it is floating.
- File drag: one hand on the file, the other dragging the toy. He never turns his back while holding a file.
- Dizzy (mouse shaken fast, or the Dizzy button): he hugs the toy and spins three times fast, the toy drops flat behind his feet, he sways with spiral eyes (๑) and weak knees, plops onto his bottom, then falls onto the toy with little stars circling his head.
- Running (mouse moved fast, or the Running button): he runs low like an animal, back level, bounding from both legs onto his free hand, while his other hand drags the toy along the ground behind him. Never while holding a file.
- Waking up (mouse moved after he slept, or the Wake up button): he sits up half-asleep, yawns with both arms stretched right up beside his head, scratches his head, then turns to the toy, picks it up into a hug and stands. The toy stays flat on the ground until he takes hold of it.
- Left click (or the Tap button): he taps with the hand on the left side of the screen. That arm stays behind the toy and the hand comes round its side to the click point.
- Right click (or the Right click button): he taps with the hand on the right side of the screen, reaching across in front of the toy. His body and belly stay behind the toy. Left and right always mean the sides of the screen, not his own.
- Middle click (or the Middle click button): he takes the toy's wrist, lifts its arm and guides its paw onto the click point, then lowers it and lets go. His other hand holds the toy. The toy never taps by itself.
- Scrolling (mouse wheel, or the Scroll up and Scroll down buttons): he sets the toy down at the foot of a leafy vine that runs through the click point. Up: he climbs hand over hand. Down: he hops up the vine, then slides down it with his mouth open. The toy stays in view below, looking up at him. When scrolling stops he slides back down and picks it up into a hug. He stays on the pointer; the ground sinks instead. Never while holding a file.
- Loading (the computer is busy; for now only the Loading button): a loading ring, grey with an orange arc chasing round it, pops up through the click point. He jogs inside it like a hamster in a wheel, with the toy riding on his back and hugging him. He still follows the pointer, clicks and scrolls, then goes back to the wheel. He never sits or sleeps while loading. No music notes.
- Volume up, volume down and mute (for now only their buttons): he lays the toy flat and level on the ground behind him, head to the right, and sits in front of it, one hand on his chest and one on his knee. Volume up: he calls "OOH OOH AAAH!" with each word bigger. Volume down: "ooh ooh aah…" with each word smaller. Mute: he covers his mouth with both hands, no words. Then he picks the toy up into a hug. The toy goes round his side, never through him, and nothing covers its face. Never while holding a file.

## Originality
- The idea came from a cat cursor site, https://cat-cursor-xi.vercel.app. Look at it for ideas about movement only. Never copy its code, art, text or sounds.
- Do not trace photos of Punch or copy the shop design of his real toy. Do not suggest the zoo endorses this.

## How the code works
- He is a 3D skeleton drawn flat. Points are [x = his side, y = up, z = the way he faces]. `view()` turns them for the screen.
- `parts` collects every shape with a depth, then draws far to near. The last argument of `bone`, `boneAt`, `ball` and `ballAt` nudges that depth.
- `limb()`, `hand()` and `foot()` draw his arms and legs in every pose. Use them for new moves; do not draw his limbs with `bone()`.
- `update(dt)` moves the state. `draw()` paints one frame. Keep them separate.
- `pet.drag`, `pet.carry`, `pet.rest` and `pet.hold` run from 0 to 1 and blend the poses. In `draw()`, `both(hug, drag, carry, pillow)` gives each point of the toy its place in all four.
- `SPOT` is the click point relative to his feet. The pointer, his tapping paw and a held file all meet there, so keep it exact.
- `mood()` picks the status text and has a self-check that runs on load.
- Opening `index.html#film` stops the animation loop, so tests can step frames with `update()` and `draw()`.

## Before calling a change done
1. Run `python tests/check.py`.
2. Look at `docs/poses.png`. The usual bug is clipping: a hand or arm drawn in front when it should be behind. Check all eight directions, not just one.

## Versions
- Every new build gets a new version number, even small fixes. Never reuse 1.1.0.

## Goal: desktop app
- He should replace the pointer across the whole desktop, on both Windows and Mac.
- Reuse `update()` and `draw()` as they are. Only the input and the window around them should be new.
- Needs a see-through, always-on-top window that lets clicks pass through, and the global mouse position and buttons.
- Must have: a quick way to quit, and the normal pointer always restored on exit or crash.
- Not decided yet: which app framework to use, and how to tell a real file drag from any other drag.
