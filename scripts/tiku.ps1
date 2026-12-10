param(
    [ValidateSet('instalar', 'ejecutar', 'probar', 'compilar')]
    [string] $Accion = 'ejecutar',
    [string] $Python = '',
    [string] $Entorno = '',
    [switch] $InstalarPython
)

$ErrorActionPreference = 'Stop'
$raizTiku = Split-Path -Parent $PSScriptRoot
$metadatos = Get-Content -Raw -LiteralPath (Join-Path $raizTiku 'pyproject.toml')
if ($metadatos -notmatch '(?m)^requires-python\s*=\s*"(?<rango>>=(?<serie>\d+\.\d+),<\d+\.\d+)"\s*$') {
    throw 'No se pudo leer requires-python de pyproject.toml.'
}
$rangoTiku = $Matches['rango']
$serieTiku = $Matches['serie']
if (-not $Entorno) { $Entorno = Join-Path $raizTiku '.venv' }
$Entorno = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Entorno)
$pythonTiku = Join-Path $Entorno 'Scripts\python.exe'
if ($InstalarPython -and $Accion -ne 'instalar') {
    throw '-InstalarPython requiere -Accion instalar.'
}

function Get-TikuPythonInfo([string] $Ejecutable) {
    $ErrorActionPreference = 'SilentlyContinue'
    $sonda = 'import platform, sys; print(sys.implementation.name, sys.version_info[0], sys.version_info[1], platform.machine(), sys.maxsize > 2**32, sys.platform)'
    $resultado = & $Ejecutable -I -c $sonda 2>$null | Select-Object -Last 1
    if ($LASTEXITCODE -eq 0) { return [string] $resultado }
}

function Test-TikuPythonInfo([string] $Info) {
    $numeros = $serieTiku.Split('.')
    return $Info -eq "cpython $($numeros[0]) $($numeros[1]) AMD64 True win32"
}

function Find-TikuPythonCandidates {
    $ErrorActionPreference = 'SilentlyContinue'
    $lanzador = Get-Command py.exe -CommandType Application | Select-Object -First 1
    if ($lanzador) {
        & $lanzador.Source -0p 2>$null | ForEach-Object {
            if ($_ -match '((?:[A-Za-z]:\\|\\\\).+?python\.exe)\s*$') { $Matches[1] }
        }
    }
    Get-Command python.exe -CommandType Application -All | ForEach-Object {
        if ($_.Source -notmatch '\\Microsoft\\WindowsApps\\python\.exe$') { $_.Source }
    }
}

function Install-TikuLocalPython {
    $uvTiku = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $uvTiku) {
        throw 'Falta uv. Instala CPython x64 con el instalador de python.org o consulta scripts/README.md.'
    }
    $anterior = $env:UV_PYTHON_INSTALL_DIR
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $raizTiku 'build\python'
    $cache = Join-Path $raizTiku 'build\uv-cache'
    $objetivo = "cpython-$serieTiku-windows-x86_64"
    try {
        & $uvTiku.Source --no-config --cache-dir $cache python install $objetivo --no-bin --no-registry | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'uv no pudo instalar Python. Consulta scripts/README.md.' }
        $ruta = & $uvTiku.Source --no-config --cache-dir $cache python find --managed-python --system --no-python-downloads $objetivo
        if ($LASTEXITCODE -ne 0 -or -not (Test-TikuPythonInfo (Get-TikuPythonInfo $ruta))) {
            throw "uv no pudo localizar CPython x64 ($rangoTiku)."
        }
        return $ruta
    } finally {
        $env:UV_PYTHON_INSTALL_DIR = $anterior
    }
}

function Invoke-TikuPython {
    param([Parameter(ValueFromRemainingArguments)] [string[]] $Argumentos)
    & $pythonTiku @Argumentos
    if ($LASTEXITCODE -ne 0) { throw "Python finalizo con codigo $LASTEXITCODE." }
}

$elegido = ''
if ($Python) {
    $solicitado = Get-Command $Python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $solicitado -or -not (Test-TikuPythonInfo (Get-TikuPythonInfo $solicitado.Source))) {
        throw "El interprete de -Python no es un CPython x64 compatible ($rangoTiku)."
    }
    $elegido = $solicitado.Source
}

Push-Location -LiteralPath $raizTiku
try {
    $hayEntorno = Test-Path -LiteralPath $pythonTiku -PathType Leaf
    if ($hayEntorno -and -not (Test-TikuPythonInfo (Get-TikuPythonInfo $pythonTiku))) {
        throw "El entorno '$Entorno' es incompatible ($rangoTiku, CPython x64). Indica otro -Entorno para instalar."
    }
    if ($Accion -eq 'instalar') {
        if (-not $hayEntorno) {
            $candidatos = @()
            if (-not $elegido) {
                $candidatos = @(Find-TikuPythonCandidates | Select-Object -Unique)
                foreach ($ruta in $candidatos) {
                    if (Test-TikuPythonInfo (Get-TikuPythonInfo $ruta)) {
                        $elegido = $ruta
                        break
                    }
                }
            }
            if (-not $elegido -and $InstalarPython) { $elegido = Install-TikuLocalPython }
            if (-not $elegido) {
                $motivo = if ($candidatos.Count) { 'Python detectado, pero incompatible.' } else { 'Python no encontrado.' }
                throw "$motivo Se requiere CPython x64 ($rangoTiku). Usa -InstalarPython con uv o consulta scripts/README.md."
            }
            & $elegido -m venv $Entorno
            if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno virtual.' }
        }
        & $pythonTiku -m pip --version | Out-Null
        if ($LASTEXITCODE -ne 0) { Invoke-TikuPython -m ensurepip }
        Invoke-TikuPython -m pip install -r requirements.txt
        Invoke-TikuPython -m pip check
        return
    }
    if (-not $hayEntorno) {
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
