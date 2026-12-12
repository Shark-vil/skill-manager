import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / 'skill_manager.py'
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    home = root / 'home'
    env = dict(os.environ, LOCALAPPDATA=str(root / 'data'), HOME=str(home), USERPROFILE=str(home),
               PYTHONIOENCODING='utf-8', SKILL_MANAGER_RESTARTED='1')
    source = root / 'source' / 'alpha'
    source.mkdir(parents=True)
    (source / 'SKILL.md').write_text('v1', encoding='utf-8')
    target = root / 'target'
    def run(*args, expected=0, answers=''):
        result = subprocess.run([sys.executable, str(script), *map(str, args)], input=answers, env=env, capture_output=True, text=True, encoding='utf-8')
        assert result.returncode == expected, (result.stdout, result.stderr)
        return result
    run('install', source.parent, '--target', target, expected=1)
    assert not (target / 'alpha').exists()
    (source / 'tool.py').write_text('print(1)', encoding='utf-8')
    run('install', source.parent, '--target', target, answers='y\nn\ny\n')
    assert (target / 'alpha' / 'scripts' / 'tool.py').is_file()
    assert (source / 'tool.py').is_file()
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v1'
    run('install', source.parent, '--target', target, expected=1)
    (source / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('update', 'alpha')
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v2'
    (source / 'tool.py').write_text('print(2)', encoding='utf-8')
    run('update', 'alpha', expected=1, answers='n\nn\n')
    installed_script = target / 'alpha' / 'scripts' / 'tool.py'
    assert installed_script.read_text() == 'print(1)'
    run('update', 'alpha', answers='n\ny\n')
    assert installed_script.read_text() == 'print(2)'
    (target / 'alpha' / 'SKILL.md').write_text('edited', encoding='utf-8')
    run('remove', 'alpha', expected=1)
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'edited'
    (target / 'alpha' / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('remove', 'alpha')
    assert not (target / 'alpha').exists()
    inputs = f'1\n{source.parent}\n\n1\n{target}\nn\ny\n3\n5\n1\ny\n6\n0\n'
    result = subprocess.run([sys.executable, str(script)], input=inputs, env=env, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert not (root / 'data' / 'SkillManager' / 'placements.json').exists()
    assert not (target / 'alpha').exists()

    plugin = home / '.codex' / 'plugins' / 'cache' / 'market' / 'example' / '1.0'
    manifest = plugin / '.codex-plugin' / 'plugin.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'skills': './skills/'}), encoding='utf-8')
    for folder in ('skills/alpha', 'skills/beta', 'skills/gamma', '.claude/skills/ignored'):
        skill = plugin / folder
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_text(folder, encoding='utf-8')
    destination = home / '.agents' / 'skills'
    (destination / 'alpha').mkdir(parents=True)
    compact = run('import-codex', answers='\n')
    assert 'example' in compact.stdout and 'gamma' not in compact.stdout
    assert not (destination / 'beta').is_symlink()
    expanded = run('import-codex', answers='1\n\n1\n1\ny\n')
    assert 'gamma' in expanded.stdout
    link = destination / 'beta'
    assert link.is_symlink()
    assert (link / 'SKILL.md').read_text(encoding='utf-8') == 'skills/beta'
    assert not (destination / 'gamma').exists()
    run('import-codex', answers='1\n0\ny\n')
    assert (destination / 'gamma').is_symlink()
    assert not (destination / 'ignored').exists()
    assert not (destination / 'alpha').is_symlink()
    (plugin / 'skills' / 'beta').rename(plugin / 'retired-beta')
    run(answers='n\n0\n')
    assert link.is_symlink()
    run(answers='y\n0\n')
    assert not link.is_symlink()
    assert (plugin / 'retired-beta' / 'SKILL.md').is_file()
print('OK')

