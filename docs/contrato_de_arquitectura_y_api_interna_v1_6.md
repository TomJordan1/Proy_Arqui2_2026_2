# TIKU — Contrato de Arquitectura y API Interna (Python 3 ↔ PySide6)

> Para mantener el programa y empaquetar la entrega, consulta primero la implementación que se describe a continuación. Las secciones numeradas conservan el contrato de la línea base v1.0 y su propuesta original de tutor.

## Implementación de la entrega

`app/main.py` compone la aplicación. `create_window()` instancia `ProgramRepository`, `SessionManager`, `AssistantController`, `MainWindow` y `ProceduralAudioEngine`. Una `SimulationFacade` entrega vistas al asistente. `SimulatorActions` usa los mismos controles y la misma sesión que la acción manual. [Código de inicio](../app/main.py)

~~~mermaid
flowchart TD
  Main["app/main.py · create_window"]
  Window["MainWindow · editor, consola e inspectores"]
  Session["SessionManager · borrador y ejecución"]
  Cpu["Cpu · ensamblador · traces"]
  Data["DatapathView · PacketAnimator"]
  Files["ProgramRepository · JSON"]
  Tutor["AssistantController"]
  Tools["SimulationFacade · ToolRegistry · SimulatorActions"]
  Remote["DeepSeekClient · HTTPS / SSE"]
  Main --> Window
  Main --> Session
  Main --> Tutor
  Window --> Session
  Session --> Cpu
  Session --> Files
  Session -->|señales Qt y trazas| Window
  Window --> Data
  Window --> Tutor
  Tutor --> Tools
  Tools --> Session
  Tutor --> Remote
~~~

### Núcleo, ejecución e interfaz

| Módulo | Responsabilidad |
| --- | --- |
| [contracts.py](../app/backend/contracts.py) y [core/catalog.py](../app/backend/core/catalog.py) | Tipos compartidos y catálogo de 19 mnemónicos, incluido `ecall`. `ProgramDraft` contiene fichas `TileNode`. `CpuSnapshot`, `StepTrace` y `PhaseTrace` representan estado y presentación. |
| [core/assembler.py](../app/backend/core/assembler.py) y [core/encoding.py](../app/backend/core/encoding.py) | Importación de ensamblador, registros ABI, etiquetas, inicialización con `.data`, pseudoinstrucciones, codificación y decodificación de palabras de 32 bits. |
| [core/cpu.py](../app/backend/core/cpu.py) y [core/environment.py](../app/backend/core/environment.py) | `Cpu.step()` recupera la palabra por el PC, valida los efectos y publica el estado confirmado. La CPU tiene 32 registros, `x0` constante, IMEM desde `0x0000` y 1 KiB de DMEM little-endian desde `0x1000`. El entorno despacha siete servicios educativos de ECALL mediante `a7`. |
| [session/session_manager.py](../app/backend/session/session_manager.py) | `prepare()` valida el borrador. `step_phase()` recorre IF, ID, EX/MEM y WB. `start_run()` y `run_batch()` coordinan el avance continuo mediante Qt. `submit_input()` acepta datos en `WAITING`. La sesión conserva 256 trazas y su PC visible se obtiene con `visual_pc()`. |
| [frontend/main_window.py](../app/frontend/main_window.py), [datapath/view.py](../app/frontend/datapath/view.py) y [datapath/packets.py](../app/frontend/datapath/packets.py) | Los controles invocan la sesión y consumen señales Qt. `DatapathView` representa trazas, buses y señales. `PacketAnimator` mueve los paquetes por los buses. Pantalla completa reutiliza la sesión, con `FloatingPanel` para la consola y TukiTuki AI. |
| [storage/programs.py](../app/backend/storage/programs.py) | `ProgramRepository` valida, escribe y reemplaza los registros JSON de Mis programas. `QStandardPaths.AppLocalDataLocation` ubica programas, chats, consumo y credenciales dentro del perfil local. |

Una lectura ECALL conserva el PC mientras espera. La consola valida el entero, texto o carácter y entrega el resultado al motor. La ejecución continua manual se puede reanudar con la entrada. Las ejecuciones acotadas del agente devuelven el estado de espera al controlador. La presentación de cuatro fases usa EX/MEM como una fase de un motor secuencial.

### TukiTuki AI

