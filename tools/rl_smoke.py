"""RL bridge smoke test on stock Red Alert: an external Python agent plays through gRPC.

Starts OpenRA.RL.exe headless (Red Alert, no RA content installed -> Launch.AllowMissingAssets), with the RL agent in
Multi0 and the normal AI in Multi1, then uses OpenRA-RL's own BridgeClient to: deploy the MCV, build and place a power
plant, train infantry, and advance. Each step checks its effect in the observations. Prints PASS/FAIL per check.

Usage, from the engine folder (after building it, with OpenRA-RL's Python package installed in .venv):
  .venv/Scripts/python.exe tools/rl_smoke.py . <out-dir>        (Windows)
  .venv/bin/python tools/rl_smoke.py . <out-dir>                (Linux/macOS: uses bin/OpenRA.RL.exe; adapt if needed)
Exit code 0 when every check passed. Game output (stdout, logs, replay) goes to <out-dir>.
"""
import subprocess
import sys
import time
from pathlib import Path

from openra_env.server.bridge_client import BridgeClient, commands_to_proto, observation_to_dict

engine, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
args = [str(engine / 'bin' / 'OpenRA.RL.exe'), 'Game.Mod=ra', f'Engine.EngineDir={engine}',
        'Game.Platform=Null', 'Launch.AllowMissingAssets=true', 'Graphics.Mode=Windowed', 'Graphics.WindowedSize=1920,1080',
        f'Engine.LogDir={out / "logs"}', f'Engine.ReplayDir={out}', 'Launch.Map=singles.oramap',
        'Launch.Bots=Multi0:rl-agent,Multi1:normal']
stdout = open(out / 'stdout.txt', 'w', encoding='utf-8')
proc = subprocess.Popen(args, cwd=engine, stdout=stdout, stderr=subprocess.STDOUT)
results = []


def check(ok, what):
    results.append((bool(ok), what))
    print(f'{"PASS" if ok else "FAIL"}  {what}', flush=True)
    return ok


def advance(client, ticks, commands=None):
    proto = commands_to_proto(commands).commands if commands else None
    return observation_to_dict(client.fast_advance_unary(ticks, proto))


try:
    client = BridgeClient(port=9999, timeout_s=30.0)
    started = time.time()
    if not check(client.wait_for_ready(max_retries=90, retry_interval=1.0), f'bridge ready ({time.time() - started:.0f}s)'):
        sys.exit(1)

    obs = advance(client, 1)
    units = {u['type']: u for u in obs['units']}
    check('mcv' in units, f'agent starts with an MCV (units: {sorted(units)})')
    start_cash = obs['economy']['cash']

    obs = advance(client, 30, [{'action': 'deploy', 'actor_id': units['mcv']['actor_id']}])
    obs = advance(client, 60)
    buildings = {b['type']: b for b in obs['buildings']}
    if not check('fact' in buildings, f'deploy order: MCV became a construction yard (buildings: {sorted(buildings)})'):
        sys.exit(1)
    fact = buildings['fact']

    obs = advance(client, 1, [{'action': 'build', 'item_type': 'powr'}])
    for _ in range(40):
        obs = advance(client, 50)
        ready = [p for p in obs['production'] if p['item'] == 'powr' and p['progress'] >= 1.0]
        if ready:
            break
    check(ready, f'build order: power plant produced by tick {obs["tick"]} (cash {start_cash} -> {obs["economy"]["cash"]})')

    placed = False
    for dx, dy in [(3, 0), (-3, 0), (0, 3), (0, -3), (3, 3), (-3, -3), (4, 1), (1, 4)]:
        obs = advance(client, 10, [{'action': 'place_building', 'item_type': 'powr',
                                    'target_x': fact['cell_x'] + dx, 'target_y': fact['cell_y'] + dy}])
        if any(b['type'] == 'powr' for b in obs['buildings']):
            placed = True
            break
    check(placed, f'place order: power plant on the map, power {obs["economy"]["power_provided"]} provided')

    barracks = None
    for item in ['tent', 'barr']:  # Allied / Soviet barracks; the agent's faction is random
        obs = advance(client, 1, [{'action': 'build', 'item_type': item}])
        obs = advance(client, 5)
        if any(p['item'] == item for p in obs['production']):
            barracks = item
            break
    for _ in range(60):
        obs = advance(client, 50)
        if any(p['item'] == barracks and p['progress'] >= 1.0 for p in obs['production']):
            break
    for dx, dy in [(-3, 0), (0, 3), (0, -3), (-3, 3), (3, -3), (-4, 1), (1, -4), (4, 4)]:
        obs = advance(client, 10, [{'action': 'place_building', 'item_type': barracks,
                                    'target_x': fact['cell_x'] + dx, 'target_y': fact['cell_y'] + dy}])
        if any(b['type'] == barracks for b in obs['buildings']):
            break
    check(barracks and any(b['type'] == barracks for b in obs['buildings']), f'barracks ({barracks}) built and placed')

    before = sum(u['type'] == 'e1' for u in obs['units'])
    obs = advance(client, 1, [{'action': 'train', 'item_type': 'e1'}] * 3)
    for _ in range(40):
        obs = advance(client, 50)
        if sum(u['type'] == 'e1' for u in obs['units']) >= before + 3:
            break
    check(sum(u['type'] == 'e1' for u in obs['units']) >= before + 3,
          f'train order: {sum(u["type"] == "e1" for u in obs["units"]) - before} riflemen trained by tick {obs["tick"]}')

    tick0, t0 = obs['tick'], time.time()
    obs = advance(client, 3000)
    rate = (obs['tick'] - tick0) / max(1e-6, time.time() - t0)
    check(obs['tick'] - tick0 >= 2900, f'FastAdvance 3000 ticks: reached tick {obs["tick"]} at {rate:.0f} ticks/s')
    check(not obs['done'] or obs['result'], f'game state consistent after the run (done {obs["done"]}, '
          f'result {obs["result"]!r}, own buildings {len(obs["buildings"])})')
finally:
    try:
        client.close()
    except Exception:
        pass
    proc.kill()
    proc.wait()
    stdout.close()
    passed = sum(ok for ok, _ in results)
    print(f'\n{passed}/{len(results)} checks passed; game output in {out}')
    sys.exit(0 if results and passed == len(results) else 1)
