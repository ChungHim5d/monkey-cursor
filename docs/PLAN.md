# PLAN

Goal: Punch, a cartoon monkey, replaces the mouse pointer on Windows and Mac.
Rules and approved design: `AGENTS.md`. Read it first.

## Now: Stage 1, design
Manager and designer only. No coder, junior coder or fixer. The designer edits `index.html`.
Do one move at a time, in this order unless the owner picks another.

| # | Move | Happens when | Starting idea (not approved yet) | Status |
|---|---|---|---|---|
| 1 | Dizzy | the mouse is shaken fast | he wobbles, spins and sits down hard, toy flopping about | TODO |
| 2 | Running | the mouse moves fast | leans far forward, big steps, toy flying out behind him | TODO |
| 3 | Waking up | the mouse moves after he slept | sits up, rubs an eye, stretches, picks up the toy | TODO |
| 4 | Right click | right mouse button | his other hand taps, so it looks different from left click | TODO |
| 5 | Scrolling | the wheel turns up or down | climbs up or slides down, following the scroll direction | TODO |
| 6 | Loading | the computer is busy | sits and rocks the toy gently until it is over | TODO |

Status: TODO > ASK OWNER > DESIGNING > SHOW OWNER > APPROVED

### Steps for each move
1. Manager asks the owner how it should look and whether he has a photo of Punch doing it. Wait for the answer.
2. Designer builds that one move, with a button on the page to play it, since phones have no wheel or right click.
3. Designer adds the pose to `tests/check.py`, runs it, and checks `docs/poses.png` for clipping.
4. Manager shows the owner and waits. If he wants changes, go back to step 2.
5. Once he approves: set APPROVED here, add the move to the approved list in `AGENTS.md`, then start the next one.

### Already approved
Drag, carry and hug walks. Left-click tap. Sit. Sleep. Dragging a file.

## Later: Stage 2, desktop app
LOCKED until the owner says "design finalised". All six moves being approved does not unlock it by itself.
Then the planner discusses the app with the owner and writes the Stage 2 steps here.

## Log
One line per finished move: date, move, what was decided.
