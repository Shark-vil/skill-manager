# Skill Manager

Skill Manager installs agent skills from Git repositories and local folders containing `SKILL.md` files. It tracks each installation's source, destination, and checksum in `%LOCALAPPDATA%\SkillManager\installed.json`. Git repositories are cached in `%LOCALAPPDATA%\SkillManager\repos`.

## Install on Windows

Install or refresh from PowerShell in one command:

```powershell
$project = Join-Path $env:LOCALAPPDATA 'SkillManager\app'; if (!(Test-Path -LiteralPath $project)) { git clone https://github.com/Shark-vil/skill-manager.git $project; if ($LASTEXITCODE) { throw 'Clone failed' } }; $installer = Join-Path $project 'installers\install.ps1'; if (!(Test-Path -LiteralPath $installer)) { $installer = Join-Path $project 'install.ps1' }; powershell -NoProfile -ExecutionPolicy Bypass -File $installer
```

You need Python 3 (with the `py` launcher) and Git. Run `installers\install.bat` from the project folder, or run the PowerShell installer directly:

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\install.ps1
```

The installer appends its command directory to your user PATH while preserving the existing entries. Open a new terminal and run `skm` to open the interactive menu. On supported terminals, the menu uses a separate screen with color highlighting and restores the original terminal view on exit. The menu uses Russian for Russian locales and English for all others.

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

Pass a Git clone URL over HTTPS, HTTP, SSH or Git, including `git@host:team/repo.git`. GitHub repository URLs can end in `.git`. A GitHub branch URL such as `https://github.com/arjun988/blender-skills/tree/main/.claude/skills` selects the branch and folder automatically. With a branch URL, `--subdir` selects a folder inside that location.

Skill folders are installed directly under the destination so agents can discover them. Use `skm list` to see where each skill came from. If multiple installations share a name, pass the full installation path from the list to `skm update` or `skm remove`.

In the menu, enter comma-separated skill numbers or use `0` or `all` to select every listed skill. Press Enter at the selection prompt to go back. Install and remove each ask for one confirmation for the full selection. An update asks once if any selected skill adds or changes executable files. Executable detection uses known extensions, file headers and Linux execute bits. The manager displays SHA-256 checksums for the executable files being reviewed.

Long skill lists in the separate terminal screen show one page at a time. Enter `q` for the previous page or `e` for the next. A skill keeps its number across pages.

Run `skm --desktop` to open the desktop menu on a computer with Tkinter and a graphical session. Use arrow keys or clicks to select a row, Enter or double-click to confirm, and Esc to go back. In lists that accept multiple skills, use Ctrl-click to select individual rows or Shift with the arrow keys to select a range. The terminal displays operation progress and details.

New installs keep the source directory layout. Updates preserve previously approved moves for files already installed at their approved locations. Menu item **6** clears the old placement decisions so later updates use the source layout.

Before installing over a skill, the manager lists the existing destinations that will be replaced in full and asks for confirmation. Back up any local edits you want to keep. Update and remove block operations on installed skills with local edits. Install any required MCP servers and other dependencies separately.

Git updates use `git pull --ff-only` and require a clean cached checkout. Run one manager operation at a time.

## Import skills from Codex plugins

Choose **7** in the menu or run `skm import-codex`. The manager reads the skill directories declared by plugin manifests in `~/.codex/plugins/cache` and skips occupied names in `~/.agents/skills`. Enter a plugin number to open its skill list. Enter skill numbers separated by commas or `all` to select all missing skills in that plugin. Press Enter on an empty prompt to go back.

Each import creates a directory symlink to the cached skill, including its supporting files. During import, the manager offers to remove all broken links into the cache in one step. If Codex removes an old plugin version, remove the broken links and import the skills again from the available version. Windows must allow your account to create symbolic links.
