param(
    [ValidateSet('instalar', 'ejecutar', 'probar', 'compilar')]
    [string] $Accion = 'ejecutar',
    [string] $Python = '',
    [string] $Entorno = ''
)

$ErrorActionPreference = 'Stop'
$raizTiku = Split-Path -Parent $PSScriptRoot
if (-not $Entorno) { $Entorno = Join-Path $raizTiku '.venv' }
$Entorno = [IO.Path]::GetFullPath($Entorno)
$pythonTiku = Join-Path $Entorno 'Scripts\python.exe'

function Invoke-TikuPython {
    param([Parameter(ValueFromRemainingArguments)] [string[]] $Argumentos)
    & $pythonTiku @Argumentos
    if ($LASTEXITCODE -ne 0) { throw "Python terminó con código $LASTEXITCODE." }
}

Push-Location -LiteralPath $raizTiku
try {
    if ($Accion -eq 'instalar') {
        if (-not (Test-Path -LiteralPath $pythonTiku)) {
            if ($Python) {
                & $Python -m venv $Entorno
            } else {
                & py -3.12 -m venv $Entorno
            }
            if ($LASTEXITCODE -ne 0) { throw 'Se necesita Python 3.12 de 64 bits.' }
        }
        & $pythonTiku -m pip --version 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { Invoke-TikuPython -m ensurepip }
        Invoke-TikuPython -m pip install -r requirements.txt
        return
    }

    if (-not (Test-Path -LiteralPath $pythonTiku)) {
        throw 'Primero ejecuta scripts\tiku.ps1 -Accion instalar.'
    }

    switch ($Accion) {
        'ejecutar' { Invoke-TikuPython -m app.main }
        'probar' { Invoke-TikuPython -m pytest -v -s }
        'compilar' {
            $logo = Join-Path $raizTiku 'public\tiku_logo.svg'
            $iconos = Join-Path $raizTiku 'public\icons'
            $icono = Join-Path $iconos 'tiku.ico'
            $compilacion = @('-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed', '--name', 'TIKU',
                '--paths', $raizTiku, '--icon', $icono, '--add-data', "$logo;public", '--add-data', "$iconos;public/icons",
                '--specpath', 'build', '--workpath', 'build/pyinstaller', '--distpath', 'dist', 'app/main.py')
            Invoke-TikuPython @compilacion
            Get-Item -LiteralPath 'dist\TIKU.exe' | Select-Object FullName,Length
        }
    }
} finally {
    Pop-Location
}
