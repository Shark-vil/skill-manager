import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

HOME = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'SkillManager'
REGISTRY = HOME / 'installed.json'
CACHE = HOME / 'repos'
PLACEMENTS = HOME / 'placements.json'
FILE_GROUPS = {
    'scripts': '.py .pyw .sh .bash .zsh .fish .js .mjs .cjs .ts .ps1 .psm1 .cmd .bat .vbs .rb .pl .php .lua .exe .com .msi .dll .so .dylib .jar .appimage .scr .lnk .desktop'.split(),
    'references': '.md .rst .txt'.split(),
    'assets': '.png .jpg .jpeg .svg .gif .webp .docx .xlsx .pptx .csv'.split(),
}
DEFAULT_TARGET = Path.home() / '.agents' / 'skills'
CODEX_CACHE = Path.home() / '.codex' / 'plugins' / 'cache'
UPDATE_URL = 'https://github.com/Shark-vil/skill-manager.git'
UPDATE_REF = 'refs/skill-manager/upstream'
LANGUAGE = (locale.getlocale()[0] or '').lower()


def tr(ru, en):
    return ru if LANGUAGE.startswith('ru') else en


def update_manager(project):
    if not (project / '.git').exists():
        return False

    def git(*args):
        return subprocess.run(
            ['git', '-C', str(project), *args], check=True, capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=10,
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
        ).stdout.strip()

    try:
        origin = git('config', '--get', 'remote.origin.url').lower().removesuffix('.git')
        if origin not in (UPDATE_URL.lower().removesuffix('.git'), 'git@github.com:shark-vil/skill-manager'):
            return False
        if git('branch', '--show-current') != 'master' or git('status', '--porcelain'):
            return False
        current = git('rev-parse', 'HEAD')
        git('fetch', '--no-tags', UPDATE_URL, f'+refs/heads/master:{UPDATE_REF}')
        latest = git('rev-parse', UPDATE_REF)
        if current == latest:
            return False
        git('merge-base', '--is-ancestor', current, latest)
        if git('status', '--porcelain') or git('rev-parse', 'HEAD') != current:
            return False
        git('-c', 'merge.autostash=false', 'merge', '--ff-only', latest)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


SCREEN_ACTIVE = False
KEYBOARD_ACTIVE = False
TEXT_SELECTION = False


@contextmanager
def terminal_events():
    if os.name == 'nt':
        import ctypes as c
        import msvcrt
        from ctypes import wintypes as w

        class Key(c.Structure):
            _fields_ = [('down', w.BOOL), ('repeat', w.WORD), ('code', w.WORD),
                        ('scan', w.WORD), ('char', c.c_wchar), ('modifiers', w.DWORD)]

        class Mouse(c.Structure):
            _fields_ = [('x', c.c_short), ('y', c.c_short), ('buttons', w.DWORD),
                        ('modifiers', w.DWORD), ('flags', w.DWORD)]

        class Event(c.Union):
            _fields_ = [('key', Key), ('mouse', Mouse)]

        class Record(c.Structure):
            _fields_ = [('kind', w.WORD), ('event', Event)]

        console = c.WinDLL('kernel32', use_last_error=True)
        handle = w.HANDLE(msvcrt.get_osfhandle(sys.stdin.fileno()))
        mode = w.DWORD()
        if not console.GetConsoleMode(handle, c.byref(mode)):
            raise OSError(c.get_last_error(), 'GetConsoleMode')
        # Keep Ctrl+C, enable mouse events and disable Quick Edit and line input.
        if not console.SetConsoleMode(handle, (mode.value | 0x98) & ~0x246):
            raise OSError(c.get_last_error(), 'SetConsoleMode')

        def read():
            record, received = Record(), w.DWORD()
            keys = {8: 'backspace', 9: 'tab', 13: 'enter', 27: 'esc',
                    33: 'pageup', 34: 'pagedown', 38: 'up', 40: 'down'}
            while True:
                if not console.ReadConsoleInputW(handle, c.byref(record), 1, c.byref(received)):
                    raise OSError(c.get_last_error(), 'ReadConsoleInputW')
                if record.kind == 1 and record.event.key.down:
                    key = record.event.key
                    return keys.get(key.code, key.char.lower())
                if record.kind == 2:
                    mouse = record.event.mouse
                    if mouse.flags == 0 and mouse.buttons & 1:
                        return mouse.y
                    if mouse.flags == 4:
                        return 'up' if mouse.buttons & 0x80000000 == 0 else 'down'

        restore = lambda: console.SetConsoleMode(handle, mode.value)
    else:
        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        mode = termios.tcgetattr(fd)
        tty.setcbreak(fd)

        def read():
            char = os.read(fd, 1)
            if not char:
                raise EOFError
            if char != b'\x1b':
                keys = {b'\r': 'enter', b'\n': 'enter', b'\t': 'tab',
                        b'\x7f': 'backspace', b'\x08': 'backspace'}
                return keys.get(char, char.decode('ascii', errors='ignore').lower())
            sequence = b''
            while len(sequence) < 32 and select.select([fd], [], [], 0.04)[0]:
                part = os.read(fd, 1)
                if not part:
                    break
                sequence += part
                if re.fullmatch(rb'\[[<\d;]*[A-Za-z~]|O[A-Za-z]', sequence):
                    break
            mouse = re.fullmatch(rb'\[<(0|64|65);\d+;(\d+)M', sequence)
            if mouse:
                button, y = mouse.groups()
                return {b'64': 'up', b'65': 'down'}.get(button, int(y) - 1)
            return {b'': 'esc', b'[A': 'up', b'OA': 'up', b'[B': 'down', b'OB': 'down',
                    b'[5~': 'pageup', b'[6~': 'pagedown'}.get(sequence)

        restore = lambda: termios.tcsetattr(fd, termios.TCSANOW, mode)

    try:
        print('\033[?1000h\033[?1006h', end='', flush=True)
        yield read
    finally:
        try:
            print('\033[?1006l\033[?1000l', end='', flush=True)
        finally:
            restore()


