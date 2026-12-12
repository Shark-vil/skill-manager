# Skill Manager

Install, update, and remove AI agent skills from Git repositories or local folders.

## Install

Requires Git and Python 3.9+. On Windows, install the Python `py` launcher too.

```powershell
git clone https://github.com/Shark-vil/skill-manager.git
cd skill-manager
.\installers\install.bat
```

On Linux:

```bash
git clone https://github.com/Shark-vil/skill-manager.git
cd skill-manager
bash installers/install.sh
```

Run `skm` in a new terminal. On Linux, use `~/.local/bin/skm` if it is outside your PATH.

## Use

- **↑/↓ or mouse** to move or pick, **Enter** to confirm, **Esc** to go back.
- **Space or click** marks skills, **0** marks all, and **Enter** continues. **Q/E** change pages.
- **Tab** switches between selection and typing numbers. In number mode, use comma-separated numbers or `all`.
- **7** imports skills from installed Codex plugins. `skm --help` lists CLI commands.

Sources can be local folders, Git clone URLs, or GitHub branch links such as `https://github.com/arjun988/blender-skills/tree/main/.claude/skills`. The default destination is `~/.agents/skills`. Use `--target` to change it.

Installing over existing skills asks before replacing their folders.
