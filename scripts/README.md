# Scripts de TIKU en Windows

Para instalar TIKU desde una copia nueva, da doble clic en [INSTALAR_TIKU.bat](../INSTALAR_TIKU.bat). La ventana te ofrece abrir el resultado, que queda en **dist\TIKU.exe**. El simulador se ejecuta con ese archivo por sí solo en un equipo Windows x64 compatible.

## Requisitos y herramientas

Windows 10 x64 desde 1809 o Windows 11 x64, Windows PowerShell 5.1, 2 GB libres y una carpeta con permisos de escritura. La preparación inicial necesita acceso a GitHub y PyPI. [Plataformas de Qt 6.12 en Windows](https://doc.qt.io/qt-6.12/windows.html)

| Archivo | Responsabilidad |
| --- | --- |
| [tiku.ps1](tiku.ps1) | Centraliza la detección de CPython, preparación de dependencias, ejecución, pruebas y generación del EXE. El BAT llama a la acción *preparar*. |
| [verificar_exe.py](verificar_exe.py) | Comprueba la cabecera PE x64, el archivo de PyInstaller y los recursos esenciales antes de publicar el EXE local en *dist*. |
| [perfil_qt.py](perfil_qt.py) | Obtiene perfiles de rendimiento de Qt con datos aislados y un transporte simulado. Es una herramienta de desarrollo. |

El rango de [pyproject.toml](../pyproject.toml) es CPython **3.12 x64** (>=3.12,<3.13). El script comprueba el entorno local, el lanzador *py*, el PATH y el registro PythonCore. Si falta un intérprete compatible, *preparar* pide autorización y descarga **uv 0.11.25** desde su distribución oficial, verifica el SHA-256 del ZIP y prepara **CPython 3.12.13** en *build\python*. La descarga de Python la gestiona uv con Python Build Standalone. Es una instalación en la carpeta del proyecto, sin registro global ni cambios en el PATH. [Publicación de uv](https://github.com/astral-sh/uv/releases/tag/0.11.25) · [Distribuciones de Python en uv](https://docs.astral.sh/uv/concepts/python-versions/#managed-python-distributions)

[requirements.txt](../requirements.txt) fija PySide6 Essentials y Addons **6.12.1**, cuya resolución incluye Shiboken6 **6.12.1**, pytest **9.2.0**, PyInstaller **6.22.3** y sus hooks **2026.11**. El script crea o reutiliza *.venv*, instala los requisitos con pip, importa los módulos de Qt y verifica dependencias con *pip check*. PyInstaller empaqueta Qt, sus complementos y los recursos de *public*. La verificación se hace sobre *build\entrega\TIKU.exe* y después se publica el EXE en *dist*.

## Comandos para desarrollo

Ejecuta desde la raíz de la copia del repositorio. Cada llamada aplica la política de ejecución a ese proceso de PowerShell.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion ejecutar
$env:QT_QPA_PLATFORM = 'windows'
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion probar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion compilar
~~~

Cierra la aplicación iniciada por *ejecutar* para recuperar la terminal. La acción *probar* corre la suite existente. [tests/conftest.py](../tests/conftest.py) impide que el cliente contacte a DeepSeek durante las pruebas. El complemento Qt es *offscreen* por defecto en la suite. La variable del ejemplo selecciona el complemento nativo.

Para autorizar la descarga de Python desde la terminal, usa *-Accion instalar -InstalarPython*. Para indicar un CPython 3.12 x64 existente, usa *-Python 'C:\ruta\python.exe'*. Con *-Entorno .\venv* puedes usar otra carpeta de entorno en todas las acciones. Conserva *build\python* mientras uses un entorno creado con el intérprete descargado.

## Recuperación

| Síntoma | Qué hacer |
| --- | --- |
| Falta Python compatible | Vuelve a abrir el BAT y autoriza la descarga con **S**. |
| Falló una descarga | Comprueba el acceso a GitHub o PyPI según la etapa, el espacio libre y reintenta. |
| Windows indica que la ruta es demasiado larga | Clona de nuevo o vuelve a extraer el ZIP en una carpeta corta de tu perfil, por ejemplo en *%USERPROFILE%\TIKU*. Después abre el BAT en esa copia. |
| El entorno local se dañó | Vuelve a abrir el BAT. Si *.venv* es incompatible, el flujo automático conserva el anterior como *.venv-anterior-…* y crea uno nuevo. Si falla la importación de un paquete, intenta reinstalar los requisitos. |
| Falta un recurso | Confirma que la copia incluye *app*, *public*, *scripts*, *pyproject.toml* y *requirements.txt*. Si abriste un ZIP, extrae todos sus archivos. |
| El EXE está bloqueado | Cierra TIKU, comprueba los permisos de la carpeta y vuelve al BAT. |
| El instalador muestra un error | Usa el nombre de la etapa y el registro *build\instalacion.log* para ubicar la operación que falló. |

Los programas y los datos de TukiTuki AI se guardan en el perfil del usuario de Windows. Repetir la instalación recompila los archivos de la copia que contiene el BAT.

## Perfil de la interfaz

Desde la raíz de cada versión, selecciona un nombre de muestra y un archivo de salida. El script separa los datos de prueba de los programas personales y utiliza respuestas simuladas.

~~~powershell
$env:QT_QPA_PLATFORM = 'windows'
.\.venv\Scripts\python.exe .\scripts\perfil_qt.py v3 .\build\perfil-v3.json
~~~

La salida JSON registra tiempos, CPU, memoria residente y pintados de Qt. El texto contiguo contiene el perfil de una ejecución de 10 000 instrucciones. [Mediciones históricas y metodología](../docs/validacion.md)