def skill_indexes(text, count):
    if text in ('0', 'all'):
        return list(range(count))
    indexes = list(dict.fromkeys(int(n.strip()) - 1 for n in text.split(',')))
    if any(not 0 <= i < count for i in indexes):
        raise ValueError
    return indexes


def terminal_pick(rows, multiple=False, browse=False, zero_exits=False, notice=''):
    global TEXT_SELECTION
    cursor = 0
    selected = set()
    text = ''
    invalid = False
    rows = [re.sub(r'\033\[[\d;]*m', '', row).replace('\n', '  ').strip() for row in rows]
    with terminal_events() as read:
        while True:
            width, height = shutil.get_terminal_size()
            page_size = max(1, height - 3 - bool(notice))
            start = cursor // page_size * page_size
            print('\033[H\033[2J', end='')
            for index in range(start, min(start + page_size, len(rows))):
                mark = ('[x] ' if index in selected else '[ ] ') if multiple else ''
                line = '  ' + mark + rows[index]
                print(styled(line[:max(1, width - 1)], '7') if index == cursor else line[:max(1, width - 1)])
            print(styled(tr('↑/↓ · q/e — страницы · Enter — выбор · Esc — назад · Tab — режим',
                            '↑/↓ · q/e pages · Enter select · Esc back · Tab switch mode'), '96'))
            if TEXT_SELECTION:
                error = tr('Неверный номер. ', 'Invalid number. ') if invalid else ''
                label = tr('Номера (0/all — все): ', 'Numbers (0/all for all): ') if multiple else tr('Номер: ', 'Number: ')
                print(error + label + text)
            elif multiple:
                print(tr('Пробел — отметить, 0 — выбрать все', 'Space to mark, 0 to select all'))
            if notice:
                print(styled(notice.replace('\n', ' ')[:max(1, width - 1)], '93'))
            event = read()
            if event == 'tab':
                TEXT_SELECTION = not TEXT_SELECTION
                text = ''
                invalid = False
                continue
            if event == 'esc' or (event == 'enter' and browse):
                return []
            if TEXT_SELECTION and event not in ('up', 'down', 'q', 'e', 'pageup', 'pagedown'):
                if event == 'backspace':
                    text = text[:-1]
                elif event == 'enter':
                    if not text.strip():
                        return []
                    try:
                        if zero_exits and text.strip() == '0':
                            return [len(rows) - 1]
                        if not multiple and any(char not in '1234567890' for char in text.strip()):
                            raise ValueError
                        indexes = skill_indexes(text.strip(), len(rows))
                        if not multiple and text.strip() == '0':
                            raise ValueError
                        return indexes
                    except ValueError:
                        text = ''
                        invalid = True
                elif isinstance(event, str) and len(event) == 1 and event in '0123456789, all':
                    text += event
                    invalid = False
                continue
            if event == 'enter':
                return sorted(selected) if selected else [cursor]
            if multiple and event in ('0', 'a'):
                return list(range(len(rows)))
            if isinstance(event, int) and 0 <= event < min(page_size, len(rows) - start):
                cursor = start + event
                if not multiple and not browse:
                    return [cursor]
                if multiple:
                    selected.symmetric_difference_update([cursor])
            elif multiple and event == ' ':
                selected.symmetric_difference_update([cursor])
            elif event in ('up', 'down', 'q', 'e', 'pageup', 'pagedown'):
                offset = {'up': -1, 'down': 1, 'q': -page_size, 'e': page_size,
                          'pageup': -page_size, 'pagedown': page_size}[event]
                cursor = min(max(0, cursor + offset), len(rows) - 1)


