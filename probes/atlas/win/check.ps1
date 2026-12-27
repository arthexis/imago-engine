# Run from the repo root in a disposable x64 Visual Studio developer shell.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$repo = (Get-Location).Path
$src = Join-Path $repo 'probes/atlas'
$work = Join-Path ([IO.Path]::GetTempPath()) ("Atlas-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$zip = Join-Path $work 'blood.zip'
Invoke-WebRequest 'https://github.com/anomalyco/blood/releases/download/v0.0.22/blood-0.0.22-windows-x86_64.zip' -OutFile $zip
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne '52292dd17861f8f33edab7b8f395e52487d184c5da01c6e2392d2cb2132cfbff') {
    throw 'Unexpected Blood release'
}
Expand-Archive $zip "$work/tools"
$blood = (Get-ChildItem "$work/tools" -Filter blood.exe -Recurse -File | Select-Object -First 1).FullName
& $blood --version
$env:BLOOD_CPU = 'generic'
$env:BLOOD_CC = (Get-Command clang.exe).Source
& $env:BLOOD_CC --version
Write-Host "MSVC $env:VCToolsVersion Windows SDK $env:WindowsSDKVersion"
$trace = Join-Path $work 'México 1967.json'
python -m probes.atlas.fixture | Set-Content -Encoding utf8NoBOM $trace
# Blood discovers sources recursively, so the toolchain must be a sibling.
$build = Join-Path $work 'build'
New-Item -ItemType Directory -Path $build | Out-Null
Copy-Item "$src/view.blood","$src/win/package.blood","$src/win/host.cpp" $build
Push-Location $build
try {
    cl.exe /nologo /std:c++17 /EHsc /O2 /MD /DUNICODE /Fe:AtlasView.exe host.cpp user32.lib gdi32.lib /link /IMPLIB:AtlasView.lib
    $env:LIB = "$build;$env:LIB"
    & $blood build atlas --release --emit cdylib --emit-header atlas.h -o atlas.dll
    cl.exe /nologo /std:c++17 /EHsc /MD /DUNICODE /DCHECK_ABI /Zs host.cpp
    dumpbin.exe /imports atlas.dll | Select-String 'AtlasView.exe|atlas_'
    ./AtlasView.exe $trace --window-smoke
    python "$src/verify.py" ./AtlasView.exe $trace
} finally {
    Pop-Location
}
