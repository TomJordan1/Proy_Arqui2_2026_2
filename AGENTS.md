# AGENTS.md — Guía de Ingeniería para Agentes de Código (TIKU)

Este archivo define las reglas arquitectónicas, de estructura de carpetas, diseño visual y verificación que **todo agente de código** debe cumplir al trabajar en el repositorio **TIKU** (*Simulador Educativo RV32I en Python 3 + PySide6*).

## 1. Fuente de verdad obligatoria

Antes de escribir o modificar código, lee los documentos en `docs/`:

1. `docs/tiku_prototipo_v7_simulador_rv32ir.html` — Referencia visual, de layout, animaciones, físicas, audio y flujo de usuario.
2. `docs/contrato_de_arquitectura_y_api_interna_v1_6.md` — Catálogo RV32I, DTOs inmutables y máquina de estados.
3. `docs/srs_simulador_rv32i_v0_8.md` — Requisitos funcionales, casos borde y regla de protección `RN-13`.
4. `docs/design_md_v2_1.md` y `docs/identidad_visual_ux_e_interfaz_v1_5.md` — Tokens visuales, tipografía y UX.

**Regla estricta:** no inventes instrucciones fuera de las 18 RV32I especificadas, no agregues botones o toggles que no existan en el Prototipo v7 y **no uses emojis** en controles de interfaz, etiquetas, popovers ni textos de la guía paso a paso (usa íconos SVG limpios o texto tipográfico).

## 2. Estructura obligatoria de carpetas

Toda generación o refactorización de archivos **debe respetar exactamente** esta segregación:

```text
tiku/
├── app/
│   ├── main.py                # Único punto de ensamblaje entre backend y frontend
│   ├── paths.py               # Helper resource_path() para cargar archivos desde public/
│   ├── backend/               # TODA la lógica de negocio, motor RV32I, contratos y persistencia
│   │   ├── contracts.py       # Única frontera tipada (DTOs inmutables) entre backend y frontend
│   │   ├── core/              # Motor RV32I puro (Python estándar; PROHIBIDO importar PySide6)
│   │   ├── session/           # SessionManager, DraftUndoStack, SimulationFacade
│   │   ├── storage/           # Repositorio local de programas del usuario
│   │   └── assistant/         # Tutor IA conectado mediante BYOK (desacoplado, cumple RN-13)
│   └── frontend/              # TODA la interfaz PySide6, vistas, estilos y audio
│       ├── main_window.py
│       ├── editor/            # Biblioteca de fichas, carril drag-and-drop y ensamblador
│       ├── datapath/          # QGraphicsScene planar 960x356, animador de paquetes, zoom/pan
│       ├── inspector/         # Panel Registros (x0-x31), Memoria (0x1000-0x13FF) y modo Ampliar
│       ├── overlays/          # FloatingStepGuideCard arrastrable y BlockInspectorPopover
│       ├── audio/             # Motor de audio procedural (paquetes vivos + táctil)
│       └── styles/            # Hojas QSS y tokens de color/tipografía
├── docs/                      # Documentación técnica y Prototipo v7 HTML (solo lectura de referencia)
├── public/                    # ÚNICA carpeta permitida para recursos gráficos (SVG, PNG, ICO, fuentes)
└── tests/                     # Pruebas automatizadas con pytest
```

### Reglas de ubicación de archivos

- **Código de aplicación:** siempre dentro de `app/`. Nunca crees módulos `.py` sueltos en la raíz del repositorio (excepto scripts de empaquetado si fuesen estrictamente necesarios).
- **Segregación Backend / Frontend:**
  - Todo cálculo de CPU, decodificación, ensamblador, memoria, trazas, guía didáctica offline, almacenamiento y cliente de IA va en `app/backend/`.
  - Toda vista Qt, widget, escena `QGraphicsScene`, animación visual, QSS y reproducción de audio va en `app/frontend/`.
- **Documentación:** todo archivo `.md` de especificación, informe técnico o prototipo HTML de referencia va en `docs/`. No mezcles documentación dentro de `app/`.
- **Recursos gráficos (`public/`):** si el proyecto incluye íconos SVG, logos, imágenes, favicons o fuentes externas, **deben guardarse exclusivamente dentro de `public/`** (por ejemplo, `public/icons/`, `public/images/`). Nunca guardes imágenes ni SVGs sueltos dentro de `app/frontend/` ni uses rutas absolutas del disco local.

## 3. Reglas de dependencias y fronteras (no negociables)

Las dependencias son estrictamente unidireccionales:

```text
app/frontend  --->  app/backend/contracts.py
app/frontend  --->  app/backend/session/ (SimulationFacade / SessionManager)
app/backend/session  --->  app/backend/core/ + app/backend/storage/
```