@contextmanager
def alternate_screen():
    active = sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get('TERM') != 'dumb'
    restore = None
    if active and os.name == 'nt':
        import ctypes
        import msvcrt

        kernel = ctypes.WinDLL('kernel32')
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
        mode = ctypes.c_uint()
        active = bool(kernel.GetConsoleMode(handle, ctypes.byref(mode))
                      and kernel.SetConsoleMode(handle, mode.value | 4))
        if active:
            restore = lambda: kernel.SetConsoleMode(handle, mode.value)
    if active:
        print('\033[?1049h\033[H\033[2J', end='', flush=True)
    try:
        yield active
    finally:
        if active:
            try:
                print('\033[0m\033[?1049l', end='', flush=True)
            finally:
                if restore:
                    restore()


def styled(message, color):
    if SCREEN_ACTIVE:
        return f'\033[{color}m{message}\033[0m'
    return message


def prompt(message):
    return input(styled(message, '96'))


def load():
    if not REGISTRY.exists():
        return []
    data = json.loads(REGISTRY.read_text(encoding='utf-8'))
    if not isinstance(data, list):
        raise ValueError(tr('Некорректный реестр установок', 'Invalid installation registry'))
    return data


def save(data):
    HOME.mkdir(parents=True, exist_ok=True)
    temp = REGISTRY.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, REGISTRY)


def digest(path):
    h = hashlib.sha256()
    for item in sorted(path.rglob('*')):
        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
            raise ValueError(tr(f'Ссылки внутри скилла не поддерживаются: {item}', f'Symlinks inside skills are unsupported: {item}'))
        if item.is_file():
            h.update(item.relative_to(path).as_posix().encode())
            h.update(b'\0')
            h.update(item.read_bytes())
    return h.hexdigest()


def scan(folder):
    folder = folder.resolve()
    if not folder.is_dir():
        raise ValueError(tr(f'Папка не найдена: {folder}', f'Folder not found: {folder}'))
    if (folder / 'SKILL.md').is_file():
        return [folder]
    return sorted(p.parent for p in folder.rglob('SKILL.md') if '.git' not in p.parts)


def is_git_url(source):
    return bool(re.match(r'^(?:(?:https?|ssh|git)://|(?:[\w.-]+@)?[\w.-]{2,}:[^:]|[\w.-]+@[\w.-]:[^:])', source, re.I))


def git_source(url):
    parsed = urlparse(url)
    parts = parsed.path.strip('/').split('/')
    if parsed.scheme in ('http', 'https') and parsed.hostname == 'github.com' and len(parts) >= 4 and parts[2] == 'tree':
        repo = parsed._replace(path='/' + '/'.join(parts[:2]), query='', fragment='').geturl()
        tree = unquote('/'.join(parts[3:]))
        output = subprocess.run(['git', 'ls-remote', '--heads', '--', repo], check=True,
                                capture_output=True, text=True, encoding='utf-8').stdout
        branches = [line.split('\trefs/heads/', 1)[1] for line in output.splitlines() if '\trefs/heads/' in line]
        branch = max((name for name in branches if tree == name or tree.startswith(name + '/')), key=len, default=None)
        if branch is None:
            raise ValueError(tr(f'Не найдена ветка для {url}', f'No matching branch for {url}'))
        return repo, branch, tree[len(branch):].lstrip('/')
    return url, None, ''


