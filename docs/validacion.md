# Validación de TIKU

## Validación de la entrega definitiva

La entrega conserva la implementación del equipo de `1e80a39`. El 10 de diciembre de 2026 se probó el BAT versionado desde un clon Git independiente en una ruta local con espacios. El clon comenzó sin `.venv`, `build`, `dist` ni caché de paquetes del proyecto. La prueba se ejecutó en Windows 11 x64, compilación 26300, con Windows PowerShell 5.1 y un `PATH` que solo contenía rutas del sistema.

| Caso | Resultado |
| --- | --- |
| Rechazar la descarga inicial | Código 1 en «Preparando Python», con diagnóstico y sin EXE. |
| Primera instalación | Se descargó uv 0.11.25, se verificó su ZIP con SHA-256 y se obtuvo CPython 3.12.13 x64. pip descargó los requisitos en el entorno local y confirmó su consistencia con `pip check`. |
| ZIP publicado | Se descargó el ZIP del commit `943cf70` desde GitHub y se extrajo sin metadatos Git. Una ruta de 185 caracteres impidió cargar un módulo de Python al crear el entorno. Una extracción limpia en una carpeta de ruta más corta generó el EXE y pasó la comprobación de contenido. Se verificó también que el instalador revisado ofrece esa solución al reproducir el fallo. |
| Empaquetado y arranque | PyInstaller 6.22.3 generó un PE x64. La comprobación de contenido confirmó Python, Qt para Windows, TLS, multimedia, SVG y 49 módulos propios. Responder **S** al aviso final abrió la ventana de TIKU. |
| Segunda instalación | Se reutilizó `.venv`, sin volver a descargar las dependencias. Se reconstruyó el EXE. |
| Recuperar el entorno | Al simular un `pyvenv.cfg` ausente, el BAT conservó el entorno anterior y creó otro con el mismo CPython local. |
| Fallo controlado de recurso | Al retirar temporalmente el logo del clon de prueba, el instalador identificó la etapa y el archivo, registró el fallo y devolvió 1. Se comprobó que el EXE anterior conservaba su SHA-256. |
| Ejecutable por separado | Se abrió una copia aislada, con rutas de Windows en el `PATH`. Windows UI Automation confirmó `x3 = 12`, `PC = 0x000C`, pantalla completa, `Suma = 17` para `25` y `−8`, el tutor flotante y el campo de clave enmascarado. |
| Regresión del código culminado | **163 pruebas aprobadas** con el complemento nativo de Qt. El transporte de DeepSeek fue simulado en la suite y las pruebas de arranque usaron funciones locales. |

El ejecutable de la primera compilación, utilizado en la prueba portátil, midió **54 257 176 bytes**. Su SHA-256 es `9d45868cd4ab0182bd69acb6a9dddaaa147fc140e77c4a4a96858902f4ed6bde`. Compilaciones posteriores pueden generar un SHA-256 distinto. El registro de instalación se genera localmente en `build/instalacion.log`.

La prueba portátil se ejecutó en el mismo Windows 11, desde una carpeta sin el código ni el entorno virtual. La compatibilidad con Windows 10 y el arranque en otro equipo con Python ausente del sistema quedan pendientes de una prueba en esos equipos. Esta entrega utilizó **cero solicitudes reales** a DeepSeek.

## Recuperación de TukiTuki AI

La auditoría local comparó el tutor de `2583c2c`, la integración de V3 en `5120e0a` y TukiTuki AI en `dc4ccfc`. Detectó tres regresiones: el límite diario heredado sumaba bytes del mensaje y salida máxima antes de cada petición, las consultas ambiguas podían perder la respuesta del modelo y los turnos complejos competían por un plazo total de 15 segundos. Se recuperó la entrega de respuestas del tutor anterior y se conservaron las herramientas, vistas previas, permisos y ventana flotante.

