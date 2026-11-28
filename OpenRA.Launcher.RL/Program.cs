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
	/// The bridge (OpenRA.Mods.RL.dll) and its bot definition (common|rules/rl-bot.yaml, common|fluent/rl.ftl) are added
	/// through Engine.ExtraAssemblies / Engine.ExtraRules / Engine.ExtraFluent; pass any of them to override the default.
	/// </summary>
	static class Program
	{
		static readonly (string Key, string Value)[] Defaults =
		[
			("Engine.ExtraAssemblies", "OpenRA.Mods.RL.dll"),
			("Engine.ExtraRules", "common|rules/rl-bot.yaml"),
			("Engine.ExtraFluent", "common|fluent/rl.ftl"),
		];

		[STAThread]
		static int Main(string[] args)
		{
			var all = new List<string>(args);
			foreach (var (key, value) in Defaults)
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
