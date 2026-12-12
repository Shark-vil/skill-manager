# Skill Manager

Skill Manager installs agent skills from GitHub repositories and local folders containing `SKILL.md` files. It tracks each installation's source, destination, and checksum in `%LOCALAPPDATA%\SkillManager\installed.json`. Git repositories are cached in `%LOCALAPPDATA%\SkillManager\repos`.

## Install on Windows

Install or refresh from PowerShell in one command:

```powershell
$project = Join-Path $env:LOCALAPPDATA 'SkillManager\app'; if (!(Test-Path -LiteralPath $project)) { git clone https://github.com/Shark-vil/skill-manager.git $project; if ($LASTEXITCODE) { throw 'Clone failed' } }; $installer = Join-Path $project 'installers\install.ps1'; if (!(Test-Path -LiteralPath $installer)) { $installer = Join-Path $project 'install.ps1' }; powershell -NoProfile -ExecutionPolicy Bypass -File $installer
```

You need Python 3 (with the `py` launcher) and Git. Run `installers\install.bat` from the project folder, or run the PowerShell installer directly:

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\install.ps1
```

The installer appends its command directory to your user PATH while preserving the existing entries. Open a new terminal and run `skm` to open the interactive menu. On supported terminals, the menu uses an alternate screen and restores your original terminal view on exit. The menu uses Russian for Russian locales and English for all others.

`skm` is shorthand for `skill-manager`. Run `skm --help` to see the available commands.

If either command name is already in use, the installer prompts for a replacement and saves your choices for future runs. To detect aliases or functions defined in your current PowerShell session, run `& .\installers\install.ps1` from that session.

## Install on Linux

With Python 3.9 or newer, Git and Bash, run:

```bash
project="${XDG_DATA_HOME:-$HOME/.local/share}/skill-manager"; ( [ -d "$project/.git" ] || git clone https://github.com/Shark-vil/skill-manager.git "$project" ) && ( if [ -f "$project/installers/install.sh" ]; then bash "$project/installers/install.sh"; else bash "$project/install.sh"; fi )
```

Run `~/.local/bin/skm`, or add `~/.local/bin` to PATH to use `skm` and `skill-manager` by name. The default Codex destination is [`~/.agents/skills`](https://developers.openai.com/api/reference/cli). Claude Code uses `~/.claude/skills`; select it with `--target`. On Linux the manager stores its registry and cache in `~/SkillManager`.

## Automatic updates

The installers and the manager check GitHub's `master` branch and apply fast-forward updates to a clean local `master` checkout. Rerunning the one-line installation command checks for updates. At startup the manager runs the new version with the same arguments after updating. ZIP installations, modified or diverged checkouts, and offline launches continue with the local version. Updates keep your command names and skill registry.

## Examples

```powershell
skm discover https://github.com/arjun988/blender-skills --subdir .claude/skills
skm install https://github.com/arjun988/blender-skills --subdir .claude/skills --names blender-director animation
skm install C:\my-skills --target "$HOME\.agents\skills"
skm list
skm update animation
skm remove animation
```

Omit `--names` to install every skill found in the selected source. Use `--target` to choose the destination. The default is `~/.agents/skills`.

Skill folders are installed directly under the destination so agents can discover them. Use `skm list` to see where each skill came from. If multiple installations share a name, pass the full installation path from the list to `skm update` or `skm remove`.

The manager asks for confirmation on every first installation and when an update adds or changes executable files. You can open the temporary folder before confirming. On Linux, opening the folder uses `xdg-open`; the terminal also prints its path. Executable detection uses known extensions, file headers and Linux execute bits.

The manager suggests `scripts/` for code, `references/` for common text and documentation formats, and `assets/` for common image, spreadsheet and template formats. Other files are copied as supplied. Accept or decline each suggested move. The manager remembers the answer for that source, skill and relative file path. Moves apply to the temporary copy and can affect relative references. Menu item **6** clears the saved answers.

The manager protects existing folders from being overwritten and blocks updates or removal when an installed skill has local edits. Back up those edits before replacing the installed copy. Install any required MCP servers and other dependencies separately.

Git updates use `git pull --ff-only` and require a clean cached checkout. Run one manager operation at a time.

## Import skills from Codex plugins

Choose **7** in the menu or run `skm import-codex`. The manager reads the skill directories declared by plugin manifests in `~/.codex/plugins/cache` and skips occupied names in `~/.agents/skills`. Enter a plugin number such as `p1` to select all of its missing skills, or enter `p1?` to see the individual skill numbers. You can combine selections with commas or enter `all`. If multiple candidates share a name, choose one of them.

Each import creates a directory symlink to the cached skill, including its supporting files. When the menu opens or `skm import-codex` runs, the manager offers to remove broken links into the cache. If Codex removes an old plugin version, remove the broken link and import the skill again from the available version. Windows must allow your account to create symbolic links.
