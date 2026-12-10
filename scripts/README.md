# Scripts de TIKU en Windows

`tiku.ps1` prepara el entorno, inicia el simulador, ejecuta las pruebas y empaqueta el EXE. Ejecuta los comandos desde la carpeta extraída que contiene `scripts`, `pyproject.toml` y `requirements.txt`. Para usar un EXE ya compilado, abre `TIKU.exe` con doble clic. El paquete incluye Python, Qt y sus complementos.

## Requisitos

Windows 10 x64 desde la versión 1809 o Windows 11 x64, Windows PowerShell 5.1, conexión a Internet para descargar las dependencias y espacio libre para el entorno y la compilación. [Plataformas de Qt 6.12 en Windows](https://doc.qt.io/qt-6/windows.html)

El rango `>=3.12,<3.13` está en `pyproject.toml`. El script comprueba que el intérprete sea CPython para Windows x64 y lo busca mediante el lanzador `py` y el `PATH`. `requirements.txt` fija PySide6 Essentials y Addons 6.12.1, que incluyen Qt y requieren Shiboken6 6.12.1, PyInstaller 6.22.3 y pytest 9.2.0.

## Instalar, ejecutar, probar y compilar

Descarga y extrae el ZIP de la rama que vas a usar. Abre Windows PowerShell en la carpeta extraída. Ejecuta los comandos en orden.

~~~powershell
Test-Path .\scripts\tiku.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion ejecutar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion probar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion compilar
Get-Item .\dist\TIKU.exe
~~~

`Test-Path` debe devolver `True`. `instalar` crea o reutiliza `.venv`, instala los paquetes de PyPI y ejecuta `pip check`. Cierra la ventana abierta por `ejecutar` para volver a la terminal. `probar` inicia pytest. `compilar` empaqueta los recursos y los complementos de Qt en `dist\TIKU.exe`. `ExecutionPolicy Bypass` se aplica al proceso que ejecuta el script.

Para que la suite use el complemento de Windows en tu terminal, establece `$env:QT_QPA_PLATFORM = 'windows'` antes de `probar`.

## Obtener el intérprete

- Con `uv` disponible en el `PATH`, omite el comando `instalar` anterior y ejecuta el de abajo con `-InstalarPython`. Si no encuentra un CPython compatible, descarga uno a `build\python`, sin registrarlo en Windows ni añadirlo al `PATH`. Esta ruta se verificó con uv 0.11.25 y CPython 3.12.13 x64. Conserva `build\python` mientras uses el entorno virtual creado a partir de esa instalación. [Instalación de uv](https://docs.astral.sh/uv/getting-started/installation/)
- Para la instalación manual, descarga **Windows installer (64-bit)** de CPython 3.12.10. Conserva `pip` y activa el lanzador `py` o la opción de añadir Python al `PATH`. Abre de nuevo PowerShell y ejecuta `instalar`. [Instalador oficial de CPython 3.12.10](https://www.python.org/downloads/release/python-31210/#files)

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar -InstalarPython
~~~

Si PowerShell no detecta un CPython 3.12 x64 que ya tienes, escribe la ruta completa de su `python.exe` cuando el comando te la pida.

~~~powershell
$pythonTiku = Read-Host 'Ruta del python.exe de CPython 3.12 x64'
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar -Python $pythonTiku
~~~

## Problemas frecuentes

| Mensaje o síntoma | Qué revisar |
| --- | --- |
| El script no aparece | Vuelve a la carpeta que contiene `requirements.txt`. Usa **Extraer todo** si sigues dentro del ZIP. |
| Python no encontrado o incompatible | Instala CPython 3.12 x64 con una de las opciones anteriores. |
| Entorno incompatible | Añade `-Entorno .\venv` a `instalar` y repite el parámetro en las demás acciones para usar el entorno nuevo. |
| Error de pip | Revisa que la red permita acceder a PyPI y que el intérprete sea x64. Repite `instalar`. |
| Error de empaquetado | Cierra la instancia anterior de TIKU, comprueba que la carpeta se puede escribir y vuelve a ejecutar `compilar`. |

La [guía ilustrada](../docs/Guia_de_Uso_TIKU.pdf) incluye una prueba de arranque y el primer ejercicio.

## Perfil de la interfaz en Windows

`perfil_qt.py` compara dos extracciones con el mismo CPython y Qt. Ejecuta el script desde la raíz de cada fuente, cambia el nombre de salida para cada ensayo y deja terminar una medición antes de iniciar otra. El script usa un perfil de programas temporal propio y un transporte simulado para DeepSeek.

~~~powershell
$env:QT_QPA_PLATFORM = 'windows'
.\.venv\Scripts\python.exe .\scripts\perfil_qt.py v3 .\build\perfil-v3.json
~~~

El archivo JSON incluye tiempo de ejecución, CPU, memoria residente y pintados de Qt. El archivo de texto contiguo contiene el perfil de la ejecución de 10 000 instrucciones. [Resultados y metodología](../docs/validacion.md)
