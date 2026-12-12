import os
from pathlib import Path
import subprocess
import sys
import tempfile

script = Path(__file__).with_name('skill_manager.py')
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    env = dict(os.environ, LOCALAPPDATA=str(root / 'data'), PYTHONIOENCODING='utf-8')
    source = root / 'source' / 'alpha'
    source.mkdir(parents=True)
    (source / 'SKILL.md').write_text('v1', encoding='utf-8')
    target = root / 'target'
    def run(*args, expected=0):
        result = subprocess.run([sys.executable, str(script), *map(str, args)], env=env, capture_output=True, text=True, encoding='utf-8')
        assert result.returncode == expected, (result.stdout, result.stderr)
        return result
    run('install', source.parent, '--target', target)
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v1'
    run('install', source.parent, '--target', target, expected=1)
    (source / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('update', 'alpha')
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v2'
    (target / 'alpha' / 'SKILL.md').write_text('edited', encoding='utf-8')
    run('remove', 'alpha', expected=1)
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'edited'
    (target / 'alpha' / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('remove', 'alpha')
    assert not (target / 'alpha').exists()
    inputs = f'1\n{source.parent}\n\n1\n{target}\n3\n5\n1\ny\n0\n'
    result = subprocess.run([sys.executable, str(script)], input=inputs, env=env, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert 'Установлен alpha' in result.stdout and 'Удалён alpha' in result.stdout
    assert not (target / 'alpha').exists()
print('OK')

