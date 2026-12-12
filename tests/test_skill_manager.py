import os
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch
from contextlib import nullcontext, redirect_stdout
from io import StringIO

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
    assert 'discover' in run('--help').stdout
    assert str(source) in run('discover', source.parent).stdout
    other = root / 'other'
    other.mkdir()
    (other / 'SKILL.md').touch()
    run('discover', source.parent, '--subdir', '../other', expected=1)
    run('install', source.parent, '--subdir', '../other', expected=1)
    run('install', source.parent, '--target', target, expected=1)
    assert not (target / 'alpha').exists()
    (source / 'tool.py').write_text('print(1)', encoding='utf-8')
    installed = run('install', source.parent, '--target', target, answers='y\n')
    assert installed.stdout.count('[y/N]') == 1
    assert 'SHA-256' in installed.stdout
    assert (target / 'alpha' / 'tool.py').is_file()
    assert (source / 'tool.py').is_file()
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v1'
    assert str(target / 'alpha') in run('list').stdout
    run('install', source.parent, '--target', target, expected=1)
    (source / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('update', 'alpha')
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'v2'
    (source / 'tool.py').write_text('print(2)', encoding='utf-8')
    run('update', 'alpha', expected=1, answers='n\n')
    installed_script = target / 'alpha' / 'tool.py'
    assert installed_script.read_text() == 'print(1)'
    run('update', 'alpha', answers='y\n')
    assert installed_script.read_text() == 'print(2)'
    assert '[y/N]' not in run('update', 'alpha').stdout
    (target / 'alpha' / 'SKILL.md').write_text('edited', encoding='utf-8')
    run('update', 'alpha', expected=1)
    run('remove', 'alpha', expected=1)
    assert (target / 'alpha' / 'SKILL.md').read_text() == 'edited'
    (target / 'alpha' / 'SKILL.md').write_text('v2', encoding='utf-8')
    run('remove', 'alpha')
    assert not (target / 'alpha').exists()

    beta = source.parent / 'beta'
    beta.mkdir()
    (beta / 'SKILL.md').write_text('v1', encoding='utf-8')
    (beta / 'tool.py').write_text('print(3)', encoding='utf-8')
    run('install', source.parent, '--target', target, expected=1, answers='n\n')
    assert not list(target.iterdir())
    browse = run(answers=f'2\n{source.parent}\n\n0\n')
    assert 'alpha' in browse.stdout and 'beta' in browse.stdout
    assert not list(target.iterdir())
    (target / 'alpha').mkdir()
    existing = target / 'alpha' / 'local.txt'
    existing.write_text('keep on cancellation', encoding='utf-8')
    refused = run('install', source.parent, '--target', target, expected=1, answers='n\n')
    assert str(existing.parent) in refused.stdout
    assert existing.is_file() and not (target / 'beta').exists()
    registry_temp = root / 'data' / 'SkillManager' / 'installed.tmp'
    registry_temp.mkdir()
    run('install', source.parent, '--target', target, expected=1, answers='y\n')
    registry_temp.rmdir()
    assert list(target.iterdir()) == [existing.parent]
    assert existing.read_text() == 'keep on cancellation'
    batch = run(answers=f'1\n{source.parent}\n\n99\n0\n{target}\ny\n3\n0\n')
    assert batch.stdout.count('[y/N]') == 1
    assert str(target / 'alpha') in batch.stdout and str(target / 'beta') in batch.stdout
    assert not existing.exists()
    assert (target / 'alpha' / 'tool.py').is_file()
    assert (target / 'beta' / 'SKILL.md').is_file()
    run('install', source.parent, '--names', 'alpha', '--target', target, answers='y\n')
    assert run('list').stdout.count(str(target / 'alpha')) == 1
    placements = root / 'data' / 'SkillManager' / 'placements.json'
    placements.write_text(json.dumps({json.dumps([str(source.parent), 'alpha', 'tool.py', 'scripts']): True}),
                          encoding='utf-8')
    (target / 'alpha' / 'scripts').mkdir()
    legacy_script = installed_script.rename(target / 'alpha' / 'scripts' / 'tool.py')
    registry = placements.with_name('installed.json')
    records = json.loads(registry.read_text(encoding='utf-8'))
    manager = runpy.run_path(str(script.parent / 'src' / 'skill_manager.py'))
    digest = manager['digest']
    choose_skills = manager['choose_skills']
    rows = [f'Skill {n:02}' for n in range(1, 96)]
    with patch.dict(choose_skills.__globals__, SCREEN_ACTIVE=True), \
            patch('shutil.get_terminal_size', return_value=os.terminal_size((80, 46))), \
            patch('builtins.input', side_effect=['e', 'e', 'q', '95']), redirect_stdout(StringIO()) as output:
        assert choose_skills(rows) == [94]
    assert output.getvalue().count('\x1b[H\x1b[2J') == 4
    assert 'Skill 01' in output.getvalue() and 'Skill 95' in output.getvalue()
    terminal_pick = manager['terminal_pick']
    keys = iter(['right', 'down', ' ', 2, 'enter'])
    with patch.dict(terminal_pick.__globals__, terminal_events=lambda: nullcontext(lambda: next(keys))), \
            patch('shutil.get_terminal_size', return_value=os.terminal_size((80, 10))), \
            redirect_stdout(StringIO()):
        assert terminal_pick(rows, multiple=True) == [8, 9]
    keys = iter(['tab', '9', '6', 'backspace', '5', ',', '2', 'enter', 'tab', 'down', 'enter'])
    with patch.dict(terminal_pick.__globals__, TEXT_SELECTION=False,
                    terminal_events=lambda: nullcontext(lambda: next(keys))), redirect_stdout(StringIO()):
        assert terminal_pick(rows, multiple=True) == [94, 1]
        assert terminal_pick(rows) == [1]
    keys = iter(['enter', 'у', 'right', ' ', 'enter', '0', 'esc'])
    with patch.dict(terminal_pick.__globals__, TEXT_SELECTION=False,
                    terminal_events=lambda: nullcontext(lambda: next(keys))), \
            patch('shutil.get_terminal_size', return_value=os.terminal_size((80, 10))), \
            redirect_stdout(StringIO()) as output:
        assert terminal_pick(rows, multiple=True) == [7]
        assert terminal_pick(rows, multiple=True) == []
    assert 'Marked: 95' in output.getvalue() or 'Отмечено: 95' in output.getvalue()
    keys = iter(['П', 'У', 'left', 'У', 'delete', 'Т', 'end', 'Ь', 'enter', 'esc'])
    with patch.dict(manager['prompt'].__globals__, KEYBOARD_ACTIVE=True,
                    terminal_events=lambda **kwargs: nullcontext(lambda: next(keys))), redirect_stdout(StringIO()):
        assert manager['prompt']('Path') == 'ПУТЬ'
        assert not manager['confirmed']('Replace [y/N]: ')
    keys = iter(['enter', 'right', 'y', 'enter'])
    with patch.dict(manager['confirmed'].__globals__, KEYBOARD_ACTIVE=True,
                    terminal_events=lambda: nullcontext(lambda: next(keys))), \
            patch('shutil.get_terminal_size', return_value=os.terminal_size((80, 10))), \
            redirect_stdout(StringIO()) as output:
        assert not manager['confirmed']('Replace [y/N]: ', rows)
        assert manager['confirmed']('Replace [y/N]: ', rows)
    assert 'Skill 01' in output.getvalue() and 'Skill 05' in output.getvalue()
    assert '2/32' in output.getvalue()
    grouped = [dict(record, source='repo', branch='', target=str(target / record['name']))
               for record in records]
    grouped.extend([dict(grouped[0], branch='dev'),
                    dict(grouped[0], target=str(root / 'elsewhere' / 'alpha'))])
    with patch.dict(manager['browse_installed'].__globals__, KEYBOARD_ACTIVE=True), \
            patch.dict(manager['browse_installed'].__globals__,
                       terminal_pick=Mock(side_effect=[[0], []]),
                       choose_skills=Mock()) as scope:
        manager['browse_installed'](grouped)
        assert len(scope['terminal_pick'].call_args_list[0].args[0]) == 3
        skill_rows = scope['choose_skills'].call_args.args[0]
        assert len(skill_rows) == len(records)
        assert all('repo' not in row and str(target) not in row for row in skill_rows)
    with patch.dict(manager['browse_installed'].__globals__, KEYBOARD_ACTIVE=True,
                    terminal_pick=Mock(return_value=[1]), choose_skills=Mock(return_value=[0])):
        assert manager['browse_installed'](grouped, browse=False) == [grouped[-2]]
    with patch.dict(manager['browse_installed'].__globals__, KEYBOARD_ACTIVE=True,
                    terminal_pick=Mock(side_effect=[[1], []]), choose_skills=Mock(return_value=[])):
        assert manager['browse_installed'](grouped, browse=False) == []
    next(record for record in records if record['name'] == 'alpha')['hash'] = digest(legacy_script.parent.parent)
    registry.write_text(json.dumps(records), encoding='utf-8')
    (source / 'tool.py').write_text('print(5)', encoding='utf-8')
    (beta / 'tool.py').write_text('print(4)', encoding='utf-8')
    cancelled = run(answers='4\n1\nall\nn\n0\n')
    assert cancelled.stdout.count('[y/N]') == 1
    assert (target / 'beta' / 'tool.py').read_text() == 'print(3)'
    assert legacy_script.read_text() == 'print(2)'
    registry_temp.mkdir()
    run('update', 'alpha', 'beta', expected=1, answers='y\n')
    registry_temp.rmdir()
    assert (target / 'beta' / 'tool.py').read_text() == 'print(3)'
    assert legacy_script.read_text() == 'print(2)'
    updated = run(answers='4\n1\nall\ny\n0\n')
    assert updated.stdout.count('[y/N]') == 1
    assert updated.stdout.count('SHA-256') == 2
    assert (target / 'beta' / 'tool.py').read_text() == 'print(4)'
    assert legacy_script.read_text() == 'print(5)'
    registry_temp.mkdir()
    run('remove', 'alpha', 'beta', expected=1)
    registry_temp.rmdir()
    assert (target / 'alpha').is_dir() and (target / 'beta').is_dir()
    run(answers='5\n1\nall\nn\n0\n')
    assert (target / 'alpha').is_dir() and (target / 'beta').is_dir()
    run(answers='5\n1\nall\ny\n6\n0\n')
    assert not list(target.iterdir())
    assert not placements.exists()

    plugin = home / '.codex' / 'plugins' / 'cache' / 'market' / 'example' / '1.0'
    manifest = plugin / '.codex-plugin' / 'plugin.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'skills': './skills/'}), encoding='utf-8')
    for folder in ('skills/alpha', 'skills/beta', 'skills/gamma', '.claude/skills/ignored'):
        skill = plugin / folder
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_text(folder, encoding='utf-8')
    invalid = plugin.parents[1] / 'invalid' / '1.0' / '.codex-plugin' / 'plugin.json'
    invalid.parent.mkdir(parents=True)
    invalid.write_text('{broken', encoding='utf-8')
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
    run(answers='7\n99\n1\nall\ny\n0\n')
    assert (destination / 'gamma').is_symlink()
    assert not (destination / 'ignored').exists()
    assert not (destination / 'alpha').is_symlink()
    listing = run('list').stdout
    assert str(destination / 'beta') in listing and str(destination / 'gamma') in listing
    assert 'Codex | ' in listing
    viewed = run(answers='3\n1\n\n0\n').stdout
    assert 'beta' in viewed and 'gamma' in viewed
    registry_before = registry.read_text(encoding='utf-8')
    registry_temp.mkdir()
    run('remove', destination / 'beta', expected=1)
    registry_temp.rmdir()
    assert link.is_symlink()
    assert (plugin / 'skills' / 'beta' / 'SKILL.md').read_text(encoding='utf-8') == 'skills/beta'
    run('update', destination / 'beta', expected=1)
    run(answers='5\n1\n1\ny\n0\n')
    assert not os.path.lexists(link)
    assert (plugin / 'skills' / 'beta' / 'SKILL.md').read_text(encoding='utf-8') == 'skills/beta'
    assert registry.read_text(encoding='utf-8') == registry_before
    run('import-codex', answers='1\nall\ny\n')
    assert link.is_symlink()
    (plugin / 'skills' / 'beta').rename(plugin / 'retired-beta')
    (plugin / 'skills' / 'gamma').rename(plugin / 'retired-gamma')
    assert str(destination / 'beta') not in run('list').stdout
    assert '[y/N]' not in run(answers='0\n').stdout
    assert '[y/N]' in run('import-codex', answers='n\n').stdout
    assert link.is_symlink()
    assert run(answers='7\ny\n1\n\n\n0\n').stdout.count('[y/N]') == 1
    assert not link.is_symlink()
    assert not (destination / 'gamma').is_symlink()
    assert (plugin / 'retired-beta' / 'SKILL.md').is_file()

    remote = root / 'upstream'
    remote.mkdir()
    def git(*args):
        subprocess.run(['git', '-C', str(remote), '-c', 'user.name=Skill Manager Test',
                        '-c', 'user.email=test@example.com', *args], env=env, check=True, capture_output=True)

    git('init', '-b', 'master')
    remote_skill = remote / 'skills' / 'remote-skill'
    remote_skill.mkdir(parents=True)
    remote_doc = remote_skill / 'SKILL.md'
    remote_doc.write_text('v1', encoding='utf-8')
    git('add', '.')
    git('commit', '-m', 'Initial skill')
    url = 'https://github.com/example/skills'
    app_url = 'https://github.com/Shark-vil/skill-manager.git'
    env.update(GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_0=f'url.{remote.as_uri()}.insteadOf',
               GIT_CONFIG_VALUE_0=url, GIT_CONFIG_KEY_1=f'url.{remote.as_uri()}.insteadOf',
               GIT_CONFIG_VALUE_1=app_url)
    checkout = root / 'checkout'
    git('clone', app_url, str(checkout))
    assert 'remote-skill' in run('discover', url, '--subdir', 'skills').stdout
    run('install', url, '--subdir', 'skills', '--names', 'remote-skill', '--target', target, answers='y\n')
    remote_doc.write_text('v2', encoding='utf-8')
    git('commit', '-am', 'Update skill')
    run('update', 'remote-skill')
    assert (target / 'remote-skill' / 'SKILL.md').read_text() == 'v2'
    run('remove', 'remote-skill')
    assert not list(target.iterdir())
    manager = script.parent / 'src' / 'skill_manager.py'
    result = subprocess.run(
        [sys.executable, '-c',
         'import runpy, sys; from pathlib import Path; print(runpy.run_path(sys.argv[1])["update_manager"](Path(sys.argv[2])))',
         str(manager), str(checkout)],
        env=env, check=True, capture_output=True, text=True,
    )
    assert result.stdout.strip() == 'True', result
    assert (checkout / 'skills' / 'remote-skill' / 'SKILL.md').read_text() == 'v2'
    git('switch', '-c', 'team/skills')
    remote_doc.write_text('branch v1', encoding='utf-8')
    git('commit', '-am', 'Start the skills branch')
    tree = url + '/tree/team/skills/skills'
    assert 'remote-skill' in run('discover', tree).stdout
    run(answers=f'1\n{tree}\n0\n{target}\ny\n0\n')
    assert (target / 'remote-skill' / 'SKILL.md').read_text() == 'branch v1'
    remote_doc.write_text('branch v2', encoding='utf-8')
    git('commit', '-am', 'Update the skills branch')
    run('update', 'remote-skill')
    assert (target / 'remote-skill' / 'SKILL.md').read_text() == 'branch v2'
    custom = 'https://git.example.test/team/skills.git'
    env.update(GIT_CONFIG_COUNT='3', GIT_CONFIG_KEY_2=f'url.{remote.as_uri()}.insteadOf',
               GIT_CONFIG_VALUE_2=custom)
    assert 'remote-skill' in run('discover', custom).stdout
print('OK')