def fetch(url, refresh=False, branch=None):
    key = url.rstrip('/')
    if branch:
        key += '\0' + branch
    path = CACHE / hashlib.sha256(key.encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        options = ['--branch', branch] if branch else []
        subprocess.run(['git', 'clone', *options, '--', url, str(path)], check=True)
    elif refresh:
        if subprocess.run(['git', '-C', str(path), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout.strip():
            raise ValueError(tr(f'В кэше есть локальные изменения: {path}', f'Cached repository has local changes: {path}'))
        subprocess.run(['git', '-C', str(path), 'pull', '--ff-only'], check=True)
    return path


def source_skills(source, subdir, branch=None, tree=''):
    root = fetch(source, branch=branch) if is_git_url(source) else Path(source).expanduser().resolve()
    root = root.resolve()
    base = (root / tree).resolve()
    folder = (base / subdir).resolve()
    if not base.is_relative_to(root) or not folder.is_relative_to(base):
        raise ValueError(tr('Подпапка должна находиться внутри источника', 'Subfolder must be inside the source'))
    return root, scan(folder)


def executables(folder):
    files = {}
    for file in sorted(folder.rglob('*')):
        if not file.is_file():
            continue
        with file.open('rb') as stream:
            header = stream.read(4)
        if (file.suffix.lower() in FILE_GROUPS['scripts']
                or header.startswith((b'#!', b'MZ', b'\x7fELF'))
                or (os.name != 'nt' and file.stat().st_mode & 0o111)):
            files[file.relative_to(folder)] = hashlib.sha256(file.read_bytes()).hexdigest()
    return files


def confirmed(message):
    try:
        return prompt(message).strip().lower() in ('y', 'yes', 'д', 'да')
    except EOFError:
        return False


def row_prompt(rows, message):
    size = shutil.get_terminal_size()
    pages = [[]]
    used = 0
    for row in rows:
        plain = re.sub(r'\033\[[\d;]*m', '', row)
        height = sum(max(1, (len(line) + size.columns - 1) // size.columns) for line in plain.splitlines())
        if SCREEN_ACTIVE and pages[-1] and used + height > max(1, size.lines - 6):
            pages.append([])
            used = 0
        pages[-1].append(row)
        used += height
    page = 0
    while True:
        if len(pages) > 1:
            print('\033[H\033[2J', end='')
        for row in pages[page]:
            print(row)
        if len(pages) > 1:
            print(tr(f'  Страница {page + 1}/{len(pages)}  |  q — предыдущая, e — следующая',
                     f'  Page {page + 1}/{len(pages)}  |  q for previous, e for next'))
        while True:
            picked = prompt(message).strip().lower()
            if len(pages) > 1 and picked in ('q', 'e'):
                page = (page + (1 if picked == 'e' else -1)) % len(pages)
                break
            yield picked


def choose_skills(rows, browse=False):
    if KEYBOARD_ACTIVE:
        return terminal_pick(rows, multiple=not browse, browse=browse)
    message = tr('\n  Номера через запятую, 0 или all — все, Enter — назад: ',
                 '\n  Comma-separated numbers, 0 or all for all, Enter to go back: ')
    if browse:
        if SCREEN_ACTIVE:
            next(row_prompt(rows, tr('\n  Enter — назад: ', '\n  Enter to go back: ')))
        else:
            print('\n'.join(rows))
        return []
    for picked in row_prompt(rows, message):
        if not picked:
            return []
        try:
            return skill_indexes(picked, len(rows))
        except ValueError:
            print(styled(tr('  Неверный номер скилла.', '  Invalid skill number.'), '93'))


def broken_codex_link(path):
    return (path.is_symlink() and not path.exists()
            and path.resolve().is_relative_to(CODEX_CACHE.resolve()))


def check_codex_links():
    if not DEFAULT_TARGET.is_dir():
        return
    links = [path for path in sorted(DEFAULT_TARGET.iterdir()) if broken_codex_link(path)]
    if not links:
        return
    print(styled(tr('Битые ссылки на скиллы Codex:', 'Broken Codex skill links:'), '93'))
    for path in links:
        print(f'  {path.name}')
    if confirmed(tr('Удалить эти ссылки? [y/N]: ', 'Remove these links? [y/N]: ')):
        for path in links:
            if broken_codex_link(path):
                path.unlink()


def import_codex():
    check_codex_links()
    cache = CODEX_CACHE.resolve()
    target = DEFAULT_TARGET.resolve()
    plugins = []
    for manifest in sorted(cache.glob('*/*/*/.codex-plugin/plugin.json')):
        root = manifest.parent.parent.resolve()
        if not root.is_relative_to(cache) or not manifest.resolve().is_relative_to(root):
            continue
        try:
            plugin = json.loads(manifest.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError) as error:
            print(f'{manifest}: {error}', file=sys.stderr)
            continue
        if not isinstance(plugin, dict):
            continue
        folders = plugin.get('skills', [])
        if isinstance(folders, str):
            folders = [folders]
        if not isinstance(folders, list):
            continue
        skills = set()
        for folder in folders:
            if not isinstance(folder, str) or not folder:
                continue
            relative = Path(folder)
            source = (root / relative).resolve()
            if relative.anchor or '..' in relative.parts or not source.is_relative_to(root) or not source.is_dir():
                continue
            for skill in scan(source):
                destination = target / skill.name
                if (skill.resolve().is_relative_to(source) and not target.is_relative_to(skill.resolve())
                        and not os.path.lexists(destination)):
                    skills.add(skill)
        if skills:
            plugins.append((root, sorted(skills)))
    if not plugins:
        print(tr('Новых скиллов Codex нет.', 'No new Codex skills found.'))
        return
    while True:
        print(styled(tr('\n  Импорт из плагинов Codex', '\n  Import from Codex plugins'), '1;96'))
        rows = [f'  {styled(f"{index:3}", "96")}  {root.parent.name}  {root.name}  ({len(skills)})'
                for index, (root, skills) in enumerate(plugins, 1)]
        if KEYBOARD_ACTIVE:
            indexes = terminal_pick(rows)
            picked = str(indexes[0] + 1) if indexes else ''
        else:
            picked = next(row_prompt(rows, tr('\n  Номер плагина (Enter — назад): ',
                                              '\n  Plugin number (Enter to go back): ')))
        if not picked:
            return
        try:
            number = int(picked)
        except ValueError:
            number = 0
        if not 1 <= number <= len(plugins):
            print(styled(tr('  Неверный номер плагина.', '  Invalid plugin number.'), '93'))
            continue
        root, skills = plugins[number - 1]
        print(styled(f'\n  {root.parent.name}  {root.name}', '1;96'))
        rows = [f'  {styled(f"{index:3}", "96")}  {skill.name}' for index, skill in enumerate(skills, 1)]
        indexes = choose_skills(rows)
        if indexes:
            break
    selected = [skills[i] for i in indexes]
    if len({target / skill.name for skill in selected}) != len(selected):
        raise ValueError(tr('Выберите один вариант для каждого имени скилла.', 'Select one candidate per skill name.'))
    if not confirmed(tr(f'Создать ссылки ({len(selected)}) в {target}? [y/N]: ',
                        f'Create links ({len(selected)}) in {target}? [y/N]: ')):
        return
    for skill in selected:
        if not (skill / 'SKILL.md').is_file() or os.path.lexists(target / skill.name):
            raise ValueError(tr('Источник или назначение изменились', 'Source or destination changed') + f': {skill}')
    target.mkdir(parents=True, exist_ok=True)
    for skill in selected:
        destination = target / skill.name
        destination.symlink_to(skill, target_is_directory=True)
        print(styled(f'{destination} -> {skill}', '92'))


def apply_saved_placements(staged, previous, source, relative, decisions):
    scripts = executables(staged)
    for file in sorted(staged.rglob('*')):
        if not file.is_file():
            continue
        path = file.relative_to(staged)
        if len(path.parts) == 1 and file.stem.upper() in ('SKILL', 'README', 'LICENSE', 'CHANGELOG', 'NOTICE'):
            continue
        group = 'scripts' if path in scripts else next(
            (name for name, extensions in FILE_GROUPS.items() if file.suffix.lower() in extensions), None)
        if not group or path.parts[0] == group:
            continue
        tail = path.parts[1:] if path.parts[0] in FILE_GROUPS else path.parts
        suggested = Path(group).joinpath(*tail)
        destination = staged / suggested
        if (not (previous / suggested).is_file()
                or destination.exists() or any(parent.is_file() for parent in destination.parents)):
            continue
        key = json.dumps([source, relative, path.as_posix(), group])
        if decisions.get(key) is True:
            destination.parent.mkdir(parents=True, exist_ok=True)
            file.rename(destination)


def show_executables(name, scripts, previous):
    changed = {path: checksum for path, checksum in scripts.items() if previous.get(path) != checksum}
    for path, checksum in changed.items():
        print(tr('Исполняемый файл', 'Executable file') + f': {str(Path(name) / path)!r}  SHA-256 {checksum}')
    return bool(changed)


def verify_staged(staged, checksum, scripts):
    if digest(staged) != checksum or executables(staged) != scripts:
        raise ValueError(tr('Проверенная копия изменилась.', 'The reviewed copy changed.'))


def install(args):
    source, branch, tree = git_source(args.source)
    root, skills = source_skills(source, args.subdir, branch, tree)
    if args.names:
        requested = set(args.names)
        skills = [s for s in skills if s.name in requested]
        missing = requested - {s.name for s in skills}
        if missing:
            raise ValueError(tr('Навыки не найдены: ', 'Skills not found: ') + ', '.join(sorted(missing)))
    return install_skills(source, root, skills, args.target, branch)


def install_skills(source, root, skills, target, branch=None):
    remote = is_git_url(source)
    if not skills:
        raise ValueError(tr('SKILL.md не найден', 'SKILL.md not found'))
    target = Path(target).expanduser().resolve()
    destinations = {target / skill.name for skill in skills}
    if len(destinations) != len(skills):
        raise ValueError(tr('Найдены навыки с одинаковыми именами. Выберите более узкую папку.', 'Duplicate skill names found. Select a narrower folder.'))
    records = load()
    occupied = {}
    for skill in skills:
        destination = target / skill.name
        if os.path.lexists(destination):
            if not (destination.is_symlink() or destination.is_dir()):
                raise ValueError(tr(f'На месте скилла уже есть файл: {destination}',
                                    f'A file occupies the skill destination: {destination}'))
            occupied[destination] = destination.lstat()
        source_path = skill.resolve()
        if target.is_relative_to(source_path) or any(source_path.is_relative_to(path) for path in destinations):
            raise ValueError(tr('Источник и назначение пересекаются', 'Source and destination overlap'))
        digest(skill)
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.skill-manager-', dir=target) as temp:
        staged_root = Path(temp)
        reviewed = {}
        for skill in skills:
            staged = staged_root / skill.name
            shutil.copytree(skill, staged, symlinks=True, ignore=shutil.ignore_patterns('.git'))
            checksum = digest(staged)
            scripts = executables(staged)
            reviewed[staged] = (checksum, scripts)
            show_executables(skill.name, scripts, {})
        print(', '.join(skill.name for skill in skills))
        if occupied:
            print(styled(tr('Будут полностью заменены:', 'Will be replaced in full:'), '93'))
            for destination in occupied:
                print(f'  {destination}')
            question = tr(f'Установить в {target} с заменой? [y/N]: ', f'Install in {target} and replace these skills? [y/N]: ')
        else:
            question = tr(f'Установить в {target}? [y/N]: ', f'Install in {target}? [y/N]: ')
        if not confirmed(question):
            return False
        for staged, (checksum, scripts) in reviewed.items():
            verify_staged(staged, checksum, scripts)
            destination = target / staged.name
            exists = os.path.lexists(destination)
            if exists != (destination in occupied) or (exists and not os.path.samestat(destination.lstat(), occupied[destination])):
                raise ValueError(tr(f'Назначение изменилось: {destination}', f'Destination changed: {destination}'))
        backups = Path(tempfile.mkdtemp(prefix='.skill-manager-backup-', dir=target)) if occupied else None
        replaced = []
        installed = []
        try:
            for skill in skills:
                staged = staged_root / skill.name
                destination = target / skill.name
                if destination in occupied:
                    backup = backups / skill.name
                    destination.rename(backup)
                    replaced.append((backup, destination))
                staged.rename(destination)
                installed.append((destination, staged))
            records = [record for record in records if Path(record['target']) not in destinations]
            for skill in skills:
                records.append({'name': skill.name, 'source': source if remote else str(root), 'remote': remote,
                                **({'branch': branch} if branch else {}),
                                'relative': skill.relative_to(root).as_posix(), 'target': str(target / skill.name),
                                'hash': reviewed[staged_root / skill.name][0]})
            save(records)
        except BaseException:
            try:
                for destination, staged in reversed(installed):
                    destination.rename(staged)
                for backup, destination in reversed(replaced):
                    backup.rename(destination)
            finally:
                if backups and any(backups.iterdir()):
                    print(tr(f'Резервные копии сохранены в {backups}', f'Backups retained in {backups}'), file=sys.stderr)
                elif backups:
                    backups.rmdir()
            raise
        if backups:
            try:
                shutil.rmtree(backups)
            except OSError as error:
                print(tr(f'Не удалось удалить резервные копии из {backups}: {error}',
                         f'Could not remove backups from {backups}: {error}'), file=sys.stderr)
        for destination, _ in installed:
            print(styled(tr(f'Установлен {destination.name}: {destination}', f'Installed {destination.name}: {destination}'), '92'))


def select(records, names):
    result = []
    for name in names:
        matches = [r for r in records if r['name'] == name or r['target'] == str(Path(name).expanduser().resolve())]
        if len(matches) != 1:
            raise ValueError(tr(f'Укажите точный путь к установке, если имя неоднозначно или не найдено: {name}', f'Use the exact installation path if the name is ambiguous or missing: {name}'))
        if matches[0] not in result:
            result.append(matches[0])
    return result


def checked_target(record):
    path = Path(record['target'])
    if path.is_symlink() or not path.is_dir() or digest(path) != record['hash']:
        raise ValueError(tr(f'Установка отсутствует или изменена, операция отменена: {path}', f'Installation missing or modified, operation cancelled: {path}'))
    return path


def update(args):
    records = load()
    selected = select(records, args.names)
    for record in selected:
        checked_target(record)
    decisions = json.loads(PLACEMENTS.read_text(encoding='utf-8')) if PLACEMENTS.exists() else {}
    if not isinstance(decisions, dict):
        raise ValueError(tr('Некорректный файл решений о переносе', 'Invalid file placement decisions'))
    roots = {}
    pending = []
    review_required = False
    with ExitStack() as stack:
        for record in selected:
            source = record['source']
            branch = record.get('branch')
            key = (source, branch)
            if key not in roots:
                roots[key] = fetch(source, refresh=True, branch=branch) if record['remote'] else Path(source)
            source_path = (roots[key] / record['relative']).resolve()
            if not source_path.is_relative_to(roots[key].resolve()) or not (source_path / 'SKILL.md').is_file():
                raise ValueError(tr(f'Источник скилла не найден: {source_path}', f'Skill source not found: {source_path}'))
            target = Path(record['target'])
            if target.is_relative_to(source_path) or source_path.is_relative_to(target):
                raise ValueError(tr('Источник и назначение пересекаются', 'Source and destination overlap'))
            digest(source_path)
            temp = stack.enter_context(tempfile.TemporaryDirectory(prefix='.skill-manager-', dir=target.parent))
            staged = Path(temp) / 'new'
            shutil.copytree(source_path, staged, symlinks=True, ignore=shutil.ignore_patterns('.git'))
            digest(staged)
            if decisions:
                apply_saved_placements(staged, target, source, record['relative'], decisions)
            new_hash = digest(staged)
            scripts = executables(staged)
            previous = executables(checked_target(record))
            if new_hash == record['hash'] and scripts == previous:
                print(tr(f'{record["name"]}: уже актуален', f'{record["name"]}: already up to date'))
                continue
            review_required |= show_executables(record['name'], scripts, previous)
            pending.append((record, staged, new_hash, scripts))
        if review_required:
            print(', '.join(record['name'] for record, *_ in pending))
            if not confirmed(tr('Применить эти обновления? [y/N]: ', 'Apply these updates? [y/N]: ')):
                return False
        for record, staged, checksum, scripts in pending:
            verify_staged(staged, checksum, scripts)
            checked_target(record)
        for record, staged, new_hash, _ in pending:
            target = checked_target(record)
            backup = staged.with_name('old')
            target.rename(backup)
            try:
                staged.rename(target)
                old_hash = record['hash']
                record['hash'] = new_hash
                try:
                    save(records)
                except Exception:
                    record['hash'] = old_hash
                    shutil.rmtree(target)
                    raise
            except Exception:
                backup.rename(target)
                raise
            print(styled(tr(f'Обновлён {record["name"]}', f'Updated {record["name"]}'), '92'))


def remove(args):
    records = load()
    selected = select(records, args.names)
    for record in selected:
        checked_target(record)
    for record in selected:
        target = checked_target(record)
        with tempfile.TemporaryDirectory(prefix='.skill-manager-', dir=target.parent) as temp:
            backup = Path(temp) / 'old'
            target.rename(backup)
            records.remove(record)
            try:
                save(records)
            except Exception:
                backup.rename(target)
                raise
        print(styled(tr(f'Удалён {record["name"]}', f'Removed {record["name"]}'), '92'))


def menu():
    global SCREEN_ACTIVE, KEYBOARD_ACTIVE, TEXT_SELECTION
    with alternate_screen() as active:
        SCREEN_ACTIVE = active
        KEYBOARD_ACTIVE = active
        TEXT_SELECTION = False
        try:
            menu_loop()
        except (EOFError, KeyboardInterrupt):
            print(tr('\n  Выход.', '\n  Goodbye.'))
        finally:
            SCREEN_ACTIVE = False
            KEYBOARD_ACTIVE = False


def menu_loop():
    notice = ''
    while True:
        print(styled(tr('\n  SKM  /  Менеджер скиллов', '\n  SKM  /  Skill manager'), '1;96'))
        print(styled('  -------------------------------------', '90'))
        actions = (
            ('1', tr('Установить скиллы', 'Install skills')),
            ('2', tr('Просмотреть источник', 'Browse source')),
            ('3', tr('Установленные скиллы', 'Installed skills')),
            ('4', tr('Обновить скиллы', 'Update skills')),
            ('5', tr('Удалить скиллы', 'Remove skills')),
            ('6', tr('Очистить сохранённые решения о переносе', 'Clear saved file placement decisions')),
            ('7', tr('Импортировать скиллы из плагинов Codex', 'Import skills from Codex plugins')),
            ('0', tr('Выход', 'Exit')),
        )
        if KEYBOARD_ACTIVE:
            indexes = terminal_pick([f'{key}  {label}' for key, label in actions], zero_exits=True, notice=notice)
            choice = actions[indexes[0]][0] if indexes else '0'
        else:
            for key, label in actions:
                print(f'  {styled(key, "1;96")}  {label}')
            choice = prompt(tr('\n  Выберите действие: ', '\n  Choose an action: ')).strip()
        if choice == '0':
            return
        notice = ''
        try:
            if choice == '7':
                import_codex()
            elif choice == '6':
                PLACEMENTS.unlink(missing_ok=True)
                print(styled(tr('Решения о переносе очищены.', 'File placement decisions cleared.'), '92'))
            elif choice in ('1', '2'):
                source = prompt(tr('  Git URL или путь к папке (Enter — назад): ',
                                   '  Git URL or folder path (Enter to go back): ')).strip().strip('"')
                if not source:
                    continue
                source, branch, tree = git_source(source)
                subdir = ''
                if not tree:
                    subdir = prompt(tr('  Подпапка внутри источника (Enter — корень): ', '  Source subfolder (Enter for root): ')).strip().strip('"')
                root, skills = source_skills(source, subdir, branch, tree)
                if not skills:
                    notice = tr('Скиллы не найдены.', 'No skills found.')
                    if not KEYBOARD_ACTIVE:
                        print(notice)
                    continue
                rows = [f'  {styled(f"{index:3}", "96")}  {skill.name}  ({skill.relative_to(root)})'
                        for index, skill in enumerate(skills, 1)]
                indexes = choose_skills(rows, browse=choice == '2')
                if not indexes:
                    continue
                target = prompt(tr(f'  Куда установить (Enter — {DEFAULT_TARGET}): ',
                                   f'  Install destination (Enter — {DEFAULT_TARGET}): ')).strip().strip('"') or str(DEFAULT_TARGET)
                if install_skills(source, root, [skills[i] for i in indexes], target, branch) is False:
                    print(tr('Установка отменена.', 'Installation cancelled.'))
            elif choice in ('3', '4', '5'):
                records = load()
                if not records:
                    notice = tr('Установленных скиллов нет.', 'No installed skills.')
                    if not KEYBOARD_ACTIVE:
                        print(notice)
                    continue
                rows = [f'  {styled(f"{index:3}", "96")}  {record["name"]}  |  {record["source"]}\n'
                        + styled(f'       {record["target"]}', '90') for index, record in enumerate(records, 1)]
                indexes = choose_skills(rows, browse=choice == '3')
                if not indexes:
                    continue
                paths = [records[i]['target'] for i in indexes]
                if choice == '5' and not confirmed(tr(f'  Удалить выбранные скиллы ({len(paths)})? [y/N]: ',
                                                      f'  Remove selected skills ({len(paths)})? [y/N]: ')):
                    continue
                if (update if choice == '4' else remove)(argparse.Namespace(names=paths)) is False:
                    print(tr('Обновление отменено.', 'Update cancelled.'))
            else:
                print(styled(tr('  Выберите пункт из меню.', '  Choose an item from the menu.'), '93'))
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            notice = f"{tr('Ошибка', 'Error')}: {error}"
            if not KEYBOARD_ACTIVE:
                print(notice)
        except KeyboardInterrupt:
            print(tr('\nДействие прервано.', '\nAction interrupted.'))


def discover(args):
    source, branch, tree = git_source(args.source)
    _, skills = source_skills(source, args.subdir, branch, tree)
    if not skills:
        print(tr('Скиллы не найдены.', 'No skills found.'))
    for skill in skills:
        print(f'{skill.name} - {skill}')


def list_installed(args):
    records = load()
    if not records:
        print(tr('Установленных скиллов нет.', 'No installed skills.'))
    for record in records:
        print(f"{record['name']} | {record['source']} | {record['target']}")


def main():
    if len(sys.argv) == 1 or sys.argv[1:] == ['--interactive']:
        menu()
        return
    parser = argparse.ArgumentParser(description=tr('Менеджер скиллов для AI-агентов', 'Skill manager for AI agents'))
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('install', help=tr('Установить из Git или локальной папки', 'Install from Git or a local folder'))
    p.add_argument('source', help=tr('URL репозитория или локальная папка', 'Repository URL or local folder'))
    p.add_argument('--subdir', default='', help=tr('Подпапка внутри источника', 'Subfolder within the source'))
    p.add_argument('--target', default=str(DEFAULT_TARGET), help=tr('Каталог установки', 'Install destination'))
    p.add_argument('--names', nargs='+', help=tr('Имена выбранных навыков', 'Selected skill names'))
    p.set_defaults(func=install)
    p = commands.add_parser('discover', help=tr('Показать навыки в источнике', 'Show skills in a source'))
    p.add_argument('source')
    p.add_argument('--subdir', default='')
    p.set_defaults(func=discover)
    p = commands.add_parser('list', help=tr('Показать установленные навыки', 'List installed skills'))
    p.set_defaults(func=list_installed)
    p = commands.add_parser('import-codex', help=tr('Импортировать скиллы из кэша плагинов Codex', 'Import skills from the Codex plugin cache'))
    p.set_defaults(func=lambda args: import_codex())
    for command, func, help_text in [('update', update, tr('Обновить', 'Update')), ('remove', remove, tr('Удалить', 'Remove'))]:
        p = commands.add_parser(command, help=help_text)
        p.add_argument('names', nargs='+', help=tr('Имена навыков или точные пути установки', 'Skill names or exact install paths'))
        p.set_defaults(func=func)
    args = parser.parse_args()
    if args.func(args) is False:
        print(tr('Действие отменено.', 'Action cancelled.'), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    script = Path(__file__).resolve()
    if os.environ.pop('SKILL_MANAGER_RESTARTED', None) is None and update_manager(script.parent.parent):
        print(tr('Skill Manager обновлён.', 'Skill Manager updated.'), file=sys.stderr, flush=True)
        sys.exit(subprocess.call(
            [sys.executable, str(script.parent.parent / 'skill_manager.py'), *sys.argv[1:]],
            env={**os.environ, 'SKILL_MANAGER_RESTARTED': '1'},
        ))
    try:
        main()
    except EOFError:
        print(tr('\nДействие отменено.', '\nAction cancelled.'))
    except KeyboardInterrupt:
        print(tr('\nДействие прервано.', '\nAction interrupted.'), file=sys.stderr)
        sys.exit(130)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"{tr('Ошибка', 'Error')}: {error}", file=sys.stderr)
        sys.exit(1)
