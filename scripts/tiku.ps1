param(
    [ValidateSet('instalar', 'ejecutar', 'probar', 'compilar', 'preparar')]
    [string] $Accion = 'ejecutar',
    [string] $Python = '',
    [string] $Entorno = '',
    [switch] $InstalarPython
)

$ErrorActionPreference = 'Stop'
$raizTiku = Split-Path -Parent $PSScriptRoot
$buildTiku = Join-Path $raizTiku 'build'
$entornoPredeterminado = -not $Entorno
if ($entornoPredeterminado) { $Entorno = Join-Path $raizTiku '.venv' }
$Entorno = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Entorno)
$pythonTiku = Join-Path $Entorno 'Scripts\python.exe'
$interactivo = $Accion -eq 'preparar'
$transcripcion = $false

function Show-TikuStage([int] $Numero, [string] $Nombre, [string] $Ayuda) {
    $script:etapaTiku = $Nombre
    $script:ayudaTiku = $Ayuda
    if ($interactivo) { Write-Host "[$Numero/7] $Nombre" }
}

function Read-TikuConsent([string] $Pregunta) {
    do {
        $respuesta = Read-Host "$Pregunta [S/N]"
        if ($null -eq $respuesta) { return $false }
    } until ($respuesta.Trim() -match '^[SN]$')
    return $respuesta.Trim() -ieq 'S'
}

function Get-TikuPythonInfo([string] $Ejecutable) {
    $ErrorActionPreference = 'SilentlyContinue'
    $sonda = 'import platform, sys; print(sys.implementation.name, sys.version_info[0], sys.version_info[1], platform.machine().upper(), sys.maxsize > 2**32, sys.platform)'
    $resultado = & $Ejecutable -I -c $sonda 2>$null | Select-Object -Last 1
    if ($LASTEXITCODE -eq 0) { return [string] $resultado }
}

function Test-TikuPythonInfo([string] $Info) {
    $numeros = $serieTiku.Split('.')
    return $Info -eq "cpython $($numeros[0]) $($numeros[1]) AMD64 True win32"
}

function Find-TikuPythonCandidates {
    $ErrorActionPreference = 'SilentlyContinue'
    $local = Join-Path $buildTiku 'python'
    if (Test-Path -LiteralPath $local -PathType Container) {
        Get-ChildItem -LiteralPath $local -Directory -Filter "cpython-$serieTiku.*-windows-x86_64-*" |
            ForEach-Object { Join-Path $_.FullName 'python.exe' }
    }
    $lanzador = Get-Command py.exe -CommandType Application | Select-Object -First 1
    if ($lanzador) {
        & $lanzador.Source -0p 2>$null | ForEach-Object {
            if ($_ -match '((?:[A-Za-z]:\\|\\\\).+?python\.exe)\s*$') { $Matches[1] }
        }
    }
    Get-Command python.exe -CommandType Application -All | ForEach-Object {
        if ($_.Source -notmatch '\\Microsoft\\WindowsApps\\python\.exe$') { $_.Source }
    }
    foreach ($clave in @('HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore')) {
        $registro = Get-Item -LiteralPath "$clave\$serieTiku\InstallPath"
        if ($registro) {
            $ejecutable = $registro.GetValue('ExecutablePath')
            if ($ejecutable) { $ejecutable }
            elseif ($registro.GetValue('')) { Join-Path ($registro.GetValue('')) 'python.exe' }
        }
    }
}

