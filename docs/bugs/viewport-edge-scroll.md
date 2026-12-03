# Camera scrolls to the top-left corner when a game starts

**Engine:** `iakraptis/OpenRA` at `a539bcd57def6eab4319c2a34c46635d46a57fd3` (OpenRA bleed). The same code is in
upstream OpenRA.

## Symptom

When a game or mission starts and the mouse hasn't moved inside the game window yet, the camera scrolls up and to the
left on its own from the first tick, until it reaches the top-left corner of the map. It stops only once the mouse
moves. On a map whose corner is unexplored, the player sees a black screen and may think the game failed to draw.

Seen in OpenPW at the start of the campaign's first mission (reported by the OpenPW-RU fork, with a camera trace), and
in our own automated window captures, where the camera of a test map drifted to its top-left corner while the capture
tool moved the mouse between steps.

## Cause

- `Viewport.LastMousePos` (`OpenRA.Game/Graphics/Viewport.cs`) is a static `int2`. It starts at `(0,0)`, the
  top-left corner of the window, and is only set when the mouse moves.
- Every tick, `ViewportControllerWidget.UpdateCameraTick` (`OpenRA.Mods.Common/Widgets/ViewportControllerWidget.cs`)
  checks for edge scrolling when it is enabled and the window has input focus. `CheckForDirections` compares
  `LastMousePos` with the window edges: `(0,0)` is inside both the left and the top margin, so it returns Left and Up.
- So until the first mouse move, edge scrolling acts as if the cursor were in the top-left corner.

The same happens if the cursor really is on an edge when the world opens and stays there, for example because the
previous screen left it there.

## To reproduce

1. Enable edge scrolling (the default).
2. Start a game with the cursor not moving (for example from the command line with `Launch.Map=<map>`, or by
   pressing Enter on a menu button), and leave the mouse still.
3. The camera scrolls up and left from the start.

## Suggested fix

Don't edge-scroll until the cursor has moved in this viewport. The OpenPW-RU fork patches `ViewportControllerWidget`
this way, and reports it fixes the drift:

```csharp
readonly int2 initialMousePosition;
bool mousePositionChanged;

// In the constructor:
initialMousePosition = Viewport.LastMousePos;

// In UpdateCameraTick, before the edge check:
// The pointer can already be on an edge when the world opens.
mousePositionChanged |= Viewport.LastMousePos != initialMousePosition;

// The edge check itself:
if (mousePositionChanged && Game.Settings.Game.ViewportEdgeScroll && Game.Renderer.WindowHasInputFocus)
    edgeDirections = CheckForDirections();
```

They note that a guard based on the last mouse-move time (`Viewport.LastMoveRunTime`) didn't work: SDL can report a
move at start-up while the coordinates stay at the corner.

Being an engine bug, it is worth offering upstream (OpenRA/OpenRA) too.

## Workaround in a mod

Until the engine is fixed, a mod can set `Viewport.LastMousePos` to the centre of the window when a game loads.
Edge scrolling then sees a centred cursor, and the first real mouse move overwrites it.

## Fixed (2026-12-03, branch `headless-rl`)

The suggested fix, in `ViewportControllerWidget`: edge scrolling waits until the cursor has moved since the viewport
was created (`initialMousePosition`, `mousePositionChanged`).

Checked windowed on OpenPW with a probe map (a copy of `wildlife-test` that puts the camera in the middle of the map
and prints `Camera.Position` every tick), mouse left still:

- without the fix the camera slides up and left from tick 1: (44544, 45056) → (28128, 28640) by tick 125;
- with the fix it stays at (44544, 45056) through tick 300 (also seen by the user in the window).

OpenPW's 18 test maps and OpenSYW's 9 give the same verdicts as before (OpenSYW `pathing-test` fails as before, work
in progress); 509 unit tests pass.

Not offered upstream: the OpenRA project doesn't accept agent-written contributions (their AGENTS.md).