- `AssistantController.ask()` clasifica la solicitud y usa las operaciones locales, conocimiento RV32I o la conexión a DeepSeek según el modo y la intención. Las demostraciones siguen un recorrido local y avanzan con **Siguiente**. `SimulationFacade.capture()` vincula la fase elegida con el borrador y la versión. [Controlador](../app/backend/assistant/controller.py) · [Acciones locales](../app/backend/assistant/actions.py)
- `DeepSeekClient.post_chat()` envía solicitudes HTTPS a `/chat/completions` con el modelo `deepseek-flash` configurado en el código. `SseCompletion` reconstruye el flujo incremental y `ResponseParser` valida texto, llamadas y propuestas. `/user/balance` consulta saldo cuando el usuario lo pide. [Cliente](../app/backend/assistant/deepseek_client.py) · [SSE](../app/backend/assistant/stream.py) · [Validación del protocolo](../app/backend/assistant/response_parser.py)
- `ToolRegistry` y `ToolHandlers` implementan `get_simulator_detail`, `validate_candidate_tiles`, `propose_tiles_preview`, `propose_assembly_preview` y `prepare_tiku_action`. Estas operaciones inspeccionan datos o preparan propuestas. `confirm_action()` vuelve a comprobar la vigencia antes de ejecutar una acción pendiente. `SessionManager.accept_proposal()` valida nuevamente el ensamblado antes de aplicar. Las metas de ejercicios se contrastan con una ejecución de referencia cuando se proporciona una solución oculta y se verifican con el resultado del estudiante. [Herramientas](../app/backend/assistant/tools.py) · [Controles del simulador](../app/frontend/simulator_actions.py)
- `ContextManager.for_prompt()` selecciona estado, código y detalle según la tarea. Se acota el historial reciente y el tamaño de la solicitud. `ChatLog` conserva el chat activo y archiva conversaciones. `StudyMemory` admite notas de estudio acotadas vinculadas a la sesión. `UsageLedger` guarda uso informado por el proveedor, caché, herramientas y reintentos. El tope diario local es optativo. [Contexto](../app/backend/assistant/context.py) · [Historial y memoria](../app/backend/assistant/chat_log.py) · [Consumo](../app/backend/assistant/budget.py)
- `CredentialStore` usa DPAPI al recordar la clave en Windows. Sin esa opción, la clave se conserva en memoria durante la sesión. El asistente limita acciones sobre registros y direcciones del simulador y verifica de nuevo las operaciones pendientes. Cancelar interrumpe la consulta o una secuencia iniciada desde el agente. La suite usa un transporte simulado para el cliente. [Credenciales](../app/backend/assistant/credentials.py) · [Pruebas](../tests/conftest.py)

### Distribución y pruebas

`INSTALAR_TIKU.bat` llama a `scripts/tiku.ps1 -Accion preparar` desde la copia que lo contiene. La primera ejecución prepara CPython 3.12 x64 y el entorno local antes de llamar a PyInstaller. El ejecutable de Windows incluye el intérprete, Qt y sus complementos, además del logotipo e iconos. Los ejemplos y las reglas educativas proceden de los módulos incluidos. Los registros del instalador se escriben en `build/instalacion.log`. [Scripts y dependencias](../scripts/README.md) · [Casos de validación](validacion.md)

**Producto:** **TIKU** (*Tiny Instructions, Knowledge Unlocked*) — Simulador Educativo de Procesador RISC-V (RV32I)  
**Versión:** 1.6 (Sincronizada con **Prototipo v7 — Fuente de Verdad**: escena planar `960×356` con zoom/pan y pantalla completa, DTOs con `hop` y `sound_kind` para paquetes vivos, `StepGuideData` determinista offline, `visual_pc` sincronizado en Fase 4, `BlockInspectorPopover` para 8 bloques y 4 señales LED, y aislamiento arquitectónico que garantiza `RN-13`)  
**Objetivo:** Definir fronteras de paquetes, catálogo tipado RV32I, contratos de datos inmutables, máquina de estados, concurrencia en PySide6 y el contrato propuesto entre el Tutor IA y el simulador.

> **Nota de estado**: Las secciones 1 a 5 corresponden a la línea base `[ESTABLECIDO]` para TIKU v1.0 offline (conforme al Prototipo v7). La sección 6 documenta la arquitectura `[PROPUESTA]` del módulo opcional `tiku/assistant/`, sujeta a validación técnica y priorización antes de su implementación.

