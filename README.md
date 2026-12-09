# TIKU

**Tiny Instructions, Knowledge Unlocked** es un simulador educativo de escritorio para Arquitectura del Computador II. Permite construir programas de 18 instrucciones RV32I con fichas, leer su palabra de máquina y seguir el efecto de cada fase sobre el PC, los registros y la memoria.

## Ejecutar en Windows

Abre TIKU.exe desde la carpeta dist de la entrega local. Contiene el intérprete, Qt y los recursos de la aplicación. Los ejemplos, la simulación, la guía y el audio funcionan localmente.

Para ejecutar el código fuente desde PowerShell, instala Python 3.12 de 64 bits y ejecuta estos comandos en la carpeta del repositorio. La instalación de dependencias requiere acceso a PyPI.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
~~~

## Usar el simulador

1. Carga uno de los seis ejemplos o arma un programa con las fichas de la biblioteca. Puedes editar registros, inmediatos y etiquetas en cada ficha. Importar .s convierte una fuente UTF-8 de hasta 64 KiB en fichas.
2. Pulsa **Paso** para preparar y avanzar una fase. El PC visible cambia en **Escritura**. Pulsa **Ejecutar** para avanzar automáticamente y **Pausar** para inspeccionar el estado.
3. Haz clic en los bloques o LED para consultar su función y estado. Usa **Hex**, **Dec** o **Bin** para interpretar registros y palabras. El historial conserva los últimos 256 pasos.
4. Devuelve una ficha a la biblioteca o usa **Limpiar** para borrar. Mantén **Limpiar todo** unos 850 ms para vaciar la pista. Usa **Deshacer** o **Ctrl+Z** para recuperar el borrador anterior a la eliminación.
5. Guarda tus programas en **Mis programas**. TIKU guarda los borradores como JSON en el directorio local de datos de la aplicación.

Por teclado, usa **Tab** para recorrer controles, **Espacio** para activar un botón y **Esc** para cerrar el inspector, salir del borrador o restaurar la vista. Con el plano enfocado, usa las **flechas** para seleccionar un bloque o LED, **Enter** para inspeccionar y **Ctrl+flechas** para desplazar el plano ampliado. Las flechas sobre el asa de una ficha la reordenan.

La línea base v1.0 incluye la guía local. La tutoría conectada de la SRS queda como propuesta posterior.

## Pruebas y compilación

~~~powershell
.\.venv\Scripts\python.exe -m pytest -v
~~~

La suite cubre las 18 codificaciones, los seis ejemplos, condiciones límite, estados de sesión, persistencia y controles Qt. Para usar el complemento nativo de Windows durante las pruebas, establece la variable del comando siguiente antes de ejecutar pytest.

~~~powershell
$env:QT_QPA_PLATFORM = 'windows'
.\.venv\Scripts\python.exe -m pytest -v -s
~~~

Compila el ejecutable de 64 bits en Windows desde la raíz del repositorio.

~~~powershell
$tikuRepo = (Get-Location).Path
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name TIKU --paths $tikuRepo --icon "$tikuRepo/public/icons/tiku.ico" --add-data "$tikuRepo/public/tiku_logo.svg;public" --add-data "$tikuRepo/public/icons;public/icons" --specpath build --workpath build/pyinstaller --distpath dist app/main.py
~~~

La compilación genera dist/TIKU.exe. requirements.txt registra las versiones verificadas y sus licencias. Para actualizar Qt o PyInstaller, instala la versión candidata en un entorno limpio, ejecuta la suite nativa y vuelve a probar el paquete resultante.

## Arquitectura y entregables

| Ruta | Contenido |
| --- | --- |
| [app/backend](app/backend) | Núcleo Python, contratos, sesión por lotes y persistencia local |
| [app/frontend](app/frontend) | Constructor Qt, camino de datos, guía e inspectores |
| [tests](tests) | Pruebas unitarias, de integración e interacción |
| [Informe Word](docs/informe_final_tiku.docx) y [PDF](docs/informe_final_tiku.pdf) | Informe académico final |
| [Validación](docs/validacion.md) | Resultados medidos, comandos, trazabilidad y pendientes |
| [Evidencias](public/evidencias) y [diagramas SVG](public/diagramas) | Capturas nativas y fuentes editables |

La copia académica local con la carátula completa se entrega en docs/entrega_local. La copia pública del informe conserva los nombres del equipo y del docente y omite los códigos de matrícula.

La documentación de referencia contiene la [SRS 0.8](docs/srs_simulador_rv32i_v0_8.md), el [contrato v1.6](docs/contrato_de_arquitectura_y_api_interna_v1_6.md), la [guía de diseño](docs/design_md_v2_1.md), la [identidad visual](docs/identidad_visual_ux_e_interfaz_v1_5.md) y el [prototipo v7](docs/tiku_prototipo_v7_simulador_rv32ir.html).

## Colaboración

La primera versión se integra directamente en main. Para los cambios posteriores, sincroniza main y crea una rama corta desde ella. Usa feature/nombre, fix/nombre, refactor/nombre o docs/nombre. Ejecuta las pruebas y abre un pull request antes de integrar cambios. Mantén main estable y usa commits descriptivos según las [convenciones del equipo](CONVENTIONS.md).

## Equipo

Universidad Nacional de Ingeniería · FIIS · Escuela Profesional de Ingeniería de Software

Arquitectura del Computador II · Grupo 1 · Docente Jorge Zenon Leiva Povis

- Tom Jordan Pérez López
- Ricardo Gaspar Reyes Campos
- Jonathan Gadiel Leon Cruz
- José Antonio Arredondo Tomairo
- Zhaid Genaro Candia Usca
