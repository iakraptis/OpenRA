# OpenPW: an RL adapter, so an agent can play OpenPW

From the engine session, 2026-11-28. For the agent working on OpenPW (`../primwars`). Background: `../../plan.md`
(Phase 5: RL approaches A and B).

## Why

An external agent (an LLM through tools, later a trained network) should be able to play OpenPW the way a player
does. The engine now has the RL bridge: a bot type `rl-agent` that serves a gRPC API (OpenRA-RL's, GPL-3), started
through a separate launcher. It was built for Red Alert. On OpenPW, part of it works and part doesn't. This adapter
fills the gap with OpenPW's own actions and state.

**OpenPW's release must not change.** Everything here is opt-in, and none of it is packaged (see "Release safety").

## Where things stand

Engine branch `rl-bridge` on `iakraptis/OpenRA`, commit `2a0c850b0438df7bd281d42fcc50d674aacef5e7` (= `headless-rl`
+ the bridge):

- `OpenRA.RL.exe`: the game plus the bridge (`OpenRA.Mods.RL.dll`, which needs ASP.NET Core). It adds the bridge to
  the chosen mod with `Engine.ExtraAssemblies` / `Engine.ExtraRules` / `Engine.ExtraFluent`. OpenPW's `mod.yaml`
  never mentions it. The normal `OpenRA.exe` is unchanged; a release publish has the same files as before.
- The bot definition for mods that spell their player actor `player:` (OpenPW does): `common|rules/rl-bot.yaml`.
- `tools/rl_probe.py` starts a mod through `OpenRA.RL.exe` (agent in `Multi0` vs the mod's AI in `Multi1`) and reports
  what the agent sees and which orders work. `tools/rl_smoke.py` is the same for stock Red Alert (passes 9/9).
- Python side: OpenRA-RL's package `openra-rl` 0.4.1 in the engine repo's `.venv` (`openra_env.server.bridge_client`).

Probe on OpenPW (`2-one-vs-one`, Tyrano vs OpenPW's `medium`, real content, seed 1; run it yourself with
`../OpenRA/.venv/Scripts/python.exe ../OpenRA/tools/rl_probe.py ../OpenRA . pw 2-one-vs-one medium <out>`):

| Works as is | Missing (this adapter) |
|---|---|
| Connection (7 s); FastAdvance ~2,700 ticks/s; same seed = same game | **Building structures**: OpenPW workers build at a cell (`Builder`, order `PwBuildAt`); the bridge only has Red Alert's build-then-place, so `available_production` has no buildings |
| Units, buildings, berries (as cash), available production (units and upgrades), map, 9-channel spatial map | **Gathering**: `harvest` uses Red Alert's harvester; OpenPW's is `BerryGatherer` (order `PwGather`). Workers stay idle and the economy stalls |
| Train a worker (`StartProduction`), research upgrades, move units | Population, levels and experience, mana, spells, meat, hunting, items, exposure: not observed and not orderable |

## Division of work

**Engine session (me), first:** the extension points below in `OpenRA.Mods.RL`, on a new engine commit. I'll give the
user the hash. Until then you can do steps 1, 2 and 5 (the project, the action and observation spec, the tests), but
the adapter's C# won't compile.

**You:** the adapter in the OpenPW repo, against those extension points.

## The engine's extension points (contract; being added to `OpenRA.Mods.RL`)

Names may still change slightly; the engine commit will say.

- **Custom actions.** New `ActionType.CUSTOM` in the proto, with a `string custom` field (the action's name, e.g.
  `"pw_gather"`). The other `Command` fields carry the arguments: `actor_id`, `target_actor_id`, `target_x/y`,
  `item_type`, `queued`.
  The bridge passes every CUSTOM command to the traits implementing
  ```csharp
  public interface IRLActionHandler
  {
      // Return true if this handler knows command.Custom; add the orders to issue (or none, if refused).
      bool TryHandle(World world, Player player, RLProto.Command command, List<Order> orders, out string error);
  }
  ```
  on the agent's player actor and the world actor. Unknown names come back as an error in the observation.
- **Extra observations.** Traits implementing
  ```csharp
  public interface IRLObservationContributor
  {
      void ContributePlayer(Player player, IDictionary<string, double> values, IDictionary<string, string> text);
      void ContributeActor(Actor actor, IDictionary<string, double> values);  // own units/buildings, visible enemies
  }
  ```
  fill new proto maps: `GameObservation.extra` / `extra_text`, and `extra` on each unit and building. Python's
  `observation_to_dict` will expose them as `obs["extra"]`, `obs["extra_text"]` and `unit["extra"]`.
- **Visible neutral actors** (generic, for every mod): a new `visible_neutrals` list (type, id, cell, health, plus
  `extra`), so OpenPW's berry bushes, items, meat and wildlife are visible to the agent.
- Your traits are added with the RL run's extra rules, not with `mod.yaml`.

## Your steps

Follow the repo's own rules: a branch from an up-to-date `main`, no push, the user merges, a plain-language report.

1. **The adapter project.** `OpenRA.Mods.Pw.RL/` in the OpenPW repo:
   - References `OpenRA.Mods.Pw`, and the engine's `OpenRA.Game`, `OpenRA.Mods.Common` and `OpenRA.Mods.RL`, each
     with `<Private>False</Private>`. Copy the reference style from `OpenRA.Mods.Pw.csproj`.
   - `<IsPublishable>false</IsPublishable>`.
   - **Not in `OpenPW.sln`.** OpenPW's packaging (`install_mod_assemblies`) publishes the whole `.sln`. An adapter in
     it would pull gRPC and ASP.NET Core into the release.
   - Build it separately, e.g. a `make.ps1`/`Makefile` target `rl` running
     `dotnet build OpenRA.Mods.Pw.RL -p:TargetPlatform=win-x64`, so `OpenRA.Mods.Pw.RL.dll` lands in `engine/bin`.
   - Its rules file `mods/pw/rules/rl-adapter.yaml` (not listed in `mod.yaml`) adds your traits to `player:` (and
     `world:` if needed).
2. **The spec.** Write down each action and observation before coding, in the repo's docs. Start from
   `OpenRA.Mods.Pw/Tests/PwTestGlobal.cs`: it already issues the real orders and reads the real state, so mirror it.
   - **Actions** (names suggested):
     - `pw_gather` (worker, bush): `BerryGatherer.OrderID` (`PwGather`);
     - `pw_build_at` (worker, building type, cell): `Builder.OrderID` (`PwBuildAt`, `TargetString` = building). Check
       `Builder.CanPlace` first and return an error if refused;
     - `pw_resume_build` / `pw_repair` (worker, site);
     - `pw_hunt` (unit, on/off): `PwHunter.Toggle`;
     - `pw_pick_up` (unit, item): `PwItemUser.OrderID`; `pw_pick_up_meat`, `pw_share_meat`;
     - `pw_cast` (caster, spell, target actor or cell), as `PwTestGlobal.CastOn`; `pw_auto_cast` (caster, spell, on/off);
     - `pw_fall_out` (`Chief.OrderID`), `pw_patrol`, `pw_unload_at`.
     - Training uses the bridge's existing TRAIN/BUILD with the producer's queue; check it covers every producer.
   - **Player observations:** population used and limit (`PwPopulation`); berries earned and spent; exposure (exposed,
     ticks left); researched upgrades; **structures each worker can build** (as `extra_text`, e.g.
     `buildable_structures`).
   - **Per-actor observations:** level, experience, experience per level, spell power, mana and max, shield, carried
     berries, gathering, hunting, carried meat, construction finished, spell cooldowns. For bushes (via
     `visible_neutrals`): berries remaining, gatherers.
3. **Implement** the handler and contributor traits.
4. **Python side.** No changes to OpenRA-RL's package. Your test script builds CUSTOM commands with the generated
   `rl_bridge_pb2` (`Command(action=CUSTOM, custom="pw_gather", ...)`) and reads `obs.extra`.
5. **Tests, headless,** modelled on `../OpenRA/tools/rl_smoke.py`. A scripted agent through gRPC that, on
   `2-one-vs-one` with seed 1:
   - sends workers to gather until berries are earned;
   - builds a house and checks the population limit rises;
   - trains units;
   - casts one spell;
   - attack-moves toward the enemy and checks it loses units or kills some.

   Each check fails without the adapter. Keep it out of the normal suite (`run_tests.py`); it needs `OpenRA.RL.exe`.
6. **Release safety** (must stay true):
   - **Package unchanged:** OpenPW's package built before and after has **the same file list**. Run
     `packaging/windows/update-portable.ps1 -Pack` or the packaging script on both commits and compare.
   - **No release file mentions RL:** nothing in `mod.yaml`, no `Assemblies` entry, no `ChromeLayout` change.
   - **Tests unchanged:** the normal suite (`python run_tests.py`) passes as before.
   - **Engine pin:** to use the bridge, `mod.config`'s engine must be the `rl-bridge` commit (or a later one the user
     gives). It's `headless-rl` plus the bridge; the engine's own release publish is unchanged (verified on the engine
     side). Run the full suite after switching, as with every engine change.
7. **Report** to the user: commits, what the scripted agent achieved (numbers), the package comparison, what wasn't
   checked.

## Not in this handoff

- An LLM agent's tool set and prompts for OpenPW. OpenRA-RL's are written for Red Alert (unit tables in
  `game_data.py`, MCP tools). That's the next step once the adapter works; the engine side will also add a
  `--rl-game-data` export of a mod's units, costs and tech tree.
- Step mode, fast reset and training (approach B): engine work, Phase 5a part 2.
