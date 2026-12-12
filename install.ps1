$ErrorActionPreference = 'Stop'
$bin = Join-Path $env:LOCALAPPDATA 'SkillManager\bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$project = $PSScriptRoot
$launcher = '@echo off' + "`r`n" + 'py -3 "' + (Join-Path $project 'skill_manager.py') + '" %*' + "`r`n"
Set-Content -LiteralPath (Join-Path $bin 'skill-manager.cmd') -Value $launcher -Encoding Ascii
Set-Content -LiteralPath (Join-Path $bin 'skm.cmd') -Value $launcher -Encoding Ascii
$current = [Environment]::GetEnvironmentVariable('Path', 'User')
$entries = @($current -split ';' | Where-Object { $_ -ne '' })
if (-not ($entries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $new = if ([string]::IsNullOrEmpty($current)) { $bin } elseif ($current.EndsWith(';')) { $current + $bin } else { $current + ';' + $bin }
    [Environment]::SetEnvironmentVariable('Path', $new, 'User')
}
Write-Host 'Установлено. Откройте новый терминал и запустите skill-manager --help.'