- La migración conserva el uso acumulado, el estado de conexión habilitada y las preferencias locales de ejecución. El valor predeterminado antiguo de 50 000 tokens se interpreta como heredado. Se conservan otros topes diarios que figuren en la configuración. Las reservas estimadas se retiraron y el tope voluntario se comprueba contra el consumo registrado. Se conservan y distinguen las estimaciones históricas y las peticiones sin datos de uso.
- Los saludos, las consultas directas y los comandos inequívocos se resuelven en TIKU. Las condiciones, explicaciones complejas y correcciones se derivan a DeepSeek. Solo se incorporan herramientas pertinentes a la solicitud. Las propuestas de acción validadas se presentan inmediatamente para aprobación. Las consultas de datos y las correcciones conservan los turnos de herramientas necesarios para elaborar una respuesta. Se detienen las herramientas repetidas con los mismos argumentos y se conserva la cancelación.
- Se usa el mismo modelo `deepseek-flash`. Las consultas complejas de texto pueden usar su modo de razonamiento. Las interacciones con herramientas conservan el protocolo sin razonamiento de la integración anterior. El prefijo común se mantiene estable y el consumo muestra los tokens servidos por caché dentro de la entrada, sin volver a sumarlos. [Modo de razonamiento](https://api-docs.deepseek.com/guides/thinking_mode/) · [Caché de contexto](https://api-docs.deepseek.com/guides/kv_cache/)
- El contexto activo incorpora los turnos recientes y recupera intercambios anteriores según la consulta. Las herramientas permiten ampliar el estado sin enviar siempre el código completo. El chat archivado se conserva para consulta local y Nueva inicia un contexto vacío. Consola, registros e historial se consultan por ámbito.

Las pruebas de esta revisión usan transporte simulado y bloquean el transporte real de DeepSeek en pytest. Cubren migración, caché, seguimiento, mensajes de error, respuestas progresivas, propuestas, ejecución y permisos. La calidad de las respuestas y el consumo efectivo con el proveedor requieren una validación posterior autorizada.

## TukiTuki AI y ECALL

Esta sección documenta la entrega inicial de ECALL y TukiTuki AI. La revisión partió de `5120e0a`, la integración del equipo de la V3 anterior. La suite nativa de partida aprobó 126 pruebas. La entrega inicial aprobó 142 en Windows 11 x64, CPython 3.12 y Qt 6.12.1.

### Contratos y permisos

- `ProgramDraft.data` mantiene una imagen inicial de hasta 1024 bytes. El ensamblador expande las pseudoinstrucciones antes de codificar y resuelve etiquetas dentro de `.text` y `.data`. Los programas guardados anteriormente se cargan con DMEM inicial vacía.
- `Cpu` ejecuta `ecall` (`0x00000073`) y devuelve efectos de consola o una petición `ConsoleRequest` si falta la entrada. `SessionManager` conserva el PC y la instantánea en `WAITING`, publica la salida en WB y valida la entrada antes de continuar. El entorno tiene siete servicios educativos acotados a memoria y registros simulados. [ISA RISC-V](https://github.com/riscv/riscv-isa-manual) · [Convenciones de RARS](https://github.com/TheThirdOne/rars/wiki/Environment-Calls)
- `AssistantController` utiliza `SimulationFacade` para consultar una versión acotada del estado. Las acciones locales se validan y pasan a los controles compartidos por Qt. `prepare_tiku_action` prepara una acción ambigua para la aprobación del estudiante. El controlador comprueba la revisión antes de ejecutarla. `propose_tiles_preview` y `propose_assembly_preview` crean ediciones que se aplican mediante un botón y admiten deshacer. [Herramientas de DeepSeek](https://api-docs.deepseek.com/guides/tool_calls/)
- Consultivo conserva la sesión y sirve para consultas. Interactivo controla la ejecución, la vista y la edición reversible. Demostración guiada usa secuencias locales de suma o bucle y avanza con **Siguiente**. La secuencia termina al cancelar, cambiar el simulador, alcanzar un límite o llegar a una lectura.
- Se permite una solicitud simultánea. Los valores iniciales son 8 192 tokens de entrada estimados, 1 024 de salida, tres llamadas y dos herramientas por interacción, un reintento y 50 000 tokens diarios. Cada ejecución del agente se acota a 256 instrucciones y 30 segundos. Un resultado de herramienta admite hasta 2 048 caracteres. El presupuesto local incluye las solicitudes encadenadas y conserva el consumo al reiniciar. DeepSeek mantiene su propia facturación.
- El historial del chat es local y admite hasta 4 MiB por conversación. Se consultan hasta 160 mensajes recientes en el panel y la conversación completa en **Historial** cuando se supera ese umbral. La API recibe como máximo seis pares recientes y datos pertinentes de una simulación. La salida de la consola solo se consulta para una petición que mencione la consola. **Nueva** elimina la conversación local y conserva los contadores de consumo.

### Casos de aceptación

| Comprobación | Evidencia |
| --- | --- |
| Iniciar, pausar, detener y ejecutar hasta un PC | `test_tukituki.py` ejecuta los controles reales y verifica que «Ejecuta tres instrucciones» complete tres pasos exactos en el bucle. |
| Enfocar y mover la ALU | La escena cambia la posición del bloque, actualiza el trazado y el muestreo de paquetes y restaura el plano. Se verifica la identidad de la instantánea del procesador. |
| Entrada y salida | `test_ecall.py` cubre los siete servicios, el PC estable durante una lectura, los límites de DMEM, un entero fuera de rango, un terminador ausente y la publicación única por instrucción. El ejemplo de dos enteros imprime 17 con 25 y −8. |
| Ventanas y guía locales | La consola abre la lectura pendiente en pantalla completa. El panel flotante de TukiTuki AI se contrae y reutiliza su historial y el mensaje activo al cerrar y reabrir. |
| Edición y permisos | Se comprueban vistas previas nuevas y obsoletas, deshacer código, escrituras reversibles de registro y memoria, x0 inmutable y rechazo de acciones desconocidas. |
| Presupuesto, conectividad y Markdown | Se simulan el proveedor y sus errores. Agotar el presupuesto conserva la ejecución y los comandos locales. Se prueban cancelación, tablas Markdown, resaltado de ensamblador, copia y actualización progresiva del mensaje activo. |

### Revisión visual

Se compararon las tres áreas, los ocho bloques, quince buses, cuatro LED, etiquetas, paquetes e interacción por fases con el HTML v7 y el video del equipo. Se inspeccionaron además el selector de modos, la consola, las ventanas flotantes y el diálogo de consumo, con la paleta oscura del sistema simulada. Se corrigió la combinación de cifras oscuras sobre fondo oscuro en los campos numéricos de consumo.

| Elemento revisado | Contraste calculado |
| --- | ---: |
| Consola, salida | 15,19:1 |
| Consola, error | 9,90:1 |
| Selector de modo, valor | 11,87:1 |
| Chat, encabezado del agente | 11,87:1 |
| Código, comentario | 6,00:1 |
| Datapath, LED inactivo | 5,71:1 |

[Consola con la suma](../public/evidencias/v3_consola.png) · [Markdown y ensamblador en TukiTuki AI](../public/evidencias/v3_tukituki.png) · [Plano a pantalla completa](../public/evidencias/v3_pantalla_completa.png) · [Campos de consumo con la paleta oscura](../public/evidencias/v3_consumo.png)

### Comparación de rendimiento

Medianas de tres ejecuciones por versión en el mismo equipo. Se usaron CPython 3.12.14, Qt 6.12.1, una ventana de 1280 × 720 y transporte simulado para DeepSeek. El script mide tiempo de pared, CPU, memoria residente y señales de Qt. En el bucle con escritura en DMEM se procesan 625 lotes de 16 instrucciones, con eventos de Qt intercalados y sin esperar al temporizador. Cada ejecución utiliza un perfil local propio. [Cómo repetir el perfil](../scripts/README.md#perfil-de-la-interfaz-en-windows)

| Medición | Base `5120e0a` | V3 con TukiTuki AI |
| --- | ---: | ---: |
| Inicio de la ventana | 472,34 ms | 483,59 ms |
| Doce fases de la suma inicial | 106,95 ms | 104,46 ms |
| Procesar 10 000 instrucciones | 191,65 ms | 161,01 ms |
| CPU de la carga de 10 000 | 187,50 ms | 156,25 ms |
| Mediana de editar una ficha de 256 | 5,71 ms | 5,56 ms |
| Desplazar la tabla de memoria | 87,69 ms | 84,63 ms |
| Nueve redimensionamientos | 299,66 ms | 340,10 ms |
| Presentar 160 mensajes Markdown | 234,12 ms | 201,11 ms |
| Consulta simulada | 33,80 ms | 44,65 ms |
| RSS después de la carga | 179,82 MiB | 181,13 MiB |

Se reutilizaron señales inmutables de control, se calculó el fin del programa al ensamblar y se eliminaron escrituras y notificaciones repetidas durante la ejecución. Se agruparon las escrituras del historial del chat y se acotó la extracción de trazas para las herramientas. Los paquetes animados se conservaron. En 750 ms se contaron 76 pintados del plano en la base y 80 en esta revisión. La tasa de pintura depende del área que cambia y del calendario de eventos de Qt.

En la revisión actual aumentaron el inicio de la ventana y la secuencia de redimensionamientos. Las vistas incorporan los controles de consola y chat, y los reajustan al cambiar de tamaño. La memoria residente al finalizar la carga subió 1,31 MiB. En la ejecución real por `QTimer` se completaron 10 000 instrucciones en 10,610 s y la pausa se observó en 4,37 ms. Las mediciones corresponden a un equipo.

### Instalación y ejecutable

Se extrajo un ZIP del commit de código `dc4ccfc` en una carpeta sin entorno ni ejecutable. La comprobación inicial rechazó el intérprete incompatible del PATH. La opción `-InstalarPython` con uv 0.11.25 instaló CPython 3.12.13 x64 en `build/python`. `pip check` confirmó PySide6 y Shiboken6 6.12.1, pytest 9.2.0, PyInstaller 6.22.3 y sus hooks 2026.11.

En el paquete candidato de 55 263 546 bytes se comprobaron la suma inicial (`x3 = 12`, `PC = 0x000C`), la lectura de dos enteros y su suma (17) en pantalla completa, la ventana flotante de TukiTuki AI y el campo enmascarado de DeepSeek. Windows UI Automation ejecutó una copia del binario en una carpeta propia y con un PATH limitado a Windows. La prueba del proveedor usó respuestas simuladas. Para esta revisión queda sin verificar una conexión con clave real y una ejecución en un equipo distinto que carezca de Python.

SHA-256 del paquete candidato

~~~text
29d22c0484e29678222341e994e02be9b8265f3cc133875fd11a24b0529fa54e
~~~

## Versión 3

La base de comparación, `2c69d80`, reúne `main`, la guía desde ZIP y la primera revisión de paridad visual del equipo (`e7d1def`). La rama V3 incorporó también `ed4b9f9` y se actualizó a `main` en `ba1e3dd`, que ya incluye `4d1cb62`. El aporte del equipo reúne decodificación reutilizable, trazas detalladas bajo demanda, mejoras de sonido, animaciones de limpieza y fichas, actividad del tutor y ajustes del plano. Se conservó el control de la ejecución en la interfaz según RN-11. DeepSeek utiliza `deepseek-flash` y el esquema de las tres herramientas del contrato. [Reglas de la SRS](srs_simulador_rv32i_v0_8.md) · [Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)

### Contraste y fidelidad visual

Se compararon la interfaz nativa de Windows, el [prototipo HTML](tiku_prototipo_v7_simulador_rv32ir.html) y el video del equipo. Se revisaron la distribución en tres áreas, los ocho bloques, quince buses, cuatro LED, el flujo en IF, ID, EX y WB, el editor, los inspectores y la respuesta al redimensionar. Con la paleta oscura del sistema simulada se reprodujeron los textos claros sobre el fondo claro del selector y la confirmación oscura con texto poco legible. Se verificaron los controles visibles en el entorno nativo, incluidos el selector y sus estados, el menú **Más**, el diálogo al salir, la selección de archivos, los campos y el historial Markdown. La selección, la fase activa y la validación de metas emplean texto, iconos o contornos además del color.

| Par de colores comprobado | Contraste |
| --- | ---: |
| Texto `#0F172A` sobre `#FFFFFF` | 17,85:1 |
| Texto seleccionado `#FFFFFF` sobre `#1D4ED8` | 6,70:1 |
| Texto deshabilitado `#526176` sobre `#EDF2F7` | 5,60:1 |
| Etiqueta técnica `#A6B7CE` sobre `#0B1220` | 9,17:1 |
| Borde `#77879B` sobre `#FFFFFF` | 3,67:1 |
| Foco `#FBBF24` sobre la barra `#1E293B` | 8,76:1 |

Se calcularon las relaciones a partir de los colores definidos. Los objetivos de referencia son 4,5:1 para texto normal y 3:1 para texto grande y componentes gráficos relevantes. [Contraste de texto](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [Contraste de componentes](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

[Selector](../public/evidencias/v3_selector.png) · [Confirmación de salida](../public/evidencias/v3_confirmacion.png) · [Datapath en WB](../public/evidencias/v3_datapath.png) · [Markdown con respuesta simulada](../public/evidencias/v3_chat.png)

### Perfil antes y después

Prueba en Windows 11 x64 con Python 3.12.14 y Qt 6.12.1. Se usó `cProfile`, se contaron señales `dataChanged` y se registraron las regiones de pintura y la memoria residente. La carga intensiva ejecutó el mismo bucle con acceso a DMEM, en 625 lotes de 16 instrucciones e intercalando eventos Qt cada dos lotes. Se midió el procesamiento de esa carga sin las esperas del temporizador. La ejecución real por `QTimer` se comprueba por separado en la suite nativa.

| Medición | Base | V3 integrada |
| --- | ---: | ---: |
| Inicio de la ventana | 501,61 ms | 656,76 ms |
| Apertura de un programa | 54,40 ms | 64,34 ms |
| Cambio por los seis ejemplos | 456,21 ms | 431,48 ms |
| Doce pasos por fase | 121,52 ms | 136,36 ms |
| Procesamiento de 10 000 instrucciones | 9,00 s | 0,32 s |
| Tiempo de CPU en la carga intensiva | 8,28 s | 0,31 s |
| Filas de registros notificadas en la carga | 20 000 | 8 |
| Filas de memoria notificadas en la carga | 160 000 | 7 |
| Región de pintura de memoria en la carga | 16 402 050 px | 142 639 px |
| Memoria residente al finalizar la carga | 184,88 MiB | 174,83 MiB |
| Mediana de aplicar una edición en un programa de 256 fichas | 8,46 ms | 4,08 ms |
| Desplazamiento en la tabla de memoria | 244,64 ms | 152,19 ms |
| Secuencia de nueve redimensionamientos | 396,85 ms | 296,12 ms |
| Aplicar la paleta oscura simulada | 101,78 ms | 28,46 ms |
| Consulta simulada | 22,78 ms | 47,80 ms |
| Incorporar 160 mensajes al historial | 83,65 ms | 243,52 ms |

El perfil inicial concentró tiempo en los eventos del hilo gráfico, las notificaciones completas de tablas y la reaplicación de estilos a fichas. El carril actualiza los marcadores afectados. El plano reutiliza estilos y actualiza los buses que cambian. Durante la ejecución continua Qt agrupa actualizaciones, mientras que **Paso** y la pausa reflejan el estado en el momento de la interacción. En la muestra de 750 ms se contaron 81 pintados del plano en la base y 80 en V3, con los paquetes y pulsos activos. El historial con Markdown demanda más trabajo que el texto plano. En una consulta reproducida con 120 fragmentos se aplicaron seis actualizaciones al mensaje activo antes de su respuesta definitiva. El inicio y los avances por fase fueron más lentos en la pasada de la revisión integrada. Las cifras corresponden a un equipo y las pruebas de memoria cubren cargas acotadas.

### Tutor y programas personales

Se verificaron el presupuesto diario persistente, la conciliación con el consumo de la API, la reserva conservada tras cancelar, una solicitud a la vez, los límites de llamadas y reintentos, los duplicados, los errores y el rechazo de una acción remota sobre la CPU. El límite local se aplica al equipo. La cuenta de DeepSeek tiene su propio consumo. Las pruebas de V3 usan respuestas simuladas. El historial acepta listas, tablas, código y enlaces HTTPS abiertos al pulsarlos. La lectura local y los ejercicios existentes siguen disponibles con la conexión desactivada.

Se ejercieron crear, guardar, reabrir, duplicar, renombrar y eliminar. También se comprobó la cancelación, la advertencia sobre ediciones pendientes, la reapertura tras reiniciar el almacenamiento, la inmutabilidad de los ejemplos y el rechazo de enlaces duros y de directorios redirigidos en NTFS.

### Instalación y ejecutable desde un ZIP limpio

| Comprobación | Resultado en Windows 11 x64 |
| --- | --- |
| Intérprete ausente e incompatible | Con el `PATH` limitado a Windows, el script detectó que faltaba Python. Rechazó CPython 3.11.15 antes de crear el entorno. |
| Instalación opcional de Python | `-InstalarPython` con uv 0.11.25 descargó CPython 3.12.13 x64 a `build/python`. `pip check` confirmó las dependencias. |
| Instalación desde ZIP | Se extrajo el ZIP de la revisión integrada `e1a8bda` en una carpeta nueva. Windows PowerShell 5.1 creó `.venv` con CPython 3.12.13 e instaló los paquetes. |
| Suite con Qt nativo | **126 pruebas aprobadas** en 28,10 s. En modo Rápido, `QTimer` completó 10 000 instrucciones en 10,800 s y la pausa se confirmó en 3,91 ms. |
| Compilación | PyInstaller 6.22.3 generó `dist/TIKU.exe` de 55 188 574 bytes. Se verificaron `python312.dll`, la plataforma Qt de Windows, la traducción, los complementos multimedia y el backend TLS dentro del archivo. |
| Arranque y suma inicial | La acción `ejecutar` y el EXE aislado llegaron a **Finalizado**, con `Paso 3 / 3`, `x3 = 12` y `PC = 0x000C`. Windows UI Automation confirmó el campo de clave enmascarado. |

La prueba del EXE se hizo desde una carpeta que contenía solo el binario, con `PATH` limitado a Windows y sin usar el servicio remoto. La máquina de pruebas tenía Python instalado. La comprobación en un equipo distinto, sin Python y físicamente desconectado, queda fuera de la evidencia de esta ejecución.

SHA-256 de `dist/TIKU.exe`

~~~text
8c9fcb3fdbcbba20af122e9aaf5e7938193a4f58cfc6760da4fd0b9812e2da52
~~~

## Segunda fase

El desarrollo parte de `main` en `10c15cc`. La rama `feature/deepseek-tutor` incorpora las cuatro etapas del tutor descritas en la [SRS 0.8](srs_simulador_rv32i_v0_8.md) y el [contrato v1.6](contrato_de_arquitectura_y_api_interna_v1_6.md). La fase aprobó RF-17 a RF-20, RNF-12 y RNF-13 y las reglas RN-10 a RN-13.

| Comprobación en Windows 11 x64 | Resultado observado |
| --- | --- |
| Regresión de la versión de partida | 71 pruebas aprobadas en 15,04 s. |
| Suite de TIKU 1.1 con Qt nativo | 107 pruebas aprobadas en 22,00 s. |
| Ejecución rápida con QTimer | 10 000 instrucciones en 11,327 s. La pausa se confirmó en 8,21 ms. |
| Suite final desde el script de Windows | 109 pruebas aprobadas en 21,03 s. QTimer completó 10 000 instrucciones en 11,352 s y confirmó la pausa en 2,31 ms. |
| Fuente y paquete en Windows UI Automation | Salida Paso 3 / 3, estado Finalizado, `x3 = 12` y `PC = 0x000C`. La ejecución del paquete se hizo con PATH limitado a Windows. |
| Seis ejemplos del paquete | Finalizado en 3, 11, 4, 10, 5 y 6 pasos respectivamente, mediante Windows UI Automation. |
| Campo de clave en el paquete | Se abrió Tutor IA → Clave y Windows UI Automation identificó un campo de contraseña. |
| Comunicación con DeepSeek | Saldo disponible y respuestas auténticas de deepseek-flash desde el código y desde TIKU.exe. |

El paquete de esta prueba pesa **57 669 951 bytes**. La máquina de desarrollo ya tiene Python. La copia del ejecutable se abrió con PATH limitado y sin variables de configuración de Python. La evaluación en otro Windows sin Python ni red y las pruebas con estudiantes siguen pendientes.

SHA-256 de `dist/TIKU.exe`

~~~text
718f25128e4b6569ba9ea35e66559a429cb4b0af22447847caecfab93e2ea517
~~~

## Instalación y compilación desde el ZIP de GitHub

Se verificó el flujo de Windows desde un archivo de GitHub extraído sin entorno virtual ni ejecutable. Los 86 archivos del ZIP de la prueba coincidieron byte por byte con los del ZIP de main en b207a37.

| Comprobación | Resultado |
| --- | --- |
| Intérprete y terminal | Distribución oficial de CPython 3.12.10 de 64 bits y Windows PowerShell 5.1. |
| Instalar | El script creó .venv, descargó los paquetes de PyPI y pip check confirmó la instalación. PySide6 y Shiboken6 6.12.1, PyInstaller 6.22.3, pyinstaller-hooks-contrib 2026.11 y pytest 9.2.0. |
| Probar | 109 pruebas aprobadas en 19,24 s con la plataforma nativa de Qt. |
| Compilar | El script generó dist/TIKU.exe, de 54 947 970 bytes. El paquete incluye qwindows.dll, qschannelbackend.dll y los complementos multimedia de Windows y FFmpeg de Qt. |
| Abrir el EXE | Arrancó con el PATH limitado a Windows. La suma terminó en Paso 3 / 3 con x3 = 12 y PC = 0x000C. |

La prueba se hizo en Windows 11, con una extracción y un entorno virtual nuevos. Los comandos y las indicaciones para principiantes están en la [guía de instalación y uso](Guia_de_Uso_TIKU.pdf).

## Tutor IA con transporte simulado

| Requisito o regla | Prueba local |
| --- | --- |
| RF-17, RN-13 | El tutor se activa desde la base del constructor. Alterna entre compacto y ampliado, y conserva el historial tras borrado, limpieza global y devolución. |
| RF-18, CU-08 | Se verificó que las consultas a una instrucción, un diagnóstico o un paso se anclen a la instantánea, fase y versión inspeccionadas. Al navegar hacia atrás, el tutor recibe trazas hasta el paso elegido. |
| RF-19, CU-09, RN-10 a RN-12 | Los mocks prueban el rechazo de mnemónicos ajenos al catálogo y registros u operandos inválidos. El ensamblador verifica la vista previa. Descartar no cambia el borrador. Aceptar revalida la versión, inserta las fichas y permite deshacer. |
| RF-20 | Se probaron metas en registro y memoria, hasta tres pistas graduales y verificación mediante resultados de ejecución. |
| RNF-12 | Se probaron credenciales ficticias en memoria y DPAPI, retiro, sustitución, petición HTTPS al dominio único, cancelación, plazo total de 15 s y fallos de autenticación, saldo, red, frecuencia y formato. |
| RNF-13 | Se verificaron el máximo de seis intercambios, dos herramientas, memoria acotada y caché local. Las definiciones se identifican como Referencia local. |

Archivos de prueba `tests/test_deepseek_client.py`, `tests/test_tutor.py` y `tests/test_tutor_ui.py`. Las pruebas de solicitud inspeccionan un Qt QNetworkRequest con clave ficticia y simulan la respuesta del servidor. Las pruebas de escritorio usan controles Qt reales. El motor permanece disponible mientras una petición está activa.

## Ensayo con la API oficial de DeepSeek

El 9 de diciembre de 2026, la ejecución integral desde el código fuente obtuvo nueve respuestas HTTPS exitosas, incluida la comprobación de saldo. El servicio indicó el modelo deepseek-flash. La prueba se repitió después de ajustar el formato de los objetivos de los ejercicios y de mover la guía flotante para dejar libres los controles de la vista previa.

| Prueba | Resultado observado |
| --- | --- |
| Comprobar saldo | La API respondió e indicó saldo disponible. |
| Explicar paso | Se invocó get_simulator_detail en Escritura del tercer paso. La explicación identificó x3 = 12 y el PC 0x000C. [Captura de la consulta](../public/evidencias/07_deepseek_consulta.png) |
| Generación | Se invocó propose_tiles_preview. El ensamblador validó tres fichas y el borrador se conservó hasta la aceptación. La ejecución posterior confirmó x2 = 7, x3 = 5 y x5 = 12. [Captura antes de aceptar](../public/evidencias/08_deepseek_propuesta.png) |
| Ejercicio y pistas | El servicio devolvió una meta entera válida y tres pistas distintas. Comprobar confirmó el objetivo en el estado del motor. [Captura de la pista y la comprobación](../public/evidencias/09_deepseek_ejercicio.png) |
| TIKU.exe | Con PATH limitado a Windows, la compilación final admitió una clave en el campo enmascarado, confirmó saldo y respondió una consulta contextual auténtica. |

La [captura del campo vacío](../public/evidencias/05_configurar_deepseek.png) documenta la configuración. La [referencia local](../public/evidencias/06_referencia_local.png) se obtuvo sin consulta al proveedor. El [diagrama editable](../public/diagramas/tutor_deepseek.svg) presenta la fachada y el flujo de la vista previa.

## Resultados de la línea base TIKU 1.0

### Resultados del 8 de diciembre de 2026

Windows 11 26H2 de 64 bits, compilación 26300, Intel Core i9-14900HX, Python 3.12.14, Qt 6.12.1, pytest 9.2.0 y PyInstaller 6.22.3.

| Comprobación | Resultado observado |
| --- | --- |
| Suite nativa Windows (pytest -v -s) | 71 aprobadas en 15,85 s. |
| Ejecución automática con QTimer | 10 000 instrucciones en 10,828 s. El bucle dejó x1 = 5000 y la sesión pausó al alcanzar el límite. |
| Pausa automática solicitada por el usuario | 4,94 ms desde el clic hasta confirmar En pausa. El contador quedó estable después de la pausa. |
| Animación de paquetes durante WB | 41 eventos de pintado en 0,6541 s, equivalentes a 61,16 actualizaciones/s en la muestra. Se midió la vista Qt durante un caso, con ventana de 1280 × 720 unidades lógicas y escala 1,5. |
| Ejecutable generado | TIKU.exe, 57 510 872 bytes. Se abrió con PATH limitado a los directorios de Windows y ejecutó la suma con UI Automation. Finalizó en Paso 3/3 con x3 = 12, PC = 0x000C y guía de WB. |
| Contraste del texto de las fichas | Contraste calculado de 5,02:1 a 6,29:1 sobre los extremos claros de los cinco degradados. |

SHA-256 de dist/TIKU.exe

~~~text
638908d91d416e98704b199a36bc21517bcbc8e728e23dbe15810d49a7ce99b4
~~~

### Cobertura

| SRS 0.8 | Verificación |
| --- | --- |
| RF-01 | test_ui comprueba inserción, ranura, reordenamiento, devolución AABB, borrado, limpieza mantenida y deshacer. |
| RF-02 a RF-05 | test_core, test_storage y test_ui cubren ejemplos inmutables, archivos .s, vista de máquina, diagnósticos, inicialización y persistencia. |
| RF-06 a RF-11 | test_session y test_ui verifican cuatro fases, PC sincronizado, pausa, reinicio, equivalencia por lotes, errores atómicos y límite automático. Una prueba nativa adicional reprodujo IF, ID, EX y WB y comprobó que la instantánea se conservara. |
| RF-12 a RF-15 | Las pruebas Qt recorren ocho bloques y cuatro LED, zoom/pan, pantalla completa, guía, filtro, bases y ampliación. test_session comprueba las 256 trazas. |
| RF-16 | El motor sintetiza PCM para gestos, lanzamientos y llegadas. Queda pendiente la evaluación auditiva en los equipos del aula. |
| RNF-02, 03 y 07 | Se ejecutaron inspecciones a 1280 × 720, controles de teclado, foco, contraste de fichas y una muestra de pintado. La validación de accesibilidad y fluidez por dispositivo queda abierta. |
| RNF-05, 06, 08, 09 y 11 | Se comprobaron semántica y codificación, presupuesto de tiempo, núcleo independiente de Qt, catálogo único y estado coherente. |
| RNF-01, 04 y 10 | Pendientes la prueba con estudiantes y la ejecución de los seis ejemplos del paquete en un Windows limpio, con la red desactivada y sin Python instalado. |
| RF-17 a RF-20, RNF-12 y RNF-13 | Requisitos del tutor incorporados durante la fase 2. |

### Resultados de los ejemplos

Se observaron los mismos estados arquitectónicos finales con Paso y Ejecutar.

| Ejemplo | Instrucciones | PC final | Resultado |
| --- | ---: | --- | --- |
| Suma de enteros | 3 | 0x000C | x3 = 12 |
| Aritmética y lógica | 11 | 0x002C | x3…x11 = 3, 2, 7, 5, 0, 11, 1, 6, 3 |
| Memoria little-endian | 4 | 0x0010 | x6 = 291, bytes 23 01 00 00 en 0x1004 |
| Bucle con contador | 10 | 0x0010 | x1 = 0, x2 = 3 |
| Bifurcación condicional | 5 | 0x001C | x3 = x4 = 1 |
| Subrutina y retorno | 6 | 0x0018 | x1 = 4, x5 = 9, x6 = x7 = 10 |

### Referencias y decisiones de implementación

- La SRS 0.8 y el contrato v1.6 sustituyen el editor de texto y el paso por instrucción del primer avance. El constructor produce un listado de solo lectura y Paso recorre una fase por clic. El motor confirma la instrucción al crear la traza. El PC visible conserva el origen hasta WB.
- Se respetaron las coordenadas de los ocho bloques y de los 15 buses del prototipo v7. El tamaño de la guía sigue los 500 × 92 del contrato y de la SRS. La guía visual menciona también 510 × 92.
- El prototipo muestra una demostración del tutor en el constructor. La línea base implementó la guía determinista. La fase 2 integra el tutor permanente en la misma área. El audio se sintetiza con Qt Multimedia en lugar de Web Audio.
- El video de referencia dura 44,20 s. La secuencia muestra ejecución de memoria, devolución de una ficha, carga de limpieza, borrado y arrastre, suma fase por fase y retorno de una subrutina. El canal de audio presenta ráfagas y tonos asociados a esas acciones.
- Las [capturas de suma](../public/evidencias/01_suma_escritura.png), [memoria](../public/evidencias/02_memoria_inspector.png) y [arrastre](../public/evidencias/03_constructor_arrastre.png) se tomaron de la aplicación Qt. Los [diagramas SVG](../public/diagramas) conservan sus formas y textos editables.

Los comandos de instalación, pruebas y compilación están en el [README](../README.md).
