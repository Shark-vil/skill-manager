import argparse
from contextlib import contextmanager
import hashlib
import json
import locale
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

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
        origin = git('remote', 'get-url', 'origin').lower().removesuffix('.git')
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


def pause():
    if sys.stdin.isatty():
        prompt(tr('\n  Enter — в меню', '\n  Press Enter to return'))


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
        print('\033[?1049h', end='', flush=True)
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


SCREEN_ACTIVE = False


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


def repo_path(url):
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.netloc.lower() != 'github.com' or len(parsed.path.strip('/').split('/')) != 2 or parsed.query or parsed.fragment:
        raise ValueError(tr('Укажите адрес GitHub репозитория https://github.com/owner/repo', 'Enter a GitHub repository URL https://github.com/owner/repo'))
    key = hashlib.sha256(url.rstrip('/').lower().encode()).hexdigest()[:16]
    return CACHE / key


def fetch(url, refresh=False):
    path = repo_path(url)
    CACHE.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        subprocess.run(['git', 'clone', '--', url, str(path)], check=True)
    elif refresh:
        if subprocess.run(['git', '-C', str(path), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout.strip():
            raise ValueError(tr(f'В кэше есть локальные изменения: {path}', f'Cached repository has local changes: {path}'))
        subprocess.run(['git', '-C', str(path), 'pull', '--ff-only'], check=True)
    return path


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


def broken_codex_link(path):
    return (path.is_symlink() and not path.exists()
            and path.resolve().is_relative_to(CODEX_CACHE.resolve()))


def check_codex_links():
    if not DEFAULT_TARGET.is_dir():
        return
    for path in sorted(DEFAULT_TARGET.iterdir()):
        if broken_codex_link(path):
            print(tr('Битая ссылка на скилл Codex', 'Broken Codex skill link') + f': {path}')
            if confirmed(tr('Удалить ссылку? [y/N]: ', 'Remove the link? [y/N]: ')) and broken_codex_link(path):
                path.unlink()


def import_codex():
    cache = CODEX_CACHE.resolve()
    target = DEFAULT_TARGET.resolve()
    candidates = []
    groups = {}
    for manifest in sorted(cache.glob('*/*/*/.codex-plugin/plugin.json')):
        root = manifest.parent.parent.resolve()
        if not root.is_relative_to(cache) or not manifest.resolve().is_relative_to(root):
            continue
        plugin = json.loads(manifest.read_text(encoding='utf-8-sig'))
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
            if not groups:
                print(styled(tr('\n  Импорт из плагинов Codex', '\n  Import from Codex plugins'), '1;96'))
                plugin_label, version_label, count_label = tr(('Плагин', 'Версия', 'Доступно'), ('Plugin', 'Version', 'Available'))
                print(styled(f'        {plugin_label:<24}  {version_label:<18}  {count_label:>9}', '90'))
            key = f'p{len(groups) + 1}'
            groups[key] = range(len(candidates), len(candidates) + len(skills))
            candidates.extend(sorted(skills))
            print(f'  {styled(f"{key:>4}", "96")}  {root.parent.name:<24}  {root.name:<18}  {len(skills):>9}')
    if not candidates:
        print(tr('Новых скиллов Codex нет.', 'No new Codex skills found.'))
        return True
    print(tr('\n  p1 — весь плагин, p1? — список скиллов, all — все, Enter — отмена',
             '\n  p1 — whole plugin, p1? — list skills, all — select all, Enter — cancel'))
    while True:
        try:
            picked = prompt(tr('  Номера через запятую: ', '  Comma-separated numbers: ')).strip().lower()
        except EOFError:
            return False
        if not picked.endswith('?') or picked[:-1] not in groups:
            break
        for index in groups[picked[:-1]]:
            print(f'  {styled(f"{index + 1:4}", "96")}  {candidates[index].name}')
    if not picked:
        return False
    indexes = range(len(candidates))
    if picked != 'all':
        selected_indexes = []
        for token in picked.split(','):
            token = token.strip()
            if token in groups:
                selected_indexes.extend(groups[token])
            elif token.isdecimal():
                selected_indexes.append(int(token) - 1)
            else:
                raise ValueError(tr('Неверный номер скилла или плагина', 'Invalid skill or plugin number'))
        indexes = dict.fromkeys(selected_indexes)
    if any(i < 0 or i >= len(candidates) for i in indexes):
        raise ValueError(tr('Неверный номер скилла', 'Invalid skill number'))
    selected = [candidates[i] for i in indexes]
    if len({target / skill.name for skill in selected}) != len(selected):
        raise ValueError(tr('Выберите один вариант для каждого имени скилла.', 'Select one candidate per skill name.'))
    if not confirmed(tr(f'Создать ссылки ({len(selected)}) в {target}? [y/N]: ',
                        f'Create links ({len(selected)}) in {target}? [y/N]: ')):
        return False
    target.mkdir(parents=True, exist_ok=True)
    for skill in selected:
        if not (skill / 'SKILL.md').is_file():
            raise ValueError(tr('Скилл исчез из кэша', 'Skill disappeared from cache') + f': {skill}')
        destination = target / skill.name
        destination.symlink_to(skill, target_is_directory=True)
        print(f'{destination} -> {skill}')
    return True


def import_codex_command(args):
    check_codex_links()
    import_codex()


def review(staged, source, relative, previous=None):
    digest(staged)
    decisions = json.loads(PLACEMENTS.read_text(encoding='utf-8')) if PLACEMENTS.exists() else {}
    saved = decisions.copy()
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
        print(tr('Рекомендуемое размещение', 'Suggested location') + f': {str(path)!r} -> {str(suggested)!r}')
        if destination.exists() or any(parent.is_file() for parent in destination.parents):
            continue
        key = json.dumps([source, relative, path.as_posix(), group])
        if key not in decisions:
            print(tr('Перенос может нарушить относительные ссылки.', 'Moving can break relative references.'))
            decisions[key] = confirmed(tr('Переместить? [y/N]: ', 'Move? [y/N]: '))
        if decisions[key]:
            destination.parent.mkdir(parents=True, exist_ok=True)
            file.rename(destination)

    scripts = executables(staged)
    old = executables(previous) if previous is not None else {}
    changed = [path for path, checksum in scripts.items() if old.get(path) != checksum]
    if previous is None or changed:
        for path in changed:
            print(tr('Исполняемый файл', 'Executable file') + f': {str(path)!r}  SHA-256 {scripts[path]}')
        reviewed = digest(staged)
        print(tr('Временная папка', 'Temporary folder') + f': {staged}')
        if confirmed(tr('Открыть папку? [y/N]: ', 'Open folder? [y/N]: ')):
            try:
                if os.name == 'nt':
                    os.startfile(str(staged))
                else:
                    subprocess.Popen(['xdg-open', str(staged)])
            except OSError as error:
                print(error)
        if not confirmed(tr('Установить эту копию? [y/N]: ', 'Install this copy? [y/N]: ')):
            raise ValueError(tr('Установка отменена.', 'Installation cancelled.'))
        if digest(staged) != reviewed or executables(staged) != scripts:
            raise ValueError(tr('Проверенная копия изменилась.', 'The reviewed copy changed.'))
    if saved != decisions:
        PLACEMENTS.parent.mkdir(parents=True, exist_ok=True)
        temp = PLACEMENTS.with_suffix('.tmp')
        temp.write_text(json.dumps(decisions, ensure_ascii=False), encoding='utf-8')
        os.replace(temp, PLACEMENTS)


def install(args):
    source = args.source
    remote = source.startswith('https://')
    root = fetch(source) if remote else Path(source).expanduser().resolve()
    folder = (root / args.subdir).resolve() if args.subdir else root
    if args.subdir and not folder.is_relative_to(root.resolve()):
        raise ValueError(tr('Подпапка должна находиться внутри источника', 'Subfolder must be inside the source'))
    skills = scan(folder)
    if args.names:
        requested = set(args.names)
        skills = [s for s in skills if s.name in requested]
        missing = requested - {s.name for s in skills}
        if missing:
            raise ValueError(tr('Навыки не найдены: ', 'Skills not found: ') + ', '.join(sorted(missing)))
    if not skills:
        raise ValueError(tr('SKILL.md не найден', 'SKILL.md not found'))
    names = [s.name for s in skills]
    if len(set(names)) != len(names):
        raise ValueError(tr('Найдены навыки с одинаковыми именами. Выберите более узкую папку.', 'Duplicate skill names found. Select a narrower folder.'))
    target = Path(args.target).expanduser().resolve()
    records = load()
    for skill in skills:
        destination = target / skill.name
        if destination.exists() or destination.is_symlink():
            raise ValueError(tr(f'Уже существует: {destination}', f'Already exists: {destination}'))
        if destination.resolve().is_relative_to(skill.resolve()):
            raise ValueError(tr('Папка назначения находится внутри источника', 'Destination is inside the source'))
        digest(skill)
    target.mkdir(parents=True, exist_ok=True)
    for skill in skills:
        destination = target / skill.name
        with tempfile.TemporaryDirectory(prefix='.skill-manager-', dir=target) as temp:
            staged = Path(temp) / skill.name
            shutil.copytree(skill, staged, symlinks=True, ignore=shutil.ignore_patterns('.git'))
            review(staged, source if remote else str(root), skill.relative_to(root).as_posix())
            staged.rename(destination)
        record = {'name': skill.name, 'source': source if remote else str(root), 'remote': remote,
                  'relative': skill.relative_to(root).as_posix(), 'target': str(destination), 'hash': digest(destination)}
        records.append(record)
        try:
            save(records)
        except Exception:
            shutil.rmtree(destination)
            raise
        print(styled(tr(f'Установлен {skill.name}: {destination}', f'Installed {skill.name}: {destination}'), '92'))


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
    roots = {}
    for record in selected:
        source = record['source']
        if source not in roots:
            roots[source] = fetch(source, refresh=True) if record['remote'] else Path(source)
        source_path = (roots[source] / record['relative']).resolve()
        if not source_path.is_relative_to(roots[source].resolve()) or not (source_path / 'SKILL.md').is_file():
            raise ValueError(tr(f'Источник скилла не найден: {source_path}', f'Skill source not found: {source_path}'))
        target = checked_target(record)
        if source_path == target or target.is_relative_to(source_path) or source_path.is_relative_to(target):
            raise ValueError(tr('Источник и назначение пересекаются', 'Source and destination overlap'))
        with tempfile.TemporaryDirectory(prefix='.skill-manager-', dir=target.parent) as temp:
            staged = Path(temp) / 'new'
            backup = Path(temp) / 'old'
            digest(source_path)
            shutil.copytree(source_path, staged, symlinks=True, ignore=shutil.ignore_patterns('.git'))
            review(staged, source, record['relative'], target)
            new_hash = digest(staged)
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
    global SCREEN_ACTIVE
    with alternate_screen() as active:
        SCREEN_ACTIVE = active
        try:
            check_codex_links()
            menu_loop()
        finally:
            SCREEN_ACTIVE = False


def menu_loop():
    while True:
        if SCREEN_ACTIVE:
            print('\033[H\033[2J', end='')
        print(styled(tr('\n  SKM  /  Менеджер скиллов', '\n  SKM  /  Skill manager'), '1;96'))
        print(styled('  -------------------------------------', '90'))
        for key, label in (
            ('1', tr('Установить скиллы', 'Install skills')),
            ('2', tr('Просмотреть источник', 'Browse source')),
            ('3', tr('Установленные скиллы', 'Installed skills')),
            ('4', tr('Обновить скиллы', 'Update skills')),
            ('5', tr('Удалить скиллы', 'Remove skills')),
            ('6', tr('Очистить сохранённые решения о переносе', 'Clear saved file placement decisions')),
            ('7', tr('Импортировать скиллы из плагинов Codex', 'Import skills from Codex plugins')),
            ('0', tr('Выход', 'Exit')),
        ):
            print(f'  {styled(key, "1;96")}  {label}')
        choice = prompt(tr('\n  Выберите действие: ', '\n  Choose an action: ')).strip()
        if choice == '0':
            return
        try:
            if choice == '7':
                if import_codex():
                    pause()
            elif choice == '6':
                PLACEMENTS.unlink(missing_ok=True)
                print(tr('Решения о переносе очищены.', 'File placement decisions cleared.'))
                pause()
            elif choice in ('1', '2'):
                source = prompt(tr('  GitHub URL или путь к папке: ', '  GitHub URL or folder path: ')).strip().strip('"')
                if not source:
                    continue
                subdir = prompt(tr('  Подпапка внутри источника (Enter — корень): ', '  Source subfolder (Enter for root): ')).strip().strip('"')
                root = fetch(source) if source.startswith('https://') else Path(source).expanduser().resolve()
                folder = (root / subdir).resolve()
                if not folder.is_relative_to(root.resolve()):
                    raise ValueError(tr('Подпапка должна находиться внутри источника', 'Subfolder must be inside the source'))
                skills = scan(folder)
                if not skills:
                    print(styled(tr('  Скиллы не найдены.', '  No skills found.'), '93'))
                    pause()
                    continue
                for index, skill in enumerate(skills, 1):
                    print(f'  {styled(f"{index:3}", "96")}  {skill.name}')
                if choice == '2':
                    pause()
                    continue
                picked = prompt(tr('\n  Номера через запятую, all — все, Enter — отмена: ', '\n  Numbers separated by commas, all for all, Enter to cancel: ')).strip()
                if not picked:
                    continue
                indexes = list(range(len(skills))) if picked.lower() == 'all' else [int(n.strip()) - 1 for n in picked.split(',')]
                if any(i < 0 or i >= len(skills) for i in indexes):
                    raise ValueError(tr('Неверный номер скилла', 'Invalid skill number'))
                names = [skills[i].name for i in indexes]
                target = prompt(tr(f'  Куда установить (Enter — {DEFAULT_TARGET}): ', f'  Install destination (Enter — {DEFAULT_TARGET}): ')).strip().strip('"') or str(DEFAULT_TARGET)
                install(argparse.Namespace(source=source, subdir=subdir, target=target, names=names))
                pause()
            elif choice in ('3', '4', '5'):
                records = load()
                if not records:
                    print(styled(tr('  Установленных скиллов нет.', '  No installed skills.'), '93'))
                    pause()
                    continue
                for index, record in enumerate(records, 1):
                    print(f'  {styled(f"{index:3}", "96")}  {record["name"]}  |  {record["source"]}')
                    print(styled(f'       {record["target"]}', '90'))
                if choice == '3':
                    pause()
                    continue
                picked = prompt(tr('\n  Номера через запятую, Enter — отмена: ', '\n  Numbers separated by commas, Enter to cancel: ')).strip()
                if not picked:
                    continue
                indexes = [int(n.strip()) - 1 for n in picked.split(',')]
                if any(i < 0 or i >= len(records) for i in indexes):
                    raise ValueError(tr('Неверный номер скилла', 'Invalid skill number'))
                paths = [records[i]['target'] for i in indexes]
                if choice == '5' and prompt(tr(f'  Удалить выбранные скиллы ({len(paths)})? [y/N]: ', f'  Remove selected skills ({len(paths)})? [y/N]: ')).strip().lower() not in ('y', 'yes', 'д', 'да'):
                    continue
                (update if choice == '4' else remove)(argparse.Namespace(names=paths))
                pause()
            else:
                print(styled(tr('  Выберите пункт из меню.', '  Choose an item from the menu.'), '93'))
                pause()
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            print(styled(f"  {tr('Ошибка', 'Error')}: {error}", '91'))
            pause()


def main():
    if len(sys.argv) == 1:
        try:
            menu()
        except (EOFError, KeyboardInterrupt):
            print(tr('\n  Выход.', '\n  Goodbye.'))
        return
    parser = argparse.ArgumentParser(description='Менеджер скиллов для AI-агентов')
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('install', help='Установить из GitHub или локальной папки')
    p.add_argument('source', help='URL репозитория или локальная папка')
    p.add_argument('--subdir', default='', help='Подпапка внутри источника')
    p.add_argument('--target', default=str(DEFAULT_TARGET), help='Каталог установки')
    p.add_argument('--names', nargs='+', help='Имена выбранных навыков')
    p.set_defaults(func=install)
    p = commands.add_parser('discover', help='Показать навыки в источнике')
    p.add_argument('source')
    p.add_argument('--subdir', default='')
    p.set_defaults(func=lambda a: [print(x.name, '-', x) for x in scan((fetch(a.source) if a.source.startswith('https://') else Path(a.source).expanduser()) / a.subdir)])
    p = commands.add_parser('list', help='Показать установленные навыки')
    p.set_defaults(func=lambda a: [print(f"{r['name']} | {r['source']} | {r['target']}") for r in load()])
    p = commands.add_parser('import-codex', help='Импортировать скиллы из кэша плагинов Codex')
    p.set_defaults(func=import_codex_command)
    for command, func in [('update', update), ('remove', remove)]:
        p = commands.add_parser(command, help='Обновить' if command == 'update' else 'Удалить')
        p.add_argument('names', nargs='+', help='Имена навыков или точные пути установки')
        p.set_defaults(func=func)
    args = parser.parse_args()
    args.func(args)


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
    except (ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        print(f"{tr('Ошибка', 'Error')}: {error}", file=sys.stderr)
        sys.exit(1)
