<h1 align="center"> <strong> TIKU </strong> </h1>
<h3 align="center"> Tiny Instructions, Knowledge Unlocked </h3>

<p align="center">
  <img src="https://img.shields.io/static/v1?label=Python&message=3.11&color=3776AB&style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/static/v1?label=PySide6&message=Qt6&color=41CD52&style=for-the-badge&logo=qt&logoColor=white" alt="PySide6 Qt6" />
  <img src="https://img.shields.io/static/v1?label=RISC-V&message=RV32I&color=283272&style=for-the-badge&logo=riscv&logoColor=white" alt="RISC-V RV32I" />
  <img src="https://img.shields.io/static/v1?label=Tutor+IA&message=DeepSeek+BYOK&color=4F46E5&style=for-the-badge" alt="Tutor IA DeepSeek BYOK" />
  <img src="https://img.shields.io/static/v1?label=Pytest&message=Testing&color=0A9EDC&style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest" />
  <img src="https://img.shields.io/static/v1?label=PyInstaller&message=Windows+EXE&color=1E293B&style=for-the-badge" alt="PyInstaller" />
  <img src="https://img.shields.io/static/v1?label=Core&message=Offline-First&color=059669&style=for-the-badge" alt="Offline-First" />
</p>

<hr>

**TIKU** es un simulador educativo de procesador **RISC-V (RV32I)** para escritorio (**Python 3 + PySide6**) que traslada la experiencia táctil, inmediata y *juicy* de **Super Mario Maker** al aprendizaje de arquitectura de computadores. Armar y ejecutar programas en ensamblador se siente como construir un nivel —con fichas con peso e inercia, encaje magnético, retroalimentación sonora procedural y paquetes de datos recorriendo el procesador fase por fase—, sin perder la robustez de un motor RV32I real de 32 bits ni la facilidad de uso de un simulador académico.

Además, incorpora un **Agente Tutor IA** capaz de explicar dinámicamente lo que ocurre en tu ejecución y armar o proponer programas RV32I según lo que le pidas en lenguaje natural, manteniendo el núcleo del simulador 100 % funcional sin conexión.

## Características principales

- **Experiencia táctil y *juicy* estilo *Super Mario Maker*:** caja de herramientas por categorías de instrucción, fichas arrastrables con ranura magnética y reordenamiento fluido, caída suave por gravedad al descartar fuera del carril, limpieza *hold-to-clear* con reacomodo por inercia elástica y audio procedural en cada interacción.
- **Paradigma híbrido sin fricción (fichas + ensamblador real):** baja la curva de entrada sin ocultar el código verdadero; cada cambio en el carril de fichas se sincroniza al instante con la vista de ensamblador y con ejemplos listos para ejecutar.
- **Datapath vivo, planar e interactivo (`960x356`):** 8 bloques clicables, 4 señales LED (`RegW`, `MemR`, `MemW`, `Br/J`), 15 buses ortogonales sin cruces, animación de paquetes escalonados por fase (`IF -> ID -> EX·MEM -> WB`) con sonido de lanzamiento y llegada, zoom (`100%–260%`), pan, pantalla completa e inspector en vivo.
- **Agente Tutor IA integrado (armado y explicación dinámica):** lee el estado real del procesador para explicar qué ocurrió en tus registros o memoria y arma o propone programas RV32I a partir de lo que pides en lenguaje natural, validando cada propuesta contra las 18 instrucciones (DeepSeek BYOK, opcional y aislado bajo `RN-13`).
- **Robustez arquitectónica RV32I (18 instrucciones reales):** soporta `add`, `sub`, `and`, `or`, `xor`, `sll`, `srl`, `slt`, `addi`, `andi`, `ori`, `lw`, `jalr`, `sw`, `beq`, `bne`, `lui` y `jal` sobre registros reales de 32 bits (`x0–x31` con `x0` cableado a `0`), `IMEM` (`0x0000–0x03FF`) y `DMEM` de 1 KiB little-endian (`0x1000–0x13FF`).
- **Modo paso a paso 100 % offline e inspección ampliable:** avance fase por fase con `PC` sincronizado en Fase 4 (`WB`), tarjeta flotante arrastrable de explicación sin emojis, paneles de registros y memoria en `Hex / Dec / Bin` con botón `Ampliar` y empaquetado portable en `.exe`.

## Equipo — Arquitectura del Computador II (Grupo 1)

Universidad Nacional de Ingeniería (UNI) - FIIS - Docente: Jorge Zenon Leiva Povis.

- Tom Jordan Pérez López
- Ricardo Gaspar Reyes Campos
- Jonathan Gadiel Leon Cruz
- José Antonio Arredondo Tomairo
- Zhaid Genaro Candia Usca

