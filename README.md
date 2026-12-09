# TIKU

**Tiny Instructions, Knowledge Unlocked** es un simulador educativo de escritorio para Arquitectura del Computador II. Permite construir programas con 18 instrucciones RV32I, leer su palabra de máquina y recorrer el efecto de cada fase sobre el PC, los registros y la memoria. El Tutor IA de TIKU 1.1 se integra con DeepSeek mediante una clave del usuario.

## Instalar desde el ZIP de GitHub

1. Para obtener TIKU 1.1, abre `main` y elige **Code → Download ZIP**. En Windows, selecciona **Extraer todo** y entra en la carpeta que contiene `scripts` y `requirements.txt`. [Repositorio en main](https://github.com/TomJordan1/Proy_Arqui2_2026_2/tree/main) · [Descarga directa del ZIP](https://github.com/TomJordan1/Proy_Arqui2_2026_2/archive/refs/heads/main.zip)
2. Usa Windows 10 (1809 o posterior) o Windows 11 de 64 bits. Instala CPython **3.12.10 x64** con **Windows installer (64-bit)**. Conserva `pip` y el lanzador `py`. Puedes usar una instalación existente de CPython 3.12 x64. [Descarga oficial de Python](https://www.python.org/downloads/release/python-31210/#files)
3. Desde el Explorador, escribe `powershell` en la barra de direcciones de la carpeta extraída y pulsa **Entrar**. Ejecuta los comandos uno a uno. `Test-Path` debe devolver `True`. El script crea `.venv` e instala las dependencias desde PyPI.

~~~powershell
Test-Path .\scripts\tiku.ps1
py -3.12 --version
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion compilar
Get-Item .\dist\TIKU.exe
~~~

`requirements.txt` fija PySide6 Essentials y Addons **6.12.1**, PyInstaller **6.22.3** y pytest **9.2.0**. PyInstaller empaqueta el intérprete, los recursos y los complementos de Qt de Windows, audio y red. El archivo `dist/TIKU.exe` se obtiene al compilar. La guía incluye la verificación de la arquitectura, una alternativa si falta el lanzador y soluciones de instalación. [Guía de instalación y uso en PDF](docs/Guia_de_Uso_TIKU.pdf)

## Usar el simulador

Abre `dist/TIKU.exe` con doble clic. La simulación, los ejemplos, la guía, los inspectores, el audio y la referencia de instrucciones funcionan sin Internet. Para verificar el primer arranque, pulsa **Ejecutar** y confirma `Finalizado`, `x3 = 12` y `PC = 0x000C`.

1. Pulsa **Paso** para avanzar una fase, o **Ejecutar** para avanzar automáticamente. **Pausar** detiene el avance. En el ejemplo inicial, la tercera instrucción escribe `x3 = 12` y deja `PC = 0x000C` en Escritura.
2. Elige un ejemplo o arma un programa con las fichas de la biblioteca. **Importar .s** convierte un archivo UTF-8 de hasta 64 KiB en fichas. Los registros, inmediatos y etiquetas se editan en la pista.
3. Haz clic en los bloques o LED para consultar su función y estado. Usa **Hex**, **Dec** o **Bin** para interpretar los valores. El historial conserva los últimos 256 pasos.
4. Devuelve una ficha a la biblioteca o usa **Limpiar**. Mantén **Limpiar todo** unos 850 ms para vaciar la pista. **Deshacer** o **Ctrl+Z** recupera el borrador. Guarda tus programas en **Mis programas**.

Usa **Tab** para recorrer controles, **Espacio** para activarlos y **Esc** para salir del borrador, cerrar un inspector o restaurar la vista. Con el plano enfocado, las **flechas** seleccionan un bloque o LED, **Enter** abre su inspector y **Ctrl+flechas** desplazan el plano ampliado. Las flechas sobre el asa de una ficha la reordenan.

## Configurar DeepSeek

1. Inicia sesión en el [portal de claves de DeepSeek](https://platform.deepseek.com/api_keys), crea una clave y cópiala. En el portal, **Usage** muestra el consumo y **Top up** permite recargar la cuenta.
2. En TIKU abre **Tutor IA → Clave** y pega el valor en el campo enmascarado. Selecciona **Recordar en este equipo** si quieres conservarlo cifrado por Windows para tu usuario. Deja la casilla desmarcada para usarlo solo durante esta sesión.
3. Pulsa **Guardar clave → Comprobar saldo**. El mensaje de saldo disponible confirma la conexión con tu cuenta. Cuando quieras cambiarla, escribe otra clave y guárdala. **Retirar** elimina la copia local. Para invalidarla, revócala en el portal.
4. Cierra el panel **Clave**, ejecuta la suma y pulsa **Explicar paso**. El tutor consulta la fase que estás inspeccionando. Para pedir fichas describe un objetivo y pulsa **Proponer**. Revisa la vista previa y elige **Aceptar e insertar** o **Descartar**.
5. **Ejercicio** crea una tarea. **Pista** ofrece hasta tres indicaciones graduales. Ejecuta tu solución y pulsa **Comprobar** para contrastar los objetivos con el estado real del simulador.

Para una consulta conectada, TIKU envía a DeepSeek el mensaje y el contexto acotado del simulador que necesita para responder. Usa HTTPS y conserva hasta seis intercambios en las solicitudes. El envío es cancelable. El ensamblador local verifica las fichas, y la aplicación exige aprobación para sustituir el borrador. Si el servicio falla, consulta la guía por fases o escribe el nombre de una instrucción en el Tutor IA para ver la **Referencia local**. Los resultados con mocks y la comprobación real del tutor figuran en [Validación](docs/validacion.md).

## Ejecutar desde el código y probar

Con las dependencias instaladas, ejecuta estos comandos desde la carpeta que contiene `scripts`.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion ejecutar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion probar
.\.venv\Scripts\python.exe -m pip check
~~~

El script usa `.venv`, admite `-Entorno` para un entorno existente y `-Python` para seleccionar el intérprete que lo crea. Para repetir las pruebas con el complemento nativo de Qt, define `$env:QT_QPA_PLATFORM = 'windows'` en PowerShell antes de usar **probar**.

## Arquitectura y entregables

| Ruta | Contenido |
| --- | --- |
| [app/backend](app/backend) | Núcleo Python, contratos, sesión, persistencia y asistente |
| [app/frontend](app/frontend) | Constructor Qt, camino de datos, guía, inspectores y panel del tutor |
| [tests](tests) | Pruebas unitarias, de integración e interacción |
| [Informe Word](docs/informe_final_tiku.docx) y [PDF](docs/informe_final_tiku.pdf) | Informe académico |
| [Guía Word](docs/Guia_de_Uso_TIKU.docx) y [PDF](docs/Guia_de_Uso_TIKU.pdf) | Guía práctica independiente |
| [Validación](docs/validacion.md) | Pruebas, trazabilidad, comandos y alcance de la verificación |
| [Evidencias](public/evidencias) y [diagramas SVG](public/diagramas) | Capturas de TIKU y archivos editables |

La copia académica local con la carátula completa está en `docs/entrega_local`. La copia pública conserva los nombres del equipo y del docente y omite los códigos de matrícula.

La documentación de referencia incluye la [SRS 0.8](docs/srs_simulador_rv32i_v0_8.md), el [contrato v1.6](docs/contrato_de_arquitectura_y_api_interna_v1_6.md), la [guía de diseño](docs/design_md_v2_1.md), la [identidad visual](docs/identidad_visual_ux_e_interfaz_v1_5.md) y el [prototipo v7](docs/tiku_prototipo_v7_simulador_rv32ir.html). En la segunda fase se aprobaron los requisitos del tutor definidos en esos documentos. El [diagrama del tutor](public/diagramas/tutor_deepseek.svg) describe la relación con la sesión, el motor y DeepSeek.

## Colaboración

Sincroniza `main` y crea una rama de trabajo desde ella. Ejecuta las pruebas y abre un pull request antes de integrar los cambios. Mantén `main` estable y usa commits descriptivos según las [convenciones del equipo](CONVENTIONS.md).

## Equipo

Universidad Nacional de Ingeniería · FIIS · Escuela Profesional de Ingeniería de Software

Arquitectura del Computador II · Grupo 1 · Docente Jorge Zenon Leiva Povis

- Tom Jordan Pérez López
- Ricardo Gaspar Reyes Campos
- Jonathan Gadiel Leon Cruz
- José Antonio Arredondo Tomairo
- Zhaid Genaro Candia Usca
