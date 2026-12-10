# Especificación de Requisitos de Software (SRS) – TIKU (*Tiny Instructions, Knowledge Unlocked*)

> La revisión V3 amplía RF-17 a RF-20 con comandos, propuestas y demostraciones de TukiTuki AI. RF-06 a RF-15 incorporan ECALL, la consola y controles en la vista completa. La aprobación explícita de RN-11 se aplica a las propuestas de código y a las acciones ambiguas entregadas por DeepSeek. Las acciones inequívocas solicitadas por el estudiante se validan antes de ejecutarse. [Alcance y evidencia de V3](validacion.md#tukituki-ai-y-ecall)

**Producto:** TIKU — Simulador Educativo de Procesador RISC-V (RV32I)  
**Versión:** 0.8 (Sincronizada con **Prototipo v7 — Fuente de Verdad**: datapath planar `960×356` sin cruces de líneas con zoom/pan y pantalla completa, inspector emergente de 8 bloques y 4 señales LED, tarjeta guía paso a paso offline arrastrable con PC sincronizado en Fase 4, audio procedimental de paquetes vivos, panel de registros ampliable y física de caída/resorte al limpiar o soltar fichas)  
**Institución:** Universidad Nacional de Ingeniería (UNI) · FIIS · Arquitectura del Computador II  
**Autores:** Grupo 1 (Tom Jordan Pérez López, Ricardo Gaspar Reyes Campos, Jonathan Gadiel Leon Cruz, José Antonio Arredondo Tomairo, Zhaid Genaro Candia Usca)  
**Docente:** Jorge Zenon Leiva Povis  
**Base de estructura:** IEEE 29148 / IEEE 830 adaptada a proyecto universitario.

## Convenciones del documento
- **Identificadores**: `RF-XX` (Requisito Funcional), `RNF-XX` (Requisito No Funcional), `RN-XX` (Regla de Negocio / Arquitectura RV32I), `CU-XX` (Caso de Uso).
- **Prioridad**: `OBLIGATORIO` (indispensable para v1.0 offline) o `DESEABLE` (ampliación progresiva sujeta a aprobación y cronograma).
- **Estado de decisión**:
  - `[ESTABLECIDO]`: aprobado en el Informe Primer Avance o consolidado en el Prototipo v7 (fuente de verdad).
  - `[PROPUESTA]`: funcionalidad nueva en evaluación (Tutor IA conectado BYOK); **no constituye requisito definitivo hasta aprobación del equipo**.
  - `[PENDIENTE DE VALIDACIÓN]`: aspecto técnico que requiere prueba de viabilidad antes de comprometerlo.
- **Verificación**: `PRUEBA`, `DEMOSTRACIÓN`, `INSPECCIÓN`.

## 1. Introducción y propósito

Este documento especifica los requisitos de **TIKU** (*Tiny Instructions, Knowledge Unlocked*), simulador educativo de procesador RISC-V basado en **RV32I**. Establece la línea base verificable de la versión 1.0 offline (conforme al Informe Primer Avance y validada en el **Prototipo v7**) y documenta de forma separada la propuesta de incorporación progresiva de un **Tutor IA especializado en RV32I** integrado y permanente en el constructor de programas.

## 2. Alcance del producto

- **Núcleo v1.0 `[ESTABLECIDO]`**: aplicación de escritorio para Windows (64 bits), local y sin conexión, que simula un núcleo secuencial entero **RV32I** (18 instrucciones reales, 32 registros `x0–x31`, 256 instrucciones en `0x0000–0x03FF`, 1 KiB de datos *little-endian* en `0x1000–0x13FF`), con construcción táctil por fichas (*juicy drag & drop*, caída suave al soltar fuera o en caja, limpieza en cascada con reacomodo elástico FLIP y deshacer reversible), biblioteca interna + importación `.s` ($\le 64	ext{ KiB}$, sin exportación), camino de datos planar `960×356` sin cruces de cables con zoom/arrastre y vista a pantalla completa, inspector emergente para los 8 bloques y las 4 señales LED de control, guía paso a paso 100 % offline en tarjeta flotante arrastrable, panel de registros ampliable, contraste `antes → después`, audio procedimental táctil y de paquetes vivos, e historial de 256 pasos.
- **Extensión asistida `[PROPUESTA]`**: tutor IA permanente integrado en la base del constructor (estados compacto/expandido, sin chatbot flotante ni menú lateral), habilitado solo si el usuario ingresa su propia clave de DeepSeek (BYOK), capaz de explicar instrucciones y trazas, consultar el estado real del simulador y proponer secuencias de fichas validadas por el motor y sujetas a aprobación explícita del usuario.

## 3. Objetivos del sistema

- **OBJ-01** `[ESTABLECIDO]`: Permitir que estudiantes sin entrenamiento previo construyan, gestionen o carguen un programa RV32I válido de forma intuitiva y reversible, sigan cada instrucción fase por fase con explicaciones locales sin lenguaje críptico, contrasten los cambios `antes → después` e inspeccionen cada bloque o señal de control.
- **OBJ-02** `[ESTABLECIDO]`: Garantizar 100 % de fidelidad sintáctica y semántica respecto a RV32I en las 18 instrucciones y en los 6 programas de verificación.
- **OBJ-03** `[ESTABLECIDO]`: Mantener desacoplamiento total entre el motor (`core/`), la GUI (`ui/`) y cualquier servicio opcional (`assistant/`).
- **OBJ-04** `[PROPUESTA]`: Acompañar la comprensión y construcción de programas mediante tutoría progresiva siempre disponible, sin reemplazar el motor de simulación ni el razonamiento del estudiante.

## 4. Tipos de usuarios y características `[ESTABLECIDO]`

- **Estudiante introductorio**: sin experiencia previa en ensamblador; necesita construir y corregir programas sin errores tipográficos, avanzar fase por fase con explicaciones simples offline en cada clic y consultar qué hace cada bloque o señal LED.
- **Estudiante universitario de Arquitectura de Computadores**: requiere rigor en `x0–x31`, complemento a dos de 32 bits, `Hex/Dec/Bin`, *little-endian*, señales de control (`RegW`, `MemR`, `MemW`, `Br/J`), zoom sobre buses y control de flujo (`jal`/`jalr`).
- **Docente**: proyecta el camino de datos planar en pantalla completa o con zoom interactivo, inspecciona bloques/señales en vivo, amplía la tabla de registros/memoria, carga ejemplos y recorre el historial de pasos en clase.

## 5. Restricciones técnicas

- **Plataforma y stack** `[ESTABLECIDO]`: Windows 10/11 (64 bits), Python 3, PySide6 (`QGraphicsView`, `QTimer`, `QVariantAnimation`), empaquetado único `TIKU.exe` vía PyInstaller, operable 100 % sin conexión.
- **Desacoplamiento** `[ESTABLECIDO]`: `core/` usa solo biblioteca estándar de Python (cero PySide6, cero red, cero IA).
- **Comunicación IA opcional** `[PROPUESTA · PENDIENTE DE VALIDACIÓN]`: peticiones HTTPS asíncronas a la API de DeepSeek mediante `PySide6.QtNetwork.QNetworkAccessManager` (sin SDKs pesados ni bloqueo del hilo GUI) y *tool calling* condicionado a la compatibilidad verificada del modelo seleccionado.

## 6. Requerimientos funcionales

### A. Núcleo del simulador v1.0 `[ESTABLECIDO]`
- **RF-01 · Catálogo, constructor táctil (*juicy*) y gestión reversible de fichas RV32I** · `OBLIGATORIO` · `DEMOSTRACIÓN`:
  - Biblioteca categorizada con las 18 instrucciones reales de RV32I; inserción por clic o arrastre fluido con ficha flotante viva, ranura magnética con dirección `PC` proyectada y aterrizaje elástico.
  - Al soltar una ficha sobre la caja de herramientas (devolución por contacto AABB o cancelación de ficha nueva) o fuera de la pista, la ficha cae suavemente con inclinación y desvanecimiento progresivo.
  - Eliminación lúdica y reversible mediante: (a) control inline en *hover* (`🧹`) con **Borrador interactivo** (clic o barrido línea por línea con múltiples salidas seguras: `✓ Salir borrador`, barra inline `Salir (Esc)`, tecla `Esc`, clic derecho o cambio de acción) y **Limpiar todo** protegido por pulsación mantenida ($pprox 850	ext{ ms}$) cuyas filas caen suavemente de abajo hacia arriba mientras el recuadro inferior de pista se reacomoda con inercia elástica amortiguada; (b) **devolución a la caja de herramientas** por colisión AABB; y (c) **Deshacer** (`↶`, `Ctrl+Z` y acción en *toast*, mínimo 30 estados).
- **RF-02 · Biblioteca interna, ejemplos e importación `.s`** · `OBLIGATORIO` · `DEMOSTRACIÓN`: 6 ejemplos precargados inmutables/clonables, gestión interna de «Mis programas» sin exportación externa y acción secundaria de importar `.s` locales ($\le 64	ext{ KiB}$, $\le 256$ instrucciones) como fichas.
- **RF-03 · Vista sincronizada de ensamblador RV32I** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Código ensamblador de solo lectura generado 1:1 desde las fichas con líneas, direcciones, palabra de 32 bits y resaltado cruzado sincronizado con la fase activa del `PC`.
- **RF-04 · Validación preventiva y ensamblado en dos pasadas** · `OBLIGATORIO` · `PRUEBA`: Validación en vivo de rangos/etiquetas y ensamblado de dos pasadas con diagnósticos precisos.
- **RF-05 · Preparación e inicialización de la CPU** · `OBLIGATORIO` · `PRUEBA`: Carga en `0x0000–0x03FF`, `PC = 0x0000`, registros y 1024 bytes de datos en `0`.
- **RF-06 · Ejecución paso a paso por fase («Paso»)** · `OBLIGATORIO` · `PRUEBA`: Cada clic en `Paso` (o en la flecha `›` de la tarjeta guía) avanza determinísticamente **una fase** (`1. Búsqueda → 2. Decodificación → 3. Ejecución/Mem → 4. Escritura y PC → siguiente instrucción`), sin conmutadores confusos en la barra superior.
- **RF-07 · Ejecución continua equivalente a «Paso»** · `OBLIGATORIO` · `PRUEBA`: Ejecución en bloques de hasta 16 instrucciones con `QTimer` produciendo el mismo estado final que `Paso`.
- **RF-08 · Pausar, reanudar, reiniciar y auto-preparación** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Control limpio de sesión y auto-preparación desde `Borrador` (desactivando automáticamente el modo borrador si estaba activo).
- **RF-09 · Selección directa de fases y reproducción animada** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Velocidad ajustable (`Lento/Normal/Rápido`), clic directo sobre las 4 píldoras de fase para inspeccionar cualquier etapa del paso actual y botón `↻ Reproducir fases`.
- **RF-10 · Detección de errores y parada controlada** · `OBLIGATORIO` · `PRUEBA`: Errores de alineación/rango/salto detienen sin mutar estado; fin normal al cierre del código y pausa a los 10 000 pasos automáticos.
- **RF-11 · Visualización del PC sincronizada por fase** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Durante las fases 1 a 3 el `PC` visible corresponde a la instrucción en curso (`pc_before`), y en la fase 4 (Escritura) se actualiza visiblemente a `pc_after` en el bloque `PC` del diagrama, en el dock inferior (resaltado en esmeralda), en el indicador `▶ PC` del carril de fichas y en la vista de ensamblador.
- **RF-12 · Inspector de registros (`x0–x31`) y panel ampliable** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Formato `Hex/Dec/Bin`, filtro `Solo usados`, candado en `x0`, delta `antes → después` y botón **Ampliar / Restaurar** para expandir el panel de Registros y Memoria a altura completa dentro del Área 3.
- **RF-13 · Inspector de memoria (`0x1000–0x13FF`)** · `OBLIGATORIO` · `DEMOSTRACIÓN`: Palabras alineadas a 4 bytes y sus 4 bytes *little-endian* visibles en paralelo con los registros.
- **RF-14 · Diagrama planar interactivo (`960×356`) sin cruces, zoom/pan e inspector de bloques y señales** · `OBLIGATORIO` · `DEMOSTRACIÓN`:
  - Escena `QGraphicsView` planar sobre fondo técnico oscuro sin ningún cruce ni solapamiento de cables (corredor superior de saltos, bypass de ALU por debajo de Memoria de Datos, lazo inferior de Write-Back y etiquetas de bus discretas).
  - Controles reales de **zoom (`−` / `100%` / `+` y rueda del mouse hasta 260 %)**, arrastre (*pan*) y botón de **pantalla completa** (`Esc` para salir).
  - **Inspector emergente interactivo** al hacer clic sobre cualquiera de los **8 bloques** (`MUX PC`, `PC`, `Mem. Instrucciones`, `Unidad de Control`, `Banco de Registros`, `ALU`, `Mem. Datos`, `MUX WB`) o sobre cualquiera de las **4 señales LED** (`RegW`, `MemR`, `MemW`, `Br/J`), mostrando su función y estado en vivo (`ACTIVA (1)` / `INACTIVA (0)`). En reposo, la Unidad de Control muestra el estado técnico `Decodificador · En espera`.
  - Animación escalonada por saltos (*hops*) de paquetes que viajan estrictamente por el interior del bus (`8 %–90 %`) y se absorben en el bloque destino con pulso luminoso sin tapar textos.
- **RF-15 · Guía paso a paso offline en tarjeta flotante arrastrable e historial de 256 pasos** · `OBLIGATORIO` · `DEMOSTRACIÓN`:
  - Narración determinista 100 % offline en español claro (sin emojis) que cubre las 18 instrucciones RV32I y sus casos particulares (`x0`, *little-endian*, saltos tomados/no tomados, subrutinas).
  - Tarjeta de **tamaño fijo** (`500×92 px`), **libremente arrastrable** por la pantalla y visible **únicamente al pulsar `Paso`** (oculta al inicio, al reiniciar y durante `Ejecutar`, sin provocar saltos de layout ni cubrir el diagrama). Incluye flechas `‹` / `›`, 4 indicadores de fase y actualización de contenido en sitio sin redibujar el contenedor; conmutador discreto `Guía` en la cabecera del procesador.
  - Navegación `‹ Paso N / M ›` en el dock inferior sobre los últimos 256 pasos confirmados.
- **RF-16 · Motor de audio procedimental táctil y de paquetes vivos** `[ESTABLECIDO / DESEABLE]` · `DESEABLE` · `DEMOSTRACIÓN`: Síntesis procedimental con compresor dinámico, ruido filtrado y desbloqueo automático en el primer gesto, cubriendo interacciones de interfaz (`hover`, `uiClick`, `param`, `pickup`, `tick`, `snap`, `remove`, `scrub`, `suction`, `charge` ascendente, `sweep`, `undo`, `runStart`, `pause`, `reset`, `save`, `tutor`, `done`, `err`) y **sonidos distintivos de lanzamiento y aterrizaje por tipo de paquete y bloque hardware** (`addr`, `ctrl`, `op1`/`op2`, `mem`, `wb`, `branch`), con botón de silencio inmediato (`🔊/🔇`).

### B. Tutor IA integrado y permanente en el constructor `[PROPUESTA · DESEABLE]`
- **RF-17 · Panel embebido y permanente del Tutor IA (compacto / expandido)** `[PROPUESTA]` · `DESEABLE` · `DEMOSTRACIÓN`: Integrado permanentemente en la base del Área 2 sin ventanas flotantes ni menús laterales; activado con clave DeepSeek (BYOK) y protegido ante cualquier acción de borrado o limpieza del programa.
- **RF-18 · Consulta contextual del simulador y explicación RV32I** `[PROPUESTA]` · `DESEABLE` · `DEMOSTRACIÓN`: Permite explicar instrucciones (priorizando referencia local en caché), analizar la última ejecución y diagnosticar errores usando únicamente datos reales del motor (`PC`, programa, registros/memoria relevantes, `StepTrace`, `Diagnostic`).
- **RF-19 · Propuesta validada y vista previa controlada de fichas** `[PROPUESTA]` · `DESEABLE` · `PRUEBA`: Ante un objetivo en lenguaje natural, el tutor genera una propuesta estructurada de fichas RV32I que el motor valida obligatoriamente antes de mostrarse como vista previa en el constructor; solo se inserta tras aprobación explícita del usuario (*Aceptar e insertar* / *Descartar*).
- **RF-20 · Ejercicios guiados y pistas progresivas** `[PROPUESTA · Etapa 4]` · `DESEABLE` · `DEMOSTRACIÓN`: Generación opcional de ejercicios básicos sobre las 18 instrucciones y pistas escalonadas sin resolver automáticamente la tarea. *(Candidato a post-v1.0).*

## 7. Requerimientos no funcionales

| ID | Atributo | Criterio verificable | Estado / Prioridad | Verificación |
| :---: | :--- | :--- | :---: | :---: |
| **RNF-01** | Usabilidad | $\ge 4/5$ estudiantes sin entrenamiento previo completan el ejemplo de suma, recorren las 4 fases con `Paso` y corrigen una ficha errónea en $\le 3$ min sin ayuda. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-02** | Claridad visual y estabilidad | A $1280 	imes 720	ext{ px}$, las 3 áreas son legibles sin cruces de cables, sin saltos de layout al mostrar la tarjeta guía y con zoom/ampliación operativa en diagrama y registros. | `[ESTABLECIDO]` `OBLIGATORIO` | `DEMOSTRACIÓN` |
| **RNF-03** | Accesibilidad (WCAG 2.2) | Operación completa por teclado (`Tab`, `Esc`, `Ctrl+Z`) con foco visible, contraste $\ge 4{,}5:1$ y etiquetas textuales claras sin depender de emojis. | `[ESTABLECIDO]` `OBLIGATORIO` | `INSPECCIÓN` |
| **RNF-04** | Compatibilidad offline | En Windows 64 bits sin Python y sin red, `TIKU.exe` ejecuta los 6 ejemplos, la guía paso a paso y el inspector de bloques sin fallos. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-05** | Precisión RV32I | Cobertura unitaria de las 18 instrucciones, `x0`, complemento a dos, saltos y alineación. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-06** | Rendimiento y respuesta | 10 000 pasos continuos en $\le 20	ext{ s}$; respuesta a `Pausar` en $\le 200	ext{ ms}$. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-07** | Fluidez (*juicy feeling*) | Física de arrastre, caída/reacomodo elástico, zoom/pan y paquetes animados fluidos ($\ge 30$ FPS, objetivo 60 FPS) sin bloquear el hilo de Qt. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-08** | Modularidad | Pruebas de `core/` ejecutan solo con biblioteca estándar de Python. | `[ESTABLECIDO]` `OBLIGATORIO` | `INSPECCIÓN` |
| **RNF-09** | Extensibilidad | Catálogo tipado único de mnemónicos/formatos. | `[ESTABLECIDO]` `OBLIGATORIO` | `INSPECCIÓN` |
| **RNF-10** | Aprendizaje | Tras revisar las 4 fases de `add` con la guía offline, $\ge 4/5$ participantes identifican operandos, ALU, señales y destino. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-11** | Consistencia de estado | `PC` (por fase), registros, memoria, inspector y traza pertenecen a la misma versión de programa y paso confirmado. | `[ESTABLECIDO]` `OBLIGATORIO` | `PRUEBA` |
| **RNF-12** | Seguridad BYOK y degradación offline | Ninguna clave embebida en `TIKU.exe`; peticiones IA 100 % asíncronas ($	ext{timeout} \le 15	ext{ s}$), cancelables y con degradación limpia sin red. | `[PROPUESTA]` `OBLIGATORIO` *(si se implementa IA)* | `PRUEBA` |
| **RNF-13** | Eficiencia de contexto y caché IA | Límite de historial enviado ($\le 6$ turnos), memoria enviada solo para direcciones no nulas o rango consultado, caché local de definiciones RV32I y máximo 2 llamadas encadenadas por consulta. | `[PROPUESTA]` `OBLIGATORIO` *(si se implementa IA)* | `PRUEBA` |

## 8. Reglas de negocio y restricciones

### A. Arquitectura RV32I `[ESTABLECIDO]`
- **RN-01 a RN-09**: `x0` siempre `0` (`lw x0` valida acceso), 32 bits módulo $2^{32}$ y complemento a dos, mapa `0x0000–0x03FF` y `0x1000–0x13FF` *little-endian* alineado a 4 bytes, rangos exactos de inmediatos (`[-2048, 2047]`, `lui` `[0, 0xFFFFF]`), `sll`/`srl` con `rs2[4:0]`, `jalr` limpiando bit 0, fin normal al final del código, límite de 10 000 pasos y prohibición de pseudoinstrucciones.

### B. Gobernanza y permanencia del Tutor IA `[PROPUESTA / ESTABLECIDO EN UX]`
- **RN-10 · Prohibición de ejecución de código generado**: el sistema nunca ejecuta código Python generado por el modelo.
- **RN-11 · Prohibición de mutación directa**: el tutor nunca altera `PC`, registros, memoria ni el carril de fichas; solo propone cambios que pasan por `core/` y aprobación explícita del usuario.
- **RN-12 · Autoridad exclusiva del motor**: la validez de una instrucción y los resultados numéricos de una ejecución los determina exclusivamente `core/`, nunca el modelo de lenguaje.
- **RN-13 · Permanencia e inviolabilidad del Tutor IA**: ninguna mecánica de eliminación, limpieza masiva (*Limpiar todo*), borrador interactivo ni devolución por arrastre puede eliminar, ocultar, arrastrar, deshabilitar o borrar el historial del Tutor IA. Su contenedor en la base del Área 2 es permanente en toda la sesión.

## 9. Casos de uso principales

| ID | Caso de uso | Estado | Resultado esperado | Requisitos |
| :---: | :--- | :---: | :--- | :--- |
| **CU-01 a CU-07** | Construir con fichas táctiles, gestionar biblioteca/importar `.s`, recorrer fases con `Paso` y guía arrastrable offline, ejecutar/pausar, inspeccionar bloques/señales LED y `Hex/Dec/Bin` (con panel ampliable), reiniciar y diagnosticar errores. | `[ESTABLECIDO]` | Cobertura completa del flujo offline del Informe Primer Avance consolidado en el Prototipo v7. | `RF-01` a `RF-16` |
| **CU-08** | Consultar al Tutor IA sobre una instrucción o ejecución | `[PROPUESTA]` | Con clave BYOK activa, el estudiante pregunta desde la base del Área 2 y recibe explicación contextual basada en `CpuSnapshot` y `StepTrace`. | `RF-17`, `RF-18`, `RNF-12` |
| **CU-09** | Construir programa asistido con vista previa de fichas | `[PROPUESTA]` | El estudiante describe un objetivo; el tutor propone fichas, `core/` las valida y el usuario decide *Aceptar e insertar* o *Descartar*. | `RF-19`, `RN-11`, `RN-12` |
| **CU-10** | Eliminar, limpiar y deshacer fichas de forma lúdica | `[ESTABLECIDO]` | El estudiante borra línea por línea con el Borrador, devuelve fichas al tocar Área 1 (con caída suave) o mantiene pulsado *Limpiar todo* (caída en cascada + reacomodo elástico), pudiendo revertir con `↶`/`Ctrl+Z` mientras el Tutor IA permanece intacto. | `RF-01`, `RF-16`, `RN-13` |

## 10. Criterios de aceptación y verificación

- **Línea base v1.0 `[ESTABLECIDO]`**: los 6 ejemplos de verificación (Informe Primer Avance, Sec. 3.4.2), consistencia visual–textual–motor (incluyendo `PC` sincronizado en Fase 4), pruebas unitarias `pytest` de las 18 instrucciones, 10 000 pasos en $\le 20	ext{ s}$, arranque offline de `TIKU.exe` y verificación UX del diagrama planar sin cruces, zoom/pan, inspector de 8 bloques y 4 señales LED, tarjeta guía arrastrable sin saltos de layout, caídas suaves y reversibilidad `Ctrl+Z`.
- **Extensión IA `[PROPUESTA]`**:
  - Pruebas automatizadas con *mocks* de red: respuesta sin clave, sin conexión, error `401`/`429`, *timeout* y rechazo automático de propuestas con instrucciones fuera de las 18 permitidas o inmediatos fuera de rango.
  - Verificación de invariantes (`RN-11` y `RN-13`): ninguna propuesta altera `ProgramDraft` sin clic del usuario y ninguna acción de limpieza afecta al Tutor IA.

## 11. Planificación y priorización por etapas `[PROPUESTA]`

| Etapa | Alcance | Prioridad / Versión | Justificación |
| :--- | :--- | :---: | :--- |
| **Etapa 0 (Núcleo v1.0)** | Simulador RV32I completo offline conforme al **Prototipo v7** (`core/`, `storage/`, `app/`, `ui/` con diagrama planar `960×356` + zoom/pan, inspector de bloques/LEDs, guía paso a paso arrastrable offline, audio procedimental de paquetes vivos, panel de registros ampliable, 6 ejemplos, `TIKU.exe`). | **`OBLIGATORIO` (v1.0)** | Garantiza el 100 % de los entregables evaluados del curso con UX de referencia y sin dependencias externas. |
| **Etapa 1 + 2 (Tutor contextual)** | Panel embebido permanente en Área 2 (compacto/expandido), BYOK DeepSeek, base de conocimiento local RV32I e inyección de contexto real (`PC`, programa, registros/memoria relevantes, última traza/error). | **`DESEABLE` (v1.1)** | Aporta alto valor pedagógico con complejidad acotada. |
| **Etapa 3 (Constructor asistido)** | Propuestas estructuradas de fichas (`propose_tiles_preview`), validación obligatoria por `core/` y vista previa interactiva (*Aceptar e insertar / Descartar*). | **`DESEABLE` (v1.2)** | Diferenciador potente sujeto a validación real de *tool calling* en DeepSeek. |
| **Etapa 4 (Ejercicios y pistas)** | Generación de ejercicios básicos, pistas progresivas y comprobación automática de objetivos. | **Ampliación futura** | Posponer hasta estabilizar Etapas 0–3. |

## 12. Exclusiones y decisiones pendientes de validación

### Exclusiones `[ESTABLECIDO]`
Pipeline, caché, memoria virtual, periféricos, interrupciones, modelos 3D, editor de texto libre, exportación `.s`, modo oscuro global del área de trabajo (el plano técnico oscuro se limita al diagrama del procesador, tarjeta guía, inspector y consola ensamblador), emojis decorativos en explicaciones técnicas, arquitectura multiagente, sistemas RAG complejos, claves API embebidas y ejecución de código Python generado por IA.

### Decisiones técnicas `[PENDIENTE DE VALIDACIÓN]`
1. Compatibilidad y estabilidad real de *tool calling* / salidas JSON estrictas en el modelo seleccionado de DeepSeek (`deepseek-chat`).
2. Presupuesto de latencia y límite de tokens por consulta para mantener fluidez en aula.
3. Confirmación del equipo sobre si la entrega final del curso cierra en **Etapa 0** (offline puro), **Etapa 0 + 1–2** o incluye **Etapa 3**.