function Install-TikuLocalPython {
    $versionUv = '0.11.25'
    $versionPython = '3.12.13'
    $nombreZip = 'uv-x86_64-pc-windows-msvc.zip'
    $hashZip = '15bfd1423b7eaa7aae949922d4712ebaac2bb44a81af64ab59bbe007090cb0d0'
    $bootstrap = Join-Path $buildTiku "bootstrap\uv-$versionUv"
    New-Item -ItemType Directory -Path $bootstrap -Force | Out-Null
    $zip = Join-Path $bootstrap $nombreZip
    if (-not (Test-Path -LiteralPath $zip -PathType Leaf) -or
        (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $hashZip) {
        Write-Host "Descargando uv $versionUv desde el repositorio oficial de Astral..."
        $protocolo = [Net.ServicePointManager]::SecurityProtocol
        try {
            [Net.ServicePointManager]::SecurityProtocol = $protocolo -bor [Net.SecurityProtocolType]::Tls12
            $url = "https://github.com/astral-sh/uv/releases/download/$versionUv/$nombreZip"
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 600
        } finally {
            [Net.ServicePointManager]::SecurityProtocol = $protocolo
        }
    }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $hashZip) {
        throw 'La descarga de uv no coincide con su SHA-256 oficial.'
    }
    $portable = Join-Path $bootstrap 'portable'
    Expand-Archive -LiteralPath $zip -DestinationPath $portable -Force
    $uvTiku = Get-ChildItem -LiteralPath $portable -Recurse -File -Filter 'uv.exe' | Select-Object -First 1
    if (-not $uvTiku) { throw 'El paquete de uv no contiene uv.exe.' }

    $anterior = $env:UV_PYTHON_INSTALL_DIR
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $buildTiku 'python'
    $cache = Join-Path $buildTiku 'uv-cache'
    $objetivo = "cpython-$versionPython-windows-x86_64"
    try {
        $opcionesUv = @('--no-config', '--cache-dir', $cache, 'python', 'install', $objetivo, '--no-bin', '--no-registry')
        Invoke-TikuNative $uvTiku.FullName $opcionesUv
        if ($LASTEXITCODE -ne 0) { throw 'uv no pudo descargar o preparar Python.' }
        $ruta = & $uvTiku.FullName --no-config --cache-dir $cache python find --managed-python --system --no-python-downloads $objetivo
        if ($LASTEXITCODE -ne 0 -or -not (Test-TikuPythonInfo (Get-TikuPythonInfo $ruta))) {
            throw "No se pudo localizar CPython x64 ($rangoTiku) tras la descarga."
        }
        return $ruta
    } finally {
        $env:UV_PYTHON_INSTALL_DIR = $anterior
    }
}

function Invoke-TikuNative([string] $Ejecutable, [string[]] $Argumentos) {
    if ($interactivo) {
        $ErrorActionPreference = 'Continue'
        & $Ejecutable @Argumentos 2>&1 | ForEach-Object { Write-Host $_ }
    } else {
        & $Ejecutable @Argumentos
    }
}

function Invoke-TikuPython {
    Invoke-TikuNative $pythonTiku $args
    if ($LASTEXITCODE -ne 0) { throw "Python finalizo con codigo $LASTEXITCODE." }
}

function Build-TikuExecutable {
    Show-TikuStage 5 'Preparando recursos' 'Verifica que la copia del repositorio este completa.'
    $logo = Join-Path $raizTiku 'public\tiku_logo.svg'
    $iconos = Join-Path $raizTiku 'public\icons'
    $icono = Join-Path $iconos 'tiku.ico'
    foreach ($archivo in @($logo, $icono, (Join-Path $raizTiku 'app\main.py'))) {
        if (-not (Test-Path -LiteralPath $archivo -PathType Leaf)) {
            throw "Falta un archivo del proyecto: $archivo"
        }
    }

    Show-TikuStage 6 'Generando TIKU.exe' 'Comprueba el espacio y los permisos de la carpeta. Consulta el registro de PyInstaller.'
    $compilacion = @('-I', '-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed', '--name', 'TIKU',
        '--paths', $raizTiku, '--icon', $icono, '--add-data', "$logo;public", '--add-data', "$iconos;public/icons",
        '--specpath', 'build', '--workpath', 'build/pyinstaller', '--distpath', 'build/entrega', 'app/main.py')
    Invoke-TikuPython @compilacion | Out-Host
    $candidato = Join-Path $buildTiku 'entrega\TIKU.exe'
    $dist = Join-Path $raizTiku 'dist'
    $destino = Join-Path $dist 'TIKU.exe'

    Show-TikuStage 7 'Verificando la instalacion' 'Cierra cualquier TIKU abierto desde dist y vuelve a ejecutar el instalador.'
    Invoke-TikuPython -I (Join-Path $PSScriptRoot 'verificar_exe.py') $candidato | Out-Host
    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    if ([IO.File]::Exists($destino)) { [IO.File]::Replace($candidato, $destino, [NullString]::Value) }
    else { [IO.File]::Move($candidato, $destino) }
    return Get-Item -LiteralPath $destino
}

