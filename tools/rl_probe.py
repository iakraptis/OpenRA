"""Probe what an external agent can do in a mod through the RL bridge (OpenRA.RL.exe, headless).

Starts the mod with the RL agent in Multi0 and the mod's AI in Multi1, then reports what the agent observes and
whether train / build / place / move / fast-advance work. A report, not a pass/fail test.
Usage: <venv python> tools/rl_probe.py <engine-dir> <mod-repo> <mod-id> <map> <ai-type> <out-dir>
  e.g. .venv/Scripts/python.exe tools/rl_probe.py . ../primwars pw 2-one-vs-one medium <out-dir>
First found (2026-11-28, OpenPW): observation, training, research, movement and speed work; building with workers,
gathering berries, population and spells need an OpenPW adapter (plan.md Phase 5b).
"""
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from openra_env.server.bridge_client import BridgeClient, commands_to_proto, observation_to_dict

engine, repo, mod, map_name, ai, out = (Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4],
                                         sys.argv[5], Path(sys.argv[6]))
out.mkdir(parents=True, exist_ok=True)
args = [str(engine / 'bin' / 'OpenRA.RL.exe'), f'Game.Mod={mod}', f'Engine.EngineDir={engine}',
        f'Engine.ModSearchPaths={repo / "mods"},{engine / "mods"}', 'Game.Platform=Null',
        'Graphics.Mode=Windowed', 'Graphics.WindowedSize=1920,1080', f'Engine.LogDir={out / "logs"}',
        f'Engine.ReplayDir={out}', f'Launch.Map={map_name}', f'Launch.Bots=Multi0:rl-agent,Multi1:{ai}', 'Launch.Seed=1']
log = open(out / 'stdout.txt', 'w', encoding='utf-8')
proc = subprocess.Popen(args, cwd=engine, stdout=log, stderr=subprocess.STDOUT)


def advance(client, ticks, commands=None):
    proto = commands_to_proto(commands).commands if commands else None
    return observation_to_dict(client.fast_advance_unary(ticks, proto))


def summary(obs):
    units = Counter(u['type'] for u in obs['units'])
    buildings = Counter(b['type'] for b in obs['buildings'])
    return (f'tick {obs["tick"]}: economy {obs["economy"]} | units {dict(units)} | buildings {dict(buildings)} | '
            f'production {[(p["item"], round(p["progress"], 2)) for p in obs["production"]]}')


try:
    client = BridgeClient(port=9999, timeout_s=30.0)
    t0 = time.time()
    ready = client.wait_for_ready(max_retries=120, retry_interval=1.0)
    print(f'bridge ready: {ready} after {time.time() - t0:.0f}s')
    if not ready:
        sys.exit(1)

    obs = advance(client, 1)
    print('START', summary(obs))
    print('available_production:', obs['available_production'])
    print('map_info:', obs['map_info'], '| spatial channels:', obs['spatial_channels'],
          '| enemies visible:', len(obs['visible_enemies']))
    home = (obs['units'] or obs['buildings'])[0]
    hx, hy = home['cell_x'], home['cell_y']

    # Try to start each available item once (train for units, build for buildings) and see what is accepted.
    started = {}
    for item in obs['available_production'][:12]:
        for action in ('train', 'build'):
            o = advance(client, 3, [{'action': action, 'item_type': item}])
            if any(p['item'] == item for p in o['production']):
                started[item] = action
                break
    print('production orders accepted:', started)

    # Advance and place any finished building next to home.
    placed = []
    for _ in range(30):
        obs = advance(client, 60)
        for p in obs['production']:
            if p['progress'] >= 1.0 and started.get(p['item']) == 'build' and p['item'] not in placed:
                for dx, dy in [(4, 0), (-4, 0), (0, 4), (0, -4), (5, 3), (-5, -3), (3, 5), (-3, 5)]:
                    o = advance(client, 5, [{'action': 'place_building', 'item_type': p['item'],
                                             'target_x': hx + dx, 'target_y': hy + dy}])
                    if any(b['type'] == p['item'] for b in o['buildings']):
                        placed.append(p['item'])
                        break
    print('placed buildings:', placed)
    print('AFTER PRODUCTION', summary(obs))

    if obs['units']:
        u = obs['units'][0]
        target = (u['cell_x'] + 6, u['cell_y'] + 2)
        advance(client, 1, [{'action': 'move', 'actor_id': u['actor_id'], 'target_x': target[0], 'target_y': target[1]}])
        obs = advance(client, 150)
        moved = next((x for x in obs['units'] if x['actor_id'] == u['actor_id']), None)
        print(f'move order: {u["type"]} {u["actor_id"]} from ({u["cell_x"]},{u["cell_y"]}) toward {target}: now '
              f'{(moved["cell_x"], moved["cell_y"]) if moved else "gone"}')

    t1, tick1 = time.time(), obs['tick']
    obs = advance(client, 4000)
    print(f'fast-advance 4000 ticks: tick {tick1} -> {obs["tick"]} at {(obs["tick"] - tick1) / (time.time() - t1):.0f} ticks/s')
    print('LATER', summary(obs))
    print('enemies visible:', Counter(e['type'] for e in obs['visible_enemies']),
          '| enemy buildings visible:', Counter(e['type'] for e in obs['visible_enemy_buildings']),
          '| done:', obs['done'], obs['result'])
finally:
    try:
        client.close()
    except Exception:
        pass
    proc.kill()
    proc.wait()
    log.close()