| Regla | Prohibido | Permitido |
| :--- | :--- | :--- |
| **Pureza de `app/backend/core/`** | Importar `PySide6`, `PyQt*`, `requests`, `urllib` o acceder a la UI. | Solo biblioteca estándar de Python 3 (`dataclasses`, `enum`, `typing`, `struct`). |
| **Aislamiento de `app/frontend/`** | Ejecutar aritmética RV32I, mutar registros/memoria directamente o leer estado interno privado de `core/`. | Consumir DTOs inmutables (`@dataclass(frozen=True)`) desde `app/backend/contracts.py` y llamar métodos públicos de `SessionManager` / `SimulationFacade`. |
| **Protección `RN-13` (Offline-first)** | Hacer que el simulador dependa de internet o filtrar secretos/claves en código o logs. | El 100 % de la simulación, trazas y guía paso a paso (`PhaseGuideEntry`) funciona sin conexión. El Tutor IA forma parte de la entrega de fase 2. Las consultas remotas se habilitan con una clave propia. |
| **Carga de recursos (`public/`)** | Hardcodear rutas relativas frágiles (`"public/logo.png"`) sin soporte PyInstaller. | Resolver toda ruta con `app.paths.resource_path("public/...")` usando `sys._MEIPASS` cuando corre empaquetado. |

## 4. Contratos clave que deben mantenerse intactos

1. **Catálogo único RV32I (18 instrucciones):** `add`, `sub`, `and`, `or`, `xor`, `sll`, `srl`, `slt`, `addi`, `andi`, `ori`, `lw`, `jalr`, `sw`, `beq`, `bne`, `lui`, `jal`.
2. **Invariantes de hardware:**
   - `x0` siempre retorna `0`; cualquier escritura en `x0` se descarta silenciosamente.
   - Aritmética de 32 bits con enmascaramiento `0xFFFFFFFF` y extensión de signo explícita para inmediatos y comparaciones con signo (`slt`, `beq`, `bne`).
   - `IMEM` en `0x0000–0x03FF` (alineada a 4 bytes) y `DMEM` de 1 KiB en `0x1000–0x13FF` en formato **little-endian**.
3. **Sincronización visual por fase:**
   - `Paso` avanza siempre 1 fase por clic (`IF -> ID -> EX·MEM -> WB`); `Ejecutar` corre de forma continua.
   - `visual_pc()` muestra `pc_before` durante las fases 0, 1 y 2, y se actualiza en vivo a `pc_after` en la fase 3 (`WB`) en todas las vistas sincronizadas.
4. **DTOs inmutables mínimos en `app/backend/contracts.py`:**
   - `TileNode`, `ProgramDraft`, `AssemblyListing`
   - `ControlSignals(reg_write, mem_read, mem_write, branch_jump)`
   - `BusTransfer(bus_id, label, role, target_block, hop, sound_kind)`
   - `PhaseGuideEntry(code, label, body_es, tip_es, accent)`
   - `PhaseTrace`, `StepTrace`, `CpuSnapshot`, `Diagnostic`
5. **Paridad visual en `app/frontend/`:**
   - Escena `DatapathView` planar `960x356` sin cruces de buses, con 8 bloques clicables (`MUXPC`, `PC`, `IMEM`, `CONTROL`, `REGFILE`, `ALU`, `DMEM`, `MUXWB`) y 4 píldoras LED clicables (`RegW`, `MemR`, `MemW`, `Br/J`).
   - Texto en reposo de `Unidad de Control`: `Decodificador · En espera`.
   - `FloatingStepGuideCard` de tamaño fijo, oculta al iniciar/reiniciar/ejecutar, visible únicamente al usar `Paso`, arrastrable dentro de la ventana y sin emojis.
   - Botón `Ampliar` en el panel de Registros y Memoria.

## 5. División de responsabilidades para evitar conflictos

Si trabajas en una rama asignada, limita tus cambios a tu área:

- **Rama Backend y Despliegue:** edita únicamente `app/backend/`, `app/paths.py`, `tests/` y scripts/spec de PyInstaller.
- **Rama Frontend:** edita únicamente `app/frontend/` y `public/`.
- **Integración (`app/main.py` y `app/backend/contracts.py`):** cambios coordinados; cualquier ajuste a `contracts.py` debe reflejarse inmediatamente en tests y vistas.

## 6. Lista de verificación obligatoria antes de dar por terminada una tarea

Antes de finalizar cualquier cambio, ejecuta y verifica:

1. **Pruebas unitarias del backend:**
   ```bash
   pytest -v
   ```
2. **Chequeo de pureza de `app/backend/core/` (cero imports de Qt):**
   ```bash
   python -c "import pathlib, sys; bad=[str(p) for p in pathlib.Path('app/backend/core').rglob('*.py') if 'PySide6' in p.read_text(encoding='utf-8')]; sys.exit(f'Import prohibido de PySide6 en: {bad}') if bad else print('OK: core limpio')"
   ```
3. **Arranque local de la app:**
   ```bash
   python -m app.main
   ```
4. **Build ejecutable (cuando se modifique empaquetado o `public/`):**
   ```bash
   pyinstaller --noconfirm --onefile --windowed --name TIKU --add-data "public;public" app/main.py
   ```