Push-Location -LiteralPath $raizTiku
try {
    Show-TikuStage 1 'Verificando requisitos' 'Usa Windows x64 compatible y una carpeta con permisos de escritura.'
    if ($interactivo) {
        New-Item -ItemType Directory -Path $buildTiku -Force | Out-Null
        $registroTiku = Join-Path $buildTiku 'instalacion.log'
        Start-Transcript -LiteralPath $registroTiku -Append | Out-Null
        $transcripcion = $true
        Write-Host 'Instalador de TIKU'
        Write-Host "Carpeta: $raizTiku"
        if ($env:OS -ne 'Windows_NT' -or ($env:PROCESSOR_ARCHITEW6432 -ne 'AMD64' -and $env:PROCESSOR_ARCHITECTURE -ne 'AMD64')) {
            throw 'Se requiere Windows en un equipo x64.'
        }
        $winBuild = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuildNumber
        if ([int]$winBuild -lt 17763) { throw 'Se requiere Windows 10 version 1809 o posterior, o Windows 11.' }
        $calificador = Split-Path -Qualifier $raizTiku
        if ($calificador -match '^[A-Z]:$') {
            $unidad = Get-PSDrive -Name $calificador.TrimEnd(':') -ErrorAction SilentlyContinue
            if ($null -ne $unidad.Free -and $unidad.Free -lt 2GB) {
                $script:ayudaTiku = 'Libera al menos 2 GB en la unidad del proyecto y vuelve a intentarlo.'
                throw 'No hay espacio suficiente para instalar y empaquetar TIKU.'
            }
        }
    }
    $metadatos = Get-Content -Raw -LiteralPath 'pyproject.toml'
    if ($metadatos -notmatch '(?m)^requires-python\s*=\s*"(?<rango>>=(?<serie>\d+\.\d+),<\d+\.\d+)"\s*$') {
        throw 'No se pudo leer requires-python de pyproject.toml.'
    }
    $rangoTiku = $Matches['rango']
    $serieTiku = $Matches['serie']
    if ($InstalarPython -and $Accion -notin @('instalar', 'preparar')) {
        throw '-InstalarPython requiere -Accion instalar o preparar.'
    }

    Show-TikuStage 2 'Preparando Python' 'Comprueba la conexion a Internet y el acceso a GitHub, o utiliza un CPython compatible.'
    $elegido = ''
    if ($Python) {
        $solicitado = Get-Command $Python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $solicitado -or -not (Test-TikuPythonInfo (Get-TikuPythonInfo $solicitado.Source))) {
            throw "El interprete de -Python no es un CPython x64 compatible ($rangoTiku)."
        }
        $elegido = $solicitado.Source
    }
    $hayEntorno = (Test-Path -LiteralPath (Join-Path $Entorno 'pyvenv.cfg') -PathType Leaf) -and
        (Test-Path -LiteralPath $pythonTiku -PathType Leaf) -and
        (Test-TikuPythonInfo (Get-TikuPythonInfo $pythonTiku))
    if ($Accion -in @('instalar', 'preparar')) {
        if (-not $hayEntorno -and -not $elegido) {
            foreach ($ruta in (Find-TikuPythonCandidates | Select-Object -Unique)) {
                if (Test-TikuPythonInfo (Get-TikuPythonInfo $ruta)) {
                    $elegido = $ruta
                    break
                }
            }
            if (-not $elegido -and ($InstalarPython -or ($interactivo -and
                (Read-TikuConsent "Falta CPython $serieTiku x64 compatible. Descargarlo dentro de esta carpeta?")))) {
                $elegido = Install-TikuLocalPython
            }
            if (-not $elegido) {
                $script:ayudaTiku = 'Vuelve a ejecutar INSTALAR_TIKU.bat y autoriza la descarga, o utiliza un CPython compatible.'
                throw "Se requiere CPython x64 ($rangoTiku). No se preparo Python local."
            }
        }
        if ($hayEntorno) { Write-Host "Reutilizando Python del entorno: $pythonTiku" }
        else { Write-Host "Python: $elegido" }

        Show-TikuStage 3 'Configurando el entorno' 'Comprueba los permisos. Si la ruta es larga, clona o extrae TIKU en una carpeta corta de tu perfil y reintenta.'
        if (-not $hayEntorno) {
            if (Test-Path -LiteralPath $Entorno) {
                $anterior = Get-Item -Force -LiteralPath $Entorno
                if (-not ($interactivo -and $entornoPredeterminado) -or
                    ($anterior.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
                    (Split-Path -Parent $Entorno) -ne $raizTiku) {
                    throw "El entorno '$Entorno' es incompatible o esta danado. Selecciona otro con -Entorno."
                }
                $respaldo = '.venv-anterior-' + [guid]::NewGuid().ToString('N')
                Rename-Item -LiteralPath $Entorno -NewName $respaldo
                Write-Host "Entorno anterior conservado en $respaldo."
            }
            Invoke-TikuNative $elegido @('-I', '-m', 'venv', $Entorno)
            if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno virtual.' }
        } else {
            Write-Host "Reutilizando $Entorno"
        }

        Show-TikuStage 4 'Instalando dependencias' 'Comprueba el acceso a PyPI y el espacio disponible. Si Windows indica que la ruta es larga, usa una carpeta mas corta.'
        & $pythonTiku -I -m pip --version 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { Invoke-TikuPython -I -m ensurepip }
        $pipTiku = @('-I', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-input',
            '--cache-dir', (Join-Path $buildTiku 'pip-cache'))
        Invoke-TikuPython @pipTiku install -r requirements.txt
        $sondaPaquetes = 'import PyInstaller, pytest; from PySide6 import QtWidgets, QtSvg, QtMultimedia, QtNetwork'
        & $pythonTiku -I -c $sondaPaquetes
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Reparando los paquetes del entorno...'
            Invoke-TikuPython @pipTiku install --force-reinstall -r requirements.txt
            Invoke-TikuPython -I -c $sondaPaquetes
        }
        Invoke-TikuPython @pipTiku check
        if (-not $interactivo) { return }
    } elseif (-not $hayEntorno) {
        throw 'Primero ejecuta scripts\tiku.ps1 -Accion instalar.'
    }

    switch ($Accion) {
        'ejecutar' { Invoke-TikuPython -m app.main }
        'probar' { Invoke-TikuPython -m pytest -v -s }
        { $_ -in 'compilar', 'preparar' } {
            $exe = Build-TikuExecutable
            if (-not $interactivo) {
                $exe | Select-Object FullName, Length
                return
            }
            Write-Host ''
            Write-Host 'Instalacion completada.'
            Write-Host "Ejecutable: $($exe.FullName)"
            Write-Host "Registro: $registroTiku"
            if (Read-TikuConsent 'Iniciar TIKU ahora?') {
                $script:etapaTiku = 'Iniciando TIKU'
                $script:ayudaTiku = 'Abre directamente dist\TIKU.exe para reintentar el inicio.'
                Start-Process -FilePath $exe.FullName -WorkingDirectory $exe.DirectoryName -WindowStyle Normal
            }
        }
    }
} catch {
    if (-not $interactivo) { throw }
    Write-Host ''
    Write-Host "Error en la etapa: $etapaTiku." -ForegroundColor Red
    Write-Host $_.Exception.Message
    Write-Host $ayudaTiku
    if ($transcripcion) { Write-Host "Registro: $registroTiku" }
    exit 1
} finally {
    if ($transcripcion) { Stop-Transcript | Out-Null }
    Pop-Location
}
