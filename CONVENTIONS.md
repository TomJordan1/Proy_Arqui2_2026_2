# Convenciones del Proyecto — TIKU (Simulador RV32I)

## 1. Nomenclatura de Archivos y Carpetas

Todas las rutas del repositorio deben escribirse en minúsculas, sin espacios y sin tildes, respetando el tipo de archivo:

- **Paquetes y módulos Python (`app/` y `tests/`):** obligatoriamente en **`snake_case`** para garantizar importaciones válidas en Python 3.
  - Correcto: `app/backend/core/step_guide.py`, `app/frontend/datapath/packet_animator.py`, `tests/test_isa_18.py`
  - Incorrecto: `app/backend/StepGuide.py`, `app/frontend/datapath-view.py`
- **Documentación (`docs/`) y recursos gráficos (`public/`):** en **`snake_case` o `kebab-case`** consistente en minúsculas, sin espacios ni tildes, respetando los nombres de los archivos vigentes de la línea base v7.
  - Correcto: `docs/srs_simulador_rv32i_v0_8.md`, `public/icons/tiku_logo.svg`
  - Incorrecto: `docs/SRS Final v8.md`, `public/Logo TIKU.svg`
- **Archivos raíz estándar del repositorio:** se mantienen en mayúsculas convencionales (`README.md`, `AGENTS.md`, `CONVENTIONS.md`) y minúsculas para configuración (`requirements.txt`, `.gitignore`).

## 2. Estructura y Redacción de Documentación

- Toda la documentación funcional y técnica debe redactarse en formato Markdown (`.md`) dentro de `docs/`.
- Utilizar títulos claros con jerarquía descendente (`#`, `##`, `###`).
- Las tablas de requerimientos, DTOs, instrucciones RV32I y reglas deben mantenerse estructuradas con columnas claras.
- Se prohíbe el uso de texto ficticio («Lorem Ipsum») y de emojis genéricos en documentación técnica, controles de interfaz o textos de ayuda.
- Todo elemento no confirmado para la línea base v1.0 debe marcarse explícitamente como `[PROPUESTA]` o `[PENDIENTE DE VALIDACIÓN]`.

## 3. Normas de Desarrollo, Arquitectura y Empaquetado (Python 3 / PySide6)

- **Segregación estricta de carpetas:** el código de aplicación vive únicamente en `app/`, dividido en `app/backend/` y `app/frontend/`; la documentación en `docs/`; los recursos gráficos en `public/`; y las pruebas en `tests/`.
- **Pureza del motor (`app/backend/core/`):** solo puede utilizar la biblioteca estándar de Python 3. Se prohíbe importar `PySide6` o realizar llamadas de red dentro del núcleo de simulación.
- **Offline-First y protección `RN-13`:** el 100 % de la simulación RV32I, el datapath interactivo, la guía paso a paso y el audio procedural deben funcionar sin conexión a internet. El Agente Tutor IA (`app/backend/assistant/`, DeepSeek BYOK) es estrictamente opcional, no almacena credenciales en el repositorio y no modifica el programa del usuario sin aprobación explícita.
- **Licencias limpias:** solo se permiten dependencias oficiales con licencias compatibles (PyPI / estándar). Se prohíbe incluir código o binarios de origen no verificado.
- **Control de cambios:** cualquier ajuste al catálogo de 18 instrucciones RV32I, a los DTOs de `app/backend/contracts.py` o a la geometría del datapath debe reflejarse en los documentos de `docs/` y en `tests/`.

## 4. Fuente de Verdad y Trazabilidad

- Los archivos de `docs/` constituyen la fuente de verdad funcional, arquitectónica y visual aprobada:
  - `docs/tiku_prototipo_v7_simulador_rv32ir.html` (referencia visual, físicas, audio y flujo de usuario).
  - `docs/srs_simulador_rv32i_v0_8.md` (requisitos `RF`, `RNF` y `RN-13`).
  - `docs/contrato_de_arquitectura_y_api_interna_v1_6.md` (paquetes, catálogo RV32I, DTOs y máquina de estados).
  - `docs/design_md_v2_1.md` y `docs/identidad_visual_ux_e_interfaz_v1_5.md` (paleta, tipografía y UX).
- Todo cambio de alcance debe actualizar la descripción, los requisitos y las reglas de negocio relacionadas.
- Todo cambio en `app/backend/contracts.py` debe mantener compatibilidad con los consumidores de `app/frontend/` y actualizar sus pruebas unitarias.
- La interfaz en PySide6 debe respetar el comportamiento y la composición del Prototipo v7; ninguna diferencia se asume por omisión y debe resolverse explícitamente.
- Los requisitos (`RF-*`, `RNF-*`, `RN-*`) conservarán sus identificadores para mantener trazabilidad directa con el informe técnico y las pruebas de validación.

## 5. Redacción y Lenguaje