## Estructura del repositorio

El repositorio separa estrictamente la lógica de simulación (`app/backend`), la interfaz gráfica (`app/frontend`), la documentación fuente de verdad (`docs/`) y los recursos gráficos (`public/`).

```text
tiku/
├── AGENTS.md                  # Reglas obligatorias para agentes de código y colaboradores
├── README.md                  # Guía principal del proyecto
├── requirements.txt           # Dependencias Python (PySide6, pytest, pyinstaller)
├── app/
│   ├── __init__.py
│   ├── main.py                # Punto de entrada: conecta backend y frontend
│   ├── paths.py               # Resolución de rutas para public/ compatible con PyInstaller
│   ├── backend/               # Motor RV32I, contratos inmutables, sesión, persistencia y Tutor IA
│   │   ├── __init__.py
│   │   ├── contracts.py       # DTOs inmutables compartidos (StepTrace, CpuSnapshot, etc.)
│   │   ├── core/              # Catálogo RV32I, ensamblador, CPU, memoria y guía offline (sin PySide6)
│   │   ├── session/           # SessionManager, DraftUndoStack y SimulationFacade
│   │   ├── storage/           # Persistencia local de programas del usuario
│   │   └── assistant/         # Agente Tutor IA (explicación y armado dinámico, DeepSeek BYOK, RN-13)
│   └── frontend/              # Interfaz de escritorio en PySide6
│       ├── __init__.py
│       ├── main_window.py     # Ventana principal, barra superior y dock inferior
│       ├── editor/            # Biblioteca de fichas, carril drag-and-drop y vista ensamblador
│       ├── datapath/          # QGraphicsScene planar, animador de paquetes, zoom/pan e inspector
│       ├── inspector/         # Paneles Registros (x0-x31) y Memoria (0x1000-0x13FF) con Ampliar
│       ├── overlays/          # Tarjeta flotante de guía paso a paso y popovers
│       ├── audio/             # Motor de audio táctil y paquetes vivos
│       └── styles/            # Paleta, tipografía y hojas de estilo QSS
├── docs/                      # Fuente de verdad del proyecto (Prototipo v7 y especificaciones)
│   ├── tiku_prototipo_v7_simulador_rv32ir.html
│   ├── srs_simulador_rv32i_v0_8.md
│   ├── contrato_de_arquitectura_y_api_interna_v1_6.md
│   ├── design_md_v2_1.md
│   └── identidad_visual_ux_e_interfaz_v1_5.md
├── public/                    # Recursos gráficos estáticos (si se incluyen: SVG, PNG, ICO, fuentes)
│   ├── icons/
│   └── images/
└── tests/                     # Pruebas unitarias (backend) e integración
    ├── test_isa_18.py
    ├── test_memory_endianness.py
    ├── test_step_traces.py
    └── test_presets.py
```

## Requisitos e instalación

- **Python:** 3.11 o superior.
- **Sistema operativo objetivo:** Windows 10/11 (compatible con Linux/macOS en desarrollo).

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Ejecución y pruebas

Ejecutar la aplicación en modo desarrollo desde la raíz del repositorio:

```bash
python -m app.main
```

Ejecutar la suite de pruebas automatizadas del backend:

```bash
pytest -v
```

## Empaquetado ejecutable (.exe)

Para generar el ejecutable portable de Windows incluyendo los recursos de `public/`:

```bash
pyinstaller --noconfirm --onefile --windowed --name TIKU --add-data "public;public" app/main.py
```

> Si la carpeta `public/` está vacía o solo contiene un `.gitkeep`, mantén el flag `--add-data` únicamente cuando existan archivos reales dentro de `public/`.

## Documentación de referencia (`docs/`)

Antes de modificar lógica o interfaz, consulta la documentación vigente en `docs/`:

| Archivo | Propósito |
| :--- | :--- |
| `docs/tiku_prototipo_v7_simulador_rv32ir.html` | Prototipo interactivo v7: fuente de verdad visual y de comportamiento. |
| `docs/srs_simulador_rv32i_v0_8.md` | Especificación de requisitos funcionales, no funcionales y regla `RN-13`. |
| `docs/contrato_de_arquitectura_y_api_interna_v1_6.md` | Fronteras de paquetes, catálogo RV32I, DTOs inmutables y máquina de estados. |
| `docs/design_md_v2_1.md` | Sistema de diseño, paleta, tipografía, geometría del datapath y físicas. |
| `docs/identidad_visual_ux_e_interfaz_v1_5.md` | Identidad visual, iconografía sobria sin emojis y flujos UX. |