## 1. Arquitectura de paquetes y regla de dependencias `[ESTABLECIDO]`

Dependencias estrictamente unidireccionales: `ui → app → core`, `app → storage` y (opcional) `ui → assistant → app/core[DTOs]`.

| Paquete | Dependencias permitidas | Responsabilidad exclusiva |
| ----- | ----- | ----- |
| **`core/`** | Solo biblioteca estándar de Python 3 | Catálogo RV32I, ensamblador de 2 pasadas, importador `.s → ProgramDraft`, codificador 32 bits, motor CPU, memoria, generador de trazas multipaquete escalonadas (`hop`) + guía didáctica determinista offline (`StepGuideData`) y los 6 ejemplos integrados. **Prohibido importar `PySide6` o realizar red.** |
| **`storage/`** | Biblioteca estándar (`json`, `pathlib`, `tempfile`) | Repositorio interno de «Mis programas» en la carpeta local del usuario (sin exportación `.s`). |
| **`app/`** | `core`, `storage`, `PySide6.QtCore` | Controlador de sesión Qt: bucle `QTimer` por bloques, `run_id`, avance fase por fase en `Paso`, `visual_pc()`, auto-preparación, historial de 256 trazas, pila reversible `DraftUndoStack` ($\le 30$ `ProgramDraft`) y `SimulationFacade` de solo lectura. |
| **`assistant/`** *(Opcional `[PROPUESTA]`)* | `core` (DTOs/catálogo), `app` (`SimulationFacade`), `PySide6.QtNetwork`, `PySide6.QtCore` | Orquestación del Tutor IA, gestión de contexto acotado, caché local, cliente HTTPS DeepSeek (BYOK), registro de herramientas y parseo validado de propuestas. |
| **`ui/`** | `app`, `assistant` (opcional), `core` (DTOs/catálogo), `PySide6` | Biblioteca de fichas (receptora AABB), `TileDragController` (overlay con resorte, ranura magnética y caída suave al cancelar/devolver), `WorkspaceCleanController` (borrador, *hold-to-clear* con caída + FLIP elástico), `DatapathView` planar `960×356` con zoom/pan y pantalla completa, `BlockInspectorPopover` (8 bloques + 4 LEDs), `FloatingStepGuideCard` arrastrable de tamaño fijo, `ProceduralAudioEngine` (paquetes vivos + táctil), paneles `Hex/Dec/Bin` ampliables y franja permanente del Tutor IA. |

## 2. Catálogo tipado único RV32I (`core/catalog.py`) `[ESTABLECIDO]`

