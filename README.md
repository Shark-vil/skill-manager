# Skill Manager

Skill Manager installs agent skills from GitHub repositories and local folders containing `SKILL.md` files. It tracks each installation's source, destination, and checksum in `%LOCALAPPDATA%\SkillManager\installed.json`. Git repositories are cached in `%LOCALAPPDATA%\SkillManager\repos`.

## Install on Windows

You need Python 3 (with the `py` launcher) and Git. Run `install.bat` from the project folder, or run the PowerShell installer directly:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

The installer appends its command directory to your user PATH while preserving the existing entries. Open a new terminal and run `skm` to open the interactive menu. On supported terminals, the menu uses an alternate screen and restores your original terminal view on exit. The menu uses Russian for Russian locales and English for all others.

`skm` is shorthand for `skill-manager`. Run `skm --help` to see the available commands.

If either command name is already in use, the installer prompts for a replacement and saves your choices for future runs. To detect aliases or functions defined in your current PowerShell session, run `& .\install.ps1` from that session.

## Automatic updates

Install from a Git clone of `https://github.com/Shark-vil/skill-manager.git` to enable automatic updates. At startup, the manager checks GitHub's `master` branch and automatically applies fast-forward updates from a clean local `master` checkout. It then runs the new version with the same arguments. ZIP installations, modified or diverged checkouts, and offline launches continue with the local version. Updates keep your command names and skill registry.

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

The manager protects existing folders from being overwritten and blocks updates or removal when an installed skill has local edits. Back up those edits before replacing the installed copy. Install any required MCP servers and other dependencies separately.

Git updates use `git pull --ff-only` and require a clean cached checkout. Run one manager operation at a time.
