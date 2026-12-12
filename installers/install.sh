#!/usr/bin/env bash
set -euo pipefail

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
bin="$HOME/.local/bin"
updated=$(python3 -B -c 'import sys; from pathlib import Path; project=Path(sys.argv[1]); sys.path.insert(0,str(project / "src")); from skill_manager import update_manager; print(update_manager(project))' "$project")
if [[ $updated == True ]]; then printf '%s\n' 'Skill Manager updated.'; fi

mkdir -p -- "$bin"
for name in skill-manager skm; do
    file="$bin/$name"
    if [[ -L $file ]] || { [[ -e $file ]] && ! { [[ -f $file ]] && grep -Fxq '# Skill Manager launcher' "$file"; }; }; then
        printf 'Command file already exists: %s\n' "$file" >&2
        exit 1
    fi
    external=$(command -v "$name" || true)
    if [[ -n $external && $external != "$file" ]]; then
        printf 'Command already in use: %s\n' "$external" >&2
        exit 1
    fi
done
for name in skill-manager skm; do
    temp=$(mktemp "$bin/.skill-manager.XXXXXX")
    printf '#!/usr/bin/env bash\n# Skill Manager launcher\nexec python3 %q "$@"\n' "$project/skill_manager.py" > "$temp"
    chmod 755 "$temp"
    mv -fT -- "$temp" "$bin/$name"
done
printf 'Installed. Run %s/skm, or add %s to PATH.\n' "$bin" "$bin"
