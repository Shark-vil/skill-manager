$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:LOCALAPPDATA 'SkillManager\bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$project = Split-Path -Parent $PSScriptRoot
$updated = & py -3 -B -c 'import sys; from pathlib import Path; sys.path.insert(0,sys.argv[2]); from skill_manager import update_manager; print(update_manager(Path(sys.argv[1])))' $project (Join-Path $project 'src')
if ($LASTEXITCODE -ne 0) { throw 'Python 3 is required.' }
if ($updated -eq 'True') { Write-Host 'Skill Manager updated.' }
$launcher = '@echo off' + "`r`n" + 'py -3 "' + (Join-Path $project 'skill_manager.py') + '" %*' + "`r`n"
$settings = Join-Path (Split-Path $bin) 'commands.json'
$previous = @('skill-manager', 'skm')
if (Test-Path -LiteralPath $settings) {
    $previous = @(Get-Content -Raw -LiteralPath $settings | ConvertFrom-Json)
}

function Test-OwnLauncher($file) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return $false }
    if ((Get-Item -LiteralPath $file -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { return $false }
    (Get-Content -Raw -LiteralPath $file).TrimEnd() -match '\A@echo off\r?\npy -3 "[^"\r\n]+\\skill_manager\.py" %\*\z'
}

function Select-CommandName($name, $selected) {
    while ($true) {
        if ($name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$' -or
            $name -match '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$') {
            Write-Host 'Use 1–63 letters, digits, hyphens or underscores.' -ForegroundColor Yellow
        } else {
            $file = Join-Path $bin "$name.cmd"
            $own = Test-OwnLauncher $file
            $external = Get-Command -Name $name -All -ErrorAction SilentlyContinue | Where-Object {
                -not ($own -and $_.CommandType -eq 'Application' -and $_.Path -ieq $file)
            }
            if (-not $external -and $name -notin $selected -and
                ($own -or -not (Test-Path -LiteralPath $file))) {
                return $name
            }
            Write-Host "Command '$name' is already in use." -ForegroundColor Yellow
        }
        $name = (Read-Host 'Enter another command name (Enter to cancel)').Trim()
        if (-not $name) { throw 'Installation cancelled.' }
    }
}

$current = [Environment]::GetEnvironmentVariable('Path', 'User')
$processPath = $env:Path
try {
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $env:Path = "$processPath;$machinePath;$current;$bin"
    $full = Select-CommandName $previous[0] @()
    $short = Select-CommandName $previous[1] @($full)
} finally {
    $env:Path = $processPath
}

foreach ($name in @($full, $short)) {
    $file = Join-Path $bin "$name.cmd"
    if (Test-OwnLauncher $file) {
        [IO.File]::WriteAllText($file, $launcher, [Text.Encoding]::Default)
    } else {
        New-Item -ItemType File -Path $file -Value $launcher -ErrorAction Stop | Out-Null
    }
}
ConvertTo-Json -InputObject @($full, $short) | Set-Content -LiteralPath $settings -Encoding utf8
foreach ($name in $previous) {
    if ($name -notin @($full, $short) -and $name -match '^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$') {
        $file = Join-Path $bin "$name.cmd"
        if (Test-OwnLauncher $file) { Remove-Item -LiteralPath $file }
    }
}
$entries = @($current -split ';' | Where-Object { $_ -ne '' })
if (-not ($entries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $new = if ([string]::IsNullOrEmpty($current)) { $bin } elseif ($current.EndsWith(';')) { $current + $bin } else { $current + ';' + $bin }
    [Environment]::SetEnvironmentVariable('Path', $new, 'User')
}
Write-Host "Installed. Open a new terminal and run $full or $short."
