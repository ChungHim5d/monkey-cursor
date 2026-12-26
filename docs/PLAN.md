# PLAN

Goal: Punch, a cartoon monkey, replaces the mouse pointer on Windows and Mac.
Rules and approved design: `AGENTS.md`. Read it first.

## Stage 1, design: finalised
The owner said "design finalised" on 2026-12-26.
Any further design change is still made by the designer in `index.html`, one move at a time, and approved by the owner.

| # | Move | Happens when | Starting idea (not approved yet) | Status |
|---|---|---|---|---|
| 1 | Dizzy | the mouse is shaken fast | Approved design: he hugs the toy and spins three times fast, the toy drops flat behind his feet, he sways with spiral eyes (๑) and weak knees, plops onto his bottom, then falls onto the toy with little stars circling his head | APPROVED |
| 2 | Running | the mouse moves fast | Approved design: he runs low like an animal, back level, bounding from both legs onto his free hand, while his other hand drags the toy along the ground behind him | APPROVED |
| 3 | Waking up | the mouse moves after he slept | Approved design: he sits up half-asleep, yawns with both arms stretched right up beside his head, scratches his head, then turns to the toy, picks it up into a hug and stands | APPROVED |
| 4 | Right click | right mouse button | Approved design: he keeps hugging the toy and taps with the hand on the right side of the screen, reaching across in front of the toy. Left click uses the hand on the left side of the screen, with that arm behind the toy and the hand coming round its side. Both hands land exactly on the click point | APPROVED |
| 5 | Middle click | middle mouse button | Approved design: he takes the toy's wrist, lifts its arm and guides its paw onto the click point, then lowers it and lets go, while his other hand holds the toy. The toy's paw lands exactly on the click point | APPROVED |
| 6 | Scrolling | the wheel turns up or down | Approved design: he sets the toy down at the foot of a leafy vine through the click point. Scroll up: he climbs hand over hand. Scroll down: he hops up the vine, then slides down it with his mouth open. The toy sits below looking up at him. When scrolling stops he slides back down and picks it up into a hug | APPROVED |
| 7 | Loading | the computer is busy | Approved design: a loading ring, grey with an orange arc chasing round it, pops up through the click point. He jogs inside it like a hamster in a wheel, with the toy riding on his back and hugging him, until it is over | APPROVED |
| 8 | Volume up, volume down, mute | the volume changes or is muted | Approved design: he lays the toy flat on the ground behind him and sits in front of it. Up: he calls "OOH OOH AAAH!" in growing words. Down: "ooh ooh aah…" in shrinking words. Mute: he covers his mouth with both hands. Then he picks the toy up into a hug | APPROVED |

Status: TODO > ASK OWNER > DESIGNING > SHOW OWNER > APPROVED

### Steps for each move
1. Manager asks the owner how it should look and whether he has a photo of Punch doing it. Wait for the answer.
2. Designer builds that one move, with a button on the page to play it, since phones have no wheel or right click.
3. Designer adds the pose to `tests/check.py`, runs it, and checks `docs/poses.png` for clipping.
4. Manager shows the owner and waits. If he wants changes, go back to step 2.
5. Once he approves: set APPROVED here, add the move to the approved list in `AGENTS.md`, then start the next one.

### Already approved
Punch's soft-limbed body. Drag, carry and hug walks. Left-click tap. Sit. Sleep. Dragging a file. Dizzy. Running. Waking up. Right click. Middle click. Scrolling. Loading. Volume up, volume down and mute.

## Now: Stage 2, desktop app
UNLOCKED on 2026-12-26. Not planned yet: the planner still has to discuss the app with the owner, then writes the Stage 2 steps here.

## Log
One line per finished move: date, move, what was decided.
- 2026-12-26, body redesign: thin stick limbs replaced with soft, chubby ones in his body colour. Face, head, ears and toy unchanged.
- 2026-12-26, dizzy: three quick spins hugging the toy, toy drops behind him, sway, plop, then he falls onto it. Spiral eyes and stars. About 3.6 seconds. Limb shading also softened.
- 2026-12-26, running: low on all fours, pushing with both legs and one hand, the other hand dragging the toy. Starts above about 900 px/s and stops below 400. Never while holding a file.
- 2026-12-26, waking up: sits up, yawns with both arms raised high, scratches his head, picks up the toy. About 3.1 seconds. Plays when the mouse moves once he is fully asleep; a click or tap skips it.
- 2026-12-26, right click: the hand on the right side of the screen taps for right click, the one on the left side for left click. Left and right mean the sides of the screen, not his own. Clipping fixed in both: the left-click arm stays behind the toy, and his belly stays behind it on right click.
- 2026-12-26, middle click: added by the owner before scrolling. Punch holds the toy's wrist and guides its paw to the click point, so the toy never moves by itself.
- 2026-12-26, scrolling: he climbs or slides on a vine and stays on the pointer while the ground sinks away. The owner chose to let him leave the toy at the foot of the vine and fetch it when scrolling stops, about half a second after the last turn of the wheel. A click brings it straight back. Also fixed: tapping during the dizzy spin on a freshly opened page made the toy disappear.
- 2026-12-26, loading: he jogs in a loading ring with the toy on his back. A first version, rocking the toy with music notes, was rejected because the owner wanted a loading symbol. He still follows the pointer, clicks and scrolls while loading. A web page cannot tell when the computer is busy, so for now only the Loading button plays it, for 8 seconds.
- 2026-12-26, volume up, volume down and mute: added by the owner. In a first version the toy sat upright against his side; the owner wanted it lying completely flat, with no clipping. About 2.3 seconds each; a click interrupts it. A web page cannot read the system volume or reliably see the volume keys, so for now only the buttons play them, and the word size shows the direction, not the level.
