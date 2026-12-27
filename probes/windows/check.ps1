# From the repository root, in an isolated Python 3.12 x64 venv.
$ErrorActionPreference = 'Stop'
$env:PYGAME_HIDE_SUPPORT_PROMPT = '1'
$env:PYTHONHASHSEED = '0'
$env:SDL_VIDEODRIVER = 'windows'
python -c "import sys,platform; assert sys.platform == 'win32' and sys.maxsize > 2**32 and platform.machine().upper() == 'AMD64'"
if ($LASTEXITCODE) { throw 'Windows AMD64 Python required' }
$root = Join-Path ([IO.Path]::GetTempPath()) ("Imago " + [guid]::NewGuid())
New-Item -ItemType Directory -Path $root | Out-Null
$save = Join-Path $root 'Prueba México 1967'
# PyInstaller computes the entry script relative to the spec file.
# The runner checkout and TEMP may live on different volumes.
$entry = Join-Path $root 'genesis.py'
Copy-Item -LiteralPath 'probes/windows/genesis.py' -Destination $entry
python -m PyInstaller --clean --onedir --noupx --paths . --name Genesis --distpath "$root/app" --workpath "$root/build" --specpath "$root" "$entry"
if ($LASTEXITCODE) { throw 'Packaging failed' }
$folder = Join-Path $root 'app/Genesis'
$exe = Join-Path $folder 'Genesis.exe'
# Launch away from the checkout so a missing packaged module cannot hide.
Push-Location $root
try {
    foreach ($mode in 'walk','reload') {
        $report = & $exe --smoke $mode --directory $save
        if ($LASTEXITCODE) { throw "Genesis failed during $mode" }
        Write-Output $report
        $result = $report | ConvertFrom-Json
        if ($result.driver -ne 'windows') { throw 'Native SDL window required' }
        if ($mode -eq 'walk') { $saved = $result.revision }
        elseif ($saved -ne $result.revision) { throw 'Reload changed the save' }
    }
    $bytes = (Get-ChildItem $folder -Recurse -File | Measure-Object -Property Length -Sum).Sum
    Write-Output "Portable folder $folder ($bytes bytes)"
    Get-FileHash -Algorithm SHA256 $exe
} finally {
    Pop-Location
}