Fuente única de verdad (`INSTRUCTION_CATALOG: dict[Mnemonic, InstructionSpec]`) compartida por el ensamblador, el motor, la guía offline, la UI y la documentación local del Tutor IA (`RNF-07`, `RNF-09`), conforme a [RISC-V Unprivileged ISA (RV32I)](https://docs.riscv.org/reference/isa/v20260120/unpriv/rv-32-64g.html) y [RISC-V ISA Explorer](https://tech.riscv.org/isa-explorer/ext/rv32i/):

| Mnemónico | Formato | `opcode` (6:0) | `funct3` (14:12) | `funct7` (31:25) |
| ----- | ----- | ----- | ----- | ----- |
| `add` | R | `0110011` (`0x33`) | `000` | `0000000` |
| `sub` | R | `0110011` (`0x33`) | `000` | `0100000` |
| `and` | R | `0110011` (`0x33`) | `111` | `0000000` |
| `or` | R | `0110011` (`0x33`) | `110` | `0000000` |
| `xor` | R | `0110011` (`0x33`) | `100` | `0000000` |
| `sll` | R | `0110011` (`0x33`) | `001` | `0000000` |
| `srl` | R | `0110011` (`0x33`) | `101` | `0000000` |
| `slt` | R | `0110011` (`0x33`) | `010` | `0000000` |
| `addi` | I | `0010011` (`0x13`) | `000` | — |
| `andi` | I | `0010011` (`0x13`) | `111` | — |
| `ori` | I | `0010011` (`0x13`) | `110` | — |
| `lw` | I | `0000011` (`0x03`) | `010` | — |
| `jalr` | I | `1100111` (`0x67`) | `000` | — |
| `sw` | S | `0100011` (`0x23`) | `010` | — |
| `beq` | B | `1100011` (`0x63`) | `000` | — |
| `bne` | B | `1100011` (`0x63`) | `001` | — |
| `lui` | U | `0110111` (`0x37`) | — | — |
| `jal` | J | `1101111` (`0x6F`) | — | — |

## 3. Contratos de datos inmutables (DTOs) `[ESTABLECIDO]`

Todo objeto que sale de `core/` es inmutable (`@dataclass(frozen=True)`, `tuple`, `bytes`, `Enum`):
- **Entrada**: `TileNode`, `ProgramDraft`, `parse_assembly_to_draft(source_text, title) -> ParseResult`, `AssemblyListing`.
- **Señales y trazas multipaquete escalonadas**:
  - `ControlSignals(reg_write: bool, mem_read: bool, mem_write: bool, branch_jump: bool)` — alimenta los 4 LEDs clicables (`RegW`, `MemR`, `MemW`, `Br/J`), el selector `MUX PC` y el `BlockInspectorPopover`.
  - `BusTransfer(bus_id: str, label: str, role: Literal["data","ctrl","alu","mem"], target_block: BlockId, hop: int, sound_kind: Literal["addr","ctrl","op1","op2","mem","wb","branch"])` — permite secuenciar saltos causales (`hop=0` antes de `hop=1`) y disparar sonidos distintivos al lanzar y al llegar al bloque destino.
  - `PhaseGuideEntry(code: Literal["IF","ID","EX","WB"], label: str, body_es: str, tip_es: str, accent: str)` — explicación didáctica 100 % local y sin emojis para cada una de las 4 fases de las 18 instrucciones.
  - `PhaseTrace(phase_index: int, active_blocks: tuple[BlockId, ...], active_buses: tuple[str, ...], packets: tuple[BusTransfer, ...], explanation_es: str)`.
  - `StepTrace` (incluyendo `pc_before`, `pc_after`, `signals`, `reg_change: (idx, old_val, new_val)`, `mem_access`, `phases: tuple[PhaseTrace, ...]`, `guide: tuple[PhaseGuideEntry, ...]` y `component_notes: dict[BlockId, str]`), `CpuSnapshot`, `Diagnostic` (`E_*`).

## 4. API de `SessionManager`, `DraftUndoStack` y máquina de estados `[ESTABLECIDO]`

Estados de ejecución: `DRAFT`, `READY`, `RUNNING`, `PAUSED`, `FINISHED`, `ERROR`.

| Operación | Entrada | Salida | Transición / Efecto |
| ----- | ----- | ----- | ----- |
| `set_draft(draft, record_undo=False)` | `ProgramDraft`, `bool` | `AssemblyListing` | Cualquiera → `DRAFT` (incrementa `program_version`; si `record_undo=True`, apila el borrador previo en `DraftUndoStack`, máx. 30). |
| `undo_draft()` | — | `ProgramDraft \| None` | Restaura el último `ProgramDraft` eliminado (borrador, devolución AABB o *Limpiar todo*) y transiciona a `DRAFT`. |
| `validate_tile(tile, labels)` | `TileNode`, `set[str]` | `tuple[Diagnostic, ...]` | Sin cambio (validación preventiva). |
| `prepare()` | — | `PrepareResult` | `DRAFT`/`ERROR` → `READY` o `ERROR`. |
| `step_phase()` | — | `PhaseStepResult` | Avanza exactamente una fase (`0 → 1 → 2 → 3`); tras fase 3, ejecuta atómicamente la siguiente instrucción en fase 0 (`READY`/`PAUSED` → `PAUSED`, `FINISHED` o `ERROR`). |
| `visual_pc()` | — | `int` | Devuelve `trace.pc_before` en fases `0..2` y `trace.pc_after` en fase `3` (garantizando sincronización visual del `PC` en todas las vistas). |
| `run_batch(max_steps=16)` | `int` (1..16) | `BatchResult` | `READY`/`PAUSED`/`RUNNING` → `RUNNING`, `PAUSED`, `FINISHED` o `ERROR`. |
| `pause()` | — | `CpuSnapshot` | `RUNNING` → `PAUSED` en límite de instrucción. |
| `reset()` | — | `CpuSnapshot` | Restaura `PC = 0x0000`, registros y memoria a `0`, limpia traza y oculta la tarjeta guía. |
| `get_trace_history()` | — | `tuple[StepTrace, ...]` | Buffer circular de los últimos 256 pasos confirmados. |

## 5. Integración PySide6, interacción táctil y persistencia PyInstaller `[ESTABLECIDO]`

### A. Ejecución, Datapath planar (`960×356`) e Inspector
- **Ejecución continua**: `QTimer` en el hilo principal invocando `run_batch(1..16)` con control por `run_id` ($\le 200	ext{ ms}$ a `Pausar`, 10 000 pasos en $\le 20	ext{ s}$).
- **Datapath planar interactivo (`960×356`)**: 4 columnas de etapa + 8 bloques seleccionables (`MUX PC`, `PC`, `IMEM`, `CONTROL`, `REGFILE`, `ALU`, `DMEM`, `MUX WB`) + 4 sub-ítems LED clicables (`RegW`, `MemR`, `MemW`, `Br/J`) + 15 buses ortogonales **sin ningún cruce** (ruta de salto en corredor superior `y=36`, bypass `ALU → MUX WB` por debajo de `DMEM` en `y=306`, Write-Back en `y=336`).
- **Zoom, Pan y Pantalla completa**: `QGraphicsView` con escala interactiva `100 %–260 %` (`−` / `100%` / `+` y `wheelEvent`), arrastre por ratón (`pan`) con umbral de $4	ext{ px}$ para no interferir con clics sobre bloques/LEDs, y modo maximizado reversible con `Esc`.
- **Animación por saltos (*hops*) y recorrido interior**: cada paquete recorre el segmento útil `8 %–90 %` de la trayectoria `path.pointAtPercent(f)` y se atenúa al entrar al bloque destino, evitando superponer texto sobre bordes de bloques. Los paquetes con `hop=1` parten tras completarse `hop=0`.
- **`BlockInspectorPopover` y `FloatingStepGuideCard`**:
  - `BlockInspectorPopover` se posiciona junto al bloque o LED pulsado con descripción técnica y estado en vivo.
  - `FloatingStepGuideCard` (`500×92 px` fijos, arrastrable con sujeción a los bordes de la ventana) se muestra solo en modo paso a paso y actualiza únicamente sus nodos de texto/puntos sin redibujar el contenedor al cambiar de fase.

### B. Controladores táctiles y audio (`ui/controllers/`)
- **`TileDragController`**: eventos de puntero con umbral $5	ext{ px}$, ficha overlay con resorte, ranura magnética con `PC` proyectado, colisión AABB con Área 1 y caída gravitacional suave (`320 ms`) al soltar fuera de la pista o devolver a la caja.
- **`WorkspaceCleanController`**: máquina de estado del borrador (`set_eraser_mode`) con múltiples salidas seguras y *hold-to-clear* ($pprox 850	ext{ ms}$) que deja caer las filas completas de abajo hacia arriba (`360 ms`) antes de limpiar el modelo y aplicar un desplazamiento FLIP con resorte amortiguado (`480–680 ms`) al recuadro inferior de inserción.
- **`ProceduralAudioEngine`**: síntesis local sin archivos externos (Web Audio en prototipo / `QAudioSink` o buffers PCM generados en arranque en PySide6) con sonidos diferenciados para UI, drag & drop, lanzamiento de paquetes por tipo (`addr`, `ctrl`, `op1`/`op2`, `mem`, `wb`, `branch`) y llegada por bloque destino.
- **Aislamiento estructural para `RN-13`**: `BottomDockWidget` (`Ensamblador | Tutor IA`) y `AssistantController` viven en un subárbol hermano de `TileTrackWidget`; ningún controlador de limpieza o arrastre posee referencias mutables sobre el Tutor IA.

### C. Persistencia local
- JSON versionado en [`QStandardPaths.writableLocation(AppLocalDataLocation)`](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QStandardPaths.html) (`%LOCALAPPDATA%\TIKU\programs\`), nunca en `sys._MEIPASS` de [PyInstaller `--onefile`](https://pyinstaller.org/en/stable/advanced-topics.html).

## 6. Arquitectura propuesta del módulo opcional `tiku/assistant/` `[PROPUESTA]`

### A. Componentes y responsabilidades (agente único, sin multiagente ni RAG)

| Componente | Responsabilidad |
| :--- | :--- |
| **`SimulationFacade`** *(en `app/`)* | Interfaz controlada de **solo lectura** hacia `SessionManager`: expone `get_compact_context()`, `get_memory_slice(start, words)`, `get_trace_slice(last_n)` y `validate_draft(draft)`. Nunca expone mutadores de CPU. |
| **`ContextManager`** | Construye el paquete mínimo de contexto (programa actual, `PC`, registros no nulos, palabras de memoria no nulas, última `StepTrace` y `Diagnostic`) y recorta el historial de conversación a $\le 6$ turnos. |
| **`KnowledgeBase`** | Documentación estructurada **local** generada desde `core/catalog.py` (las 18 instrucciones, formatos, reglas `RN-01` a `RN-09`) + guía pedagógica de tutoría progresiva. Incluye caché en memoria para consultas estáticas (0 llamadas API). |
| **`DeepSeekClient`** | Cliente HTTPS asíncrono sobre `QNetworkAccessManager` ($	ext{timeout} = 15	ext{ s}$, cancelable, BYOK desde RAM o DPAPI local en Windows). |
| **`ToolRegistry` & `ToolHandlers`** | Registro acotado de herramientas con límite estricto de **máximo 2 llamadas encadenadas** por turno de usuario. |
| **`ResponseParser`** | Valida respuestas estructuradas y convierte propuestas de instrucciones en `ProposalPreview(mode, tiles: tuple[TileNode, ...], explanation_es, diagnostics)`. |
| **`AssistantController`** | Orquesta el ciclo completo, emite señales Qt (`response_ready`, `proposal_ready`, `assistant_error`) y garantiza degradación silenciosa sin red o sin clave. Permanece intacto ante eventos de `WorkspaceCleanController` (`RN-13`). |

### B. Evaluación y reducción de herramientas (*Tool Calling*) `[PROPUESTA · PENDIENTE DE VALIDACIÓN]`

| Herramienta reducida | Qué agrupa / reemplaza | Control de seguridad |
| :--- | :--- | :--- |
| **`get_simulator_detail(scope, params)`** | Reemplaza consultas detalladas de estado, memoria o historial cuando exceden el contexto base. | Solo lectura vía `SimulationFacade`. |
| **`validate_candidate_tiles(tiles)`** | Valida la secuencia propuesta con el ensamblador de 2 pasadas de `core/`. | Validación exclusiva de `core/`. |
| **`propose_tiles_preview(mode, tiles, explanation_es)`** | Valida internamente con `core/` y entrega a la UI una vista previa de fichas (`append` o `replace`) sujeta a clic explícito de *Aceptar e insertar*. | Nunca muta `ProgramDraft` directamente. |

### C. Organización modular del conocimiento del agente `[PROPUESTA]`
- **Incluido en runtime**: (1) Catálogo local de las 18 instrucciones RV32I y reglas `RN-01` a `RN-09`, (2) modelo de fichas y mapa de memoria de TIKU, y (3) directrices de tutoría progresiva en español.
- **Excluido de runtime**: buenas prácticas de Python 3 y PySide6 (documentación exclusiva de ingeniería).

## 7. Compuertas de verificación `[ESTABLECIDO / PROPUESTA]`

1. **`core/` (`pytest` headless)** `[ESTABLECIDO]`: 18 instrucciones, `RN-01` a `RN-09`, `add x3, x1, x2 == 0x002081B3`, importación `.s`, 6 ejemplos, trazas con `hop`, `StepGuideData` offline y *benchmark* de 10 000 pasos.
2. **`storage/`** `[ESTABLECIDO]`: CRUD interno en directorio temporal e inmutabilidad de ejemplos.
3. **`ui/` y `app/` (con *stubs*)** `[ESTABLECIDO]`: sincronización de `visual_pc()` en Fase 4, diagrama planar sin cruces + zoom/pan + pantalla completa, inspector de 8 bloques y 4 señales LED, tarjeta guía arrastrable sin redibujado, panel de registros ampliable, caídas suaves + FLIP elástico, salidas seguras del borrador, `DraftUndoStack` y `RN-13`.
4. **`assistant/` (con *mocks* de red)** `[PROPUESTA]`: degradación sin clave/sin red (`RNF-12`), rechazo de instrucciones fuera del catálogo de 18, límite de llamadas encadenadas ($\le 2$) y aprobación explícita antes de mutar `ProgramDraft`.
