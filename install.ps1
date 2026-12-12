$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:LOCALAPPDATA 'SkillManager\bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$project = $PSScriptRoot
$launcher = '@echo off' + "`r`n" + 'py -3 "' + (Join-Path $project 'skill_manager.py') + '" %*' + "`r`n"
$settings = Join-Path (Split-Path $bin) 'commands.json'
$previous = @('skill-manager', 'skm')
if (Test-Path -LiteralPath $settings) {
    $previous = @(Get-Content -Raw -LiteralPath $settings | ConvertFrom-Json)
}

function Test-OwnLauncher($file) {
    (Test-Path -LiteralPath $file -PathType Leaf) -and
        ((Get-Content -Raw -LiteralPath $file).TrimEnd() -ceq $launcher.TrimEnd())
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
    if (-not (Test-OwnLauncher $file)) {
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
