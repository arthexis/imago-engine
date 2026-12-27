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
$originalLib = $env:LIB
$hash = $null
$previous = $null
foreach ($pass in 'a','b') {
    $build = Join-Path $work $pass
    New-Item -ItemType Directory -Path $build | Out-Null
    Copy-Item "$src/view.blood","$src/win/package.blood","$src/win/host.cpp" $build
    Push-Location $build
    try {
        cl.exe /nologo /std:c++17 /EHsc /O2 /MD /DUNICODE /Fe:AtlasView.exe host.cpp user32.lib gdi32.lib /link /Brepro /IMPLIB:AtlasView.lib
        $env:LIB = "$build;$originalLib"
        & $blood build atlas --release --emit cdylib --emit-header atlas.h -o atlas.dll
        cl.exe /nologo /std:c++17 /EHsc /MD /DUNICODE /DCHECK_ABI /Zs host.cpp
        $imports = dumpbin.exe /imports atlas.dll | Out-String
        foreach ($name in 'AtlasView.exe','atlas_rect','atlas_text','atlas_event','atlas_x','atlas_y') {
            if (!$imports.Contains($name)) { throw "Missing import $name" }
        }
        ./AtlasView.exe $trace --window-smoke
        $result = python "$src/verify.py" ./AtlasView.exe $trace
        if ($result -notmatch '^RGB [0-9a-f]{64}$') { throw 'Missing RGB evidence' }
        Write-Output $result
        if ($hash -and $result -ne $hash) { throw 'Inconsistent frame across builds' }
        $hash = $result
        $binaries = Get-FileHash AtlasView.exe,atlas.dll -Algorithm SHA256
        $binaries | Format-Table
        $current = $binaries.Hash -join ','
        if ($previous -and $current -ne $previous) { throw 'Inconsistent EXE or DLL across builds' }
        $previous = $current
    } finally {
        $env:LIB = $originalLib
        Pop-Location
    }
}
Write-Host "Local test directory $work"
