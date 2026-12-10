# TIKU — Contrato de Arquitectura y API Interna (Python 3 ↔ PySide6)

> Este documento conserva el contrato de la línea base v1.0. La revisión V3 incorpora ECALL, `ConsoleRequest`, `ConsoleEffect`, el estado `WAITING` y acciones validadas de TukiTuki AI. [Contratos y validación de V3](validacion.md#tukituki-ai-y-ecall)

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
