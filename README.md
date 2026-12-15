# FirestoneClicker

A small bot that keeps "Firestone - Idle Clicker Online RPG" progressing while you are away.
It looks at the screen and clicks, like a player would. It never spends gems, never drags the
map, and never reads game memory or talks to the network.

## What it does, each cycle

- Heroes: presses every green Upgrade button in the heroes menu.
- Guild: claims and restarts expeditions, awakens heroes when affordable, buys personal tree
  nodes (off by default).
- Guardian: evolves when the red dot shows, trains the guardian you pick.
- Alchemist: collects finished experiments, completes free speed-ups, starts new ones.
- Oracle: claims and starts rituals.
- Research: claims finished research and starts any available one in view.
- Map: claims finished missions and starts new ones while squads are idle, panning across
  the whole world when the one to start is off screen. Titan missions go first.

A few things only need doing a couple of times a day. They run at the hours set in their
`run_at` list (Campaign loot and Engineer instead wait `every_h` hours after their last claim)
and are remembered in `state.json`, so a restart does not repeat them:

- Arena of Kings: fights the opponent position you choose until the day's attempts are used.
- Free pickaxes: claims them from the guild market's Supplies tab.
- Daily missions: clears both Dungeon fights and every Liberation card.
- Campaign loot and Engineer: claim their chests when the 6 hour timers are up.
- Market: claims the free Mystery box and presses the daily Check In.
- Oracle's gift: claims the free card on the Oracle's Market tab.

Then it pauses (60 seconds by default) and goes again.

## Requirements

- Windows 10 or 11.
- Firestone from Epic or Steam, in English. With the Epic version the bot starts the game
  itself when it is not running, and starts it again after a crash; the Steam version has to
  be running already.
- A 1920x1080 monitor at 100% display scaling. The bot maximizes the game window itself.
- The classic hero menu (the one opened with the U key). The "new adventure" layout with hero
  cards along the bottom is not supported.
- Account level 200 or higher so every feature is unlocked.

The bot refuses to start, with a message saying why, when the game cannot be started or the
window is not 1920x1080.

## Install and run

1. Download `FirestoneClicker-<version>-win64.zip` from the Releases page and unzip it anywhere.
2. Open `settings.toml` (next to the exe) in any text editor and turn off what you do not want.
   Every feature is on by default except the personal tree.
3. Start Firestone and get to the main screen.
4. Double-click `FirestoneClicker.exe`. A console window shows what it is doing; the same text
   goes to `bot.log` next to the exe.
5. Stop it with Win+Esc or Ctrl+C in the console.

When you use the mouse or keyboard, the bot notices before its next click, pauses, and carries on
after 5 minutes without input (it brings the game back to the front first). It can still get one
click in while you reach for the mouse, so stop it with Win+Esc for longer sessions.

`settings.toml` controls which features run, which hero slots, alchemist experiments or tree
nodes to use, which guardian to train, the arena opponent, the hours for the once-a-day
features, and the pause between cycles. Changes apply the next
time you start the bot. If you delete the file, the next run recreates the defaults.

### Windows says it protected your PC

The exe is not code-signed, so SmartScreen shows a warning the first time. Click "More info",
then "Run anyway". Some antivirus tools also flag it because it bundles a keyboard-hook
library used for the Win+Esc stop key. If that worries you, the source is right here: run
`build.ps1` to build the exe yourself.

## Troubleshooting

- `FirestoneClicker.exe --check` reports the window it found, the client size, and whether
  the main-screen markers are visible. Run it on the main screen with no dialog open.
- `FirestoneClicker.exe --once heroes` runs a single feature and exits. Feature names:
  `heroes`, `guild`, `guardian`, `alchemist`, `oracle`, `research`, `map_missions`, `arena`,
  `pickaxes`, `daily_missions`, `campaign_loot`, `engineer`, `market`, `oracle_gift`. `--once` ignores `run_at` and `every_h`.
- `FirestoneClicker.exe --dry-run` runs one cycle without clicking anything.
- When a feature fails the bot saves a screenshot in `diag/` and carries on. If it cannot get
  back to the main screen it tries again next cycle.

## Running from source

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest -q
uv run python -m firestone_clicker
```

## Credits and licence

MIT, see `LICENSE`. The screen coordinates and colour probes derive from
[Lutakh/firestone-bot](https://github.com/Lutakh/firestone-bot) (MIT), itself a port of
Deaeth85's AutoHotkey Firestone Bot. Automating a game may be against its terms of service;
use at your own risk.
