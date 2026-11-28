#region Copyright & License Information
/*
 * Copyright (c) The OpenRA Developers and Contributors
 * This file is part of OpenRA, which is free software. It is made
 * available to you under the terms of the GNU General Public License
 * as published by the Free Software Foundation, either version 3 of
 * the License, or (at your option) any later version. For more
 * information, see COPYING.
 */
#endregion

using System;
using System.Collections.Generic;
using System.Linq;

namespace OpenRA.Launcher.RL
{
	/// <summary>
	/// OpenRA.RL.exe: runs the game like OpenRA.exe, with the RL bridge added to the chosen mod.
	/// Example: OpenRA.RL.exe Game.Mod=ra Game.Platform=Null Launch.Map=singles.oramap Launch.Bots=Multi1:rl-agent,Multi0:normal
	/// The bridge (OpenRA.Mods.RL.dll) and its bot definition (common|rules/rl-bot.yaml, or rl-bot-stock.yaml for the stock
	/// mods; common|fluent/rl.ftl) are added
	/// through Engine.ExtraAssemblies / Engine.ExtraRules / Engine.ExtraFluent; pass any of them to override the default.
	/// </summary>
	static class Program
	{
		// The stock mods spell their player actor `Player:`; ours (OpenSYW, OpenPW, OpenWBC) `player:`. Rule files merge
		// actors by exact name, so the bot definition must match the mod's spelling.
		static readonly string[] StockMods = ["ra", "cnc", "d2k", "ts"];

		[STAThread]
		static int Main(string[] args)
		{
			var mod = args.FirstOrDefault(a => a.StartsWith("Game.Mod=", StringComparison.Ordinal))?["Game.Mod=".Length..];
			var botRules = StockMods.Contains(mod) ? "common|rules/rl-bot-stock.yaml" : "common|rules/rl-bot.yaml";
			(string Key, string Value)[] defaults =
			[
				("Engine.ExtraAssemblies", "OpenRA.Mods.RL.dll"),
				("Engine.ExtraRules", botRules),
				("Engine.ExtraFluent", "common|fluent/rl.ftl"),
			];

			var all = new List<string>(args);
			foreach (var (key, value) in defaults)
				if (!args.Any(a => a.StartsWith(key + "=", StringComparison.Ordinal)))
					all.Add($"{key}={value}");

			AppDomain.CurrentDomain.UnhandledException += (_, e) => ExceptionHandler.HandleFatalError((Exception)e.ExceptionObject);

			try
			{
				return (int)Game.InitializeAndRun(all.ToArray());
			}
			catch (Exception e)
			{
				ExceptionHandler.HandleFatalError(e);
				return (int)RunStatus.Error;
			}
			finally
			{
				Log.Dispose();
			}
		}
	}
}
