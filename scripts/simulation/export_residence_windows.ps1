param(
    [Parameter(Mandatory = $true)]
    [string]$SourceFolder,
    [string]$Blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe',
    [string]$OutputFile = ''
)
$ErrorActionPreference = 'Stop'
$BlendFile = Join-Path $SourceFolder 'residence_preview.blend'
if (!$OutputFile) { $OutputFile = Join-Path $SourceFolder 'residence_saada_colored.glb' }
if (!(Test-Path $BlendFile)) { throw "Fichier absent : $BlendFile" }
if (!(Test-Path (Join-Path $SourceFolder 'residia_preview.json'))) { throw 'JSON Residia absent de la generation.' }
if (!(Test-Path $Blender)) { throw "Blender absent : $Blender" }
& $Blender --background $BlendFile --python-exit-code 1 --python (Join-Path $PSScriptRoot 'export_residence_blender.py') -- --output $OutputFile
if ($LASTEXITCODE -ne 0) { throw 'Export Blender en echec. Le fichier source reste intact.' }
Write-Host "Export termine : $OutputFile"
Write-Host 'Environnement actif conserve. Dans WSL, valider puis installer avec scripts/simulation/import_saada.py --apply.'