- La documentación y los textos visibles de la aplicación se redactarán en español claro, directo y sobrio.
- Se conservarán términos técnicos establecidos por el equipo cuando aporten precisión, tales como `RV32I`, `datapath`, `PC`, `ALU`, `IMEM`, `DMEM`, `little-endian`, `PySide6`, `QGraphicsScene`, `DTO`, `PyInstaller`, `BYOK`, `offline-first` y *juicy feeling*.
- Las reglas obligatorias utilizarán «debe», «no debe», «se prohíbe» o expresiones equivalentes sin ambigüedad.
- Los textos descriptivos explicarán propósito, entradas, comportamiento y resultado esperado.
- Las siglas se desarrollarán la primera vez que aparezcan en un documento, salvo nombres ampliamente establecidos dentro del proyecto.
- No se usarán emojis en etiquetas de interfaz, popovers, mensajes de la guía paso a paso ni tablas técnicas.

## 6. Convenciones de Git

Los commits serán pequeños, verificables y redactados en minúsculas con el formato:

```text
tipo(área-opcional): descripción breve
```

Tipos usados por el proyecto:

- `add:` incorpora un módulo, documento, recurso o prueba nueva.
- `update:` amplía o mejora funcionalidad o documentación existente.
- `fix:` corrige un error sin alterar el alcance previsto.
- `refactor:` reestructura código interno manteniendo el mismo comportamiento.
- `test:` agrega o actualiza pruebas automatizadas en `tests/`.
- `docs:` actualiza archivos dentro de `docs/`, `README.md`, `AGENTS.md` o `CONVENTIONS.md`.

Cada commit debe contener un bloque lógico verificable y no mezclar cambios no relacionados entre backend, frontend y documentación. Ejemplos: `fix(core): proteger escritura en registro x0`, `update(datapath): sincronizar pc en fase 4`, `docs(readme): agregar badges de tecnologias`.

Las ramas seguirán una nomenclatura compatible con Gitflow en `kebab-case` después del prefijo:

- `main`: versión estable lista para entrega y compilación `.exe`.
- `develop`: integración de cambios antes de congelar una entrega.
- `feature/<nombre>`: módulo o bloque de trabajo nuevo (por ejemplo, `feature/backend-core`, `feature/frontend-datapath`).
- `fix/<nombre>`: corrección no urgente sobre la línea de desarrollo.
- `release/<versión>`: preparación de una versión candidata (por ejemplo, `release/v1.0`).
- `hotfix/<nombre>`: corrección urgente sobre `main`.

La rama principal vigente del repositorio es `main`. Las ramas temporales se crean para aislar el trabajo de backend, frontend y documentación, y se integran tras pasar las pruebas.

## 7. Convenciones para Código Python 3 y PySide6

- **Dependencias unidireccionales:** `app/frontend/` consume únicamente DTOs inmutables de `app/backend/contracts.py` y la fachada pública de sesión (`SimulationFacade` / `SessionManager`). Nunca se ejecuta lógica de CPU ni se muta memoria desde widgets Qt.
- **Inmutabilidad y tipado:** todo DTO que cruce la frontera de `app/backend/` debe definirse con `@dataclass(frozen=True)`, tuplas o `Enum`, con *type hints* completos en funciones públicas.
- **Invariantes RV32I:** `x0` siempre vale `0`; toda operación de 32 bits enmascara explícitamente con `0xFFFFFFFF`; `IMEM` (`0x0000–0x03FF`) se alinea a 4 bytes y `DMEM` (`0x1000–0x13FF`, 1 KiB) opera en *little-endian*.
- **Gestión de recursos (`public/`):** todo ícono, imagen o fuente externa se guarda en `public/` y se carga exclusivamente mediante `app.paths.resource_path(...)` para asegurar compatibilidad con `PyInstaller --onefile` (`sys._MEIPASS`).
- **Higiene de repositorio:** nunca se versionan secretos, claves API de DeepSeek, archivos `.env`, entornos virtuales (`.venv/`), cachés (`__pycache__/`, `.pytest_cache/`), ni carpetas generadas de empaquetado (`build/`, `dist/`, `*.spec` temporales).

## 8. Dependencias

Toda dependencia externa instalada en `requirements.txt` debe registrar:

- Nombre y función dentro de TIKU.
- Fuente oficial (por ejemplo, PyPI).
- Versión fijada o acotada.
- Licencia.
- Responsable de actualización.
- Fecha de revisión.
- Alternativa o procedimiento de retiro cuando sea crítica.

No se instalarán dos librerías que resuelvan la misma función sin una justificación documentada, priorizando siempre la biblioteca estándar de Python 3 en `app/backend/core/`.

## 9. Revisión de Código y Documentación

Antes de aprobar un cambio o hacer merge a `main` se debe comprobar:

- Que `pytest -v` pasa sin errores y cubre las 18 instrucciones RV32I y casos borde (`x0`, saltos, `LW`/`SW`).
- Que `app/backend/core/` no importa `PySide6` ni realiza llamadas de red.
- Que los cambios visuales en `app/frontend/` mantienen paridad con el Prototipo v7 y no introducen saltos de layout ni emojis.
- Que el cambio no contradice el alcance, el contrato v1.6 ni la regla `RN-13`.
- Que todos los enlaces, rutas de `public/` y referencias en `docs/` existen y coinciden con las tablas y diagramas.
- Que los pendientes siguen marcados explícitamente como `[PROPUESTA]` o `[PENDIENTE DE VALIDACIÓN]`.
- Que no contiene claves API, credenciales, datos personales privados ni archivos temporales de build.
