# Camera drift at game start: engine fix for OpenPW and OpenSYW

From the engine session, 2026-12-03. For the agents working on OpenPW (`../primwars`) and OpenSYW. OpenWBC is
paused and not included.

## The bug

When a game or mission starts and the mouse hasn't moved inside the window, the camera scrolls up and left on its own
until it reaches the map's top-left corner (often black, unexplored). Edge scrolling read the never-set mouse position
(0,0) as a cursor in the corner. Full report and evidence: `../bugs/viewport-edge-scroll.md`.

## The fix

Engine tag **`jmods-20261205`** on `iakraptis/OpenRA` (commit `c544bb8307`, branch `main`, the line both mods
follow). Edge scrolling now waits until the cursor has moved. No mod code changes are needed, and neither
mod has a workaround to remove (checked: the `Viewport.LastMousePos` uses in both mods are building placement,
unrelated).

Checked on the engine side, windowed on OpenPW with the mouse still: the camera stayed put for 300 ticks with the fix,
and slid ~16 cells toward the corner in 125 ticks without it. OpenPW's 18 test maps and OpenSYW's 9 gave the same
verdicts as before, headless.

## Steps

Follow the repo's own rules (branch, no push, the user merges, plain-language report).

1. In `mod.config`: `ENGINE_VERSION="jmods-20261205"` (`AUTOMATIC_ENGINE_SOURCE` already points at
   `iakraptis/OpenRA`). Then `./make.cmd all`. Engine versions are tags `jmods-YYYYMMDD` on `main`; a tag is never
   moved, so a pin always gets the same code.
2. What else the bump brings:
   - **OpenPW** (from `a539bcd`): seeded games, `Launch.Seed` and the runner's `--seed/--repeat` (see
     `headless-tests.md`); nothing that changes normal play.
   - **OpenSYW** (from `9f29d43`, 12 commits): `netframe` (`NetFrameInterval` per game speed, default 3 as before; a
     local game keeps 3 ticks of order latency), the headless platform, the test protocol and the shared runner, and
     seeded games. None of it changes normal play unless asked for. OpenSYW has uncommitted work in its tree: commit
     or park it first.
3. Run the full suite, and compare with your last results.
4. Check the fix in the game, windowed: start the campaign's first mission (OpenPW) or a skirmish (OpenSYW) and leave
   the mouse still for ~10 seconds. The camera must stay where the game put it. Then move the cursor to an edge: edge
   scrolling must work as before.
5. Report: the commit, the suite result, and what you saw in the game.

The RL work (`rl-bridge`) also has this fix; that branch isn't needed for it.
