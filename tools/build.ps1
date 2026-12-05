param(
    [string] $Blender = 'blender'
)

$ErrorActionPreference = 'Stop'
if ($Blender -eq 'blender' -and -not (Get-Command blender -ErrorAction SilentlyContinue)) {
    $blenderRoot = Join-Path $env:ProgramFiles 'Blender Foundation'
    $installed = Get-ChildItem -LiteralPath $blenderRoot -Directory -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'blender.exe' } |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $installed) { throw 'Pass the Blender executable with -Blender or add Blender to PATH.' }
    $Blender = $installed
}
$detailKitRoot = Split-Path -Parent $PSScriptRoot
$detailKitSource = Join-Path $detailKitRoot 'extension'
$detailKitDist = Join-Path $detailKitRoot 'dist'
New-Item -Path $detailKitDist -ItemType Directory -Force | Out-Null
& $Blender --offline-mode --factory-startup --command extension build --source-dir $detailKitSource --output-dir $detailKitDist
if ($LASTEXITCODE -ne 0) { throw 'Blender extension build failed.' }
