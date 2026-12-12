import os
from pathlib import Path
import subprocess
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / 'skill_manager.py'
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    env = dict(os.environ, LOCALAPPDATA=str(root / 'data'), PYTHONIOENCODING='utf-8')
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
print('OK')

