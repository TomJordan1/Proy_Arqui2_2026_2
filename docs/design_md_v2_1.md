# DESIGN.md — Guía de Diseño Visual y Replicación en PySide6 para TIKU

**Producto:** **TIKU** (*Tiny Instructions, Knowledge Unlocked*) — Simulador Educativo de Procesador RISC-V (RV32I)  
**Versión:** 2.1 (Sincronizada con **Prototipo v7 — Fuente de Verdad**: escena planar `960×356` sin cruces con zoom/pan y pantalla completa, inspector emergente de bloques y LEDs, tarjeta guía flotante arrastrable sin emojis, panel de registros ampliable, física de caída/resorte y audio procedimental de paquetes vivos)  
**Objetivo:** Especificación visual exacta (tokens de color WCAG $4{,}5:1$, tipografía, geometría de layout, coordenadas exactas del datapath planar, tiempos de microanimación, SFX y patrones QSS/`QPainter`) para replicar el **Prototipo v7** fielmente en **Python 3 + PySide6** sin assets gráficos externos.

## 1. Tokens de color (Tema Claro de Alto Contraste + Plano Técnico Oscuro · WCAG 2.2)

### Superficies y estructura
| Token | Hex | Uso exacto en PySide6 |
| :--- | :---: | :--- |
| `--bg-app` | `#E9EFF6` | Fondo general de `QMainWindow` (separa las 3 tarjetas principales). |
| `--bg-surface` | `#FFFFFF` | Fondo de tarjetas (`Biblioteca`, `Constructor`, `Procesador`). |
| `--bg-surface-alt` | `#F8FAFC` | Cabeceras suaves de panel, cuadrícula del editor y celdas inactivas. |
| `--bg-header` | `#131C2E` | Barra superior fija (`QFrame` superior) y cabecera del Procesador. |
| `--bg-dock` | `#162033` | Dock táctil inferior con controles de ejecución y `PC`. |
| `--bg-code` | `#0F172A` | Panel de Ensamblador RV32I (solo lectura) y cápsula de `PC`. |
| `--bg-blueprint` | `#0B1220` | Fondo del `QGraphicsView` del camino de datos RV32I con microcuadrícula técnica azul cian (`rgba(56, 189, 248, 0.06 / 0.12)`). |
| `--bg-callout` | `#0D1526` | Fondo de la tarjeta guía arrastrable y del inspector emergente de bloques/señales (95 % opacidad + borde sutil). |
| `--border-main` | `#CFD9E6` | Bordes de paneles principales (`1px solid`). |
| `--border-subtle` | `#E2E8F0` | Divisores internos de listas (Registros y Memoria). |
| `--text-primary` | `#0F172A` | Texto principal sobre claro (contraste $17{,}4:1$). |
| `--text-secondary` | `#475569` | Etiquetas secundarias, direcciones `PC` inactivas (contraste $7{,}2:1$). |

### Paleta de las 5 familias RV32I (Fichas táctiles con texto blanco `#FFFFFF`)
| Familia | Instrucciones | Degradado vertical (`top → bottom`) | Borde inferior 3D (bevel) | Chispa / Punto indicador |
| :--- | :--- | :---: | :---: | :---: |
| **Aritmética** | `add`, `sub`, `addi` | `#2563EB → #1D4ED8` | `#1E3A8A` | `#38BDF8` / `#2563EB` |
| **Lógica** | `and`, `or`, `xor`, `andi`, `ori` | `#4F46E5 → #4338CA` | `#312E81` | `#818CF8` / `#4F46E5` |
| **Desplaz. y Comp.** | `sll`, `srl`, `slt` | `#0D9488 → #0F766E` | `#115E59` | `#2DD4BF` / `#0D9488` |
| **Memoria y Const.** | `lw`, `sw`, `lui` | `#D97706 → #B45309` | `#78350F` | `#FBBF24` / `#D97706` |
| **Control de flujo** | `beq`, `bne`, `jal`, `jalr` | `#059669 → #047857` | `#064E3B` | `#34D399` / `#059669` |

### Estados semánticos, buses y controles sobrios (cero emojis en explicaciones técnicas)
- **Botón `Ejecutar`**: degradado `#22C55E → #15803D`, sombra inferior `4px` `#14532D`.
- **Botón `Pausar`**: degradado `#F59E0B → #B45309`, sombra inferior `#78350F`.
- **Botón `Paso`**: degradado `#3B82F6 → #1D4ED8`, sombra inferior `#1E3A8A`.
- **PC actualizado en Fase 4 (WB)**: texto `pcCurrent` cambia de `#38BDF8` (azul cielo) a `#34D399` (esmeralda) al aplicarse `pcAfter`.
- **Buses energizados del Datapath**: Datos/PC `#38BDF8`, Control discontinuo `#FB7185`, ALU `#34D399`, Memoria `#FBBF24`, Inactivo `#475569` (`opacity: 0.65`, `stroke-width: 2.3px`; activo `3.8px` con brillo).
- **Etiquetas de bus (`.dp-bus-label`)**: `#64748B` en reposo, `#E2E8F0` al activarse el bus.

## 2. Tipografía y escala

- **Interfaz general**: `Segoe UI` / `Inter` (`600/700/800` en botones y cabeceras; `400/500` en explicaciones).
- **Código, registros, memoria y PC**: `JetBrains Mono` / `Consolas`.

| Rol | Familia | Tamaño | Peso |
| :--- | :--- | :---: | :---: |
| Marca `TIKU` | Sans | `16 px` | `800` |
| Títulos de panel (`INSTRUCCIONES`, `TU PROGRAMA`, `PROCESADOR RV32I`) | Sans (uppercase, tracking `0.06em`) | `12 px` | `800` |
| Mnemónico en ficha (`ADD`, `LW`, `BEQ`) | Mono (uppercase) | `12–13 px` | `800` |
| Operandos, registros, direcciones y ensamblador | Mono | `11–12 px` | `600–700` |
| Explicación en tarjeta guía e inspector | Sans | `11–11.5 px` | `500` |
| Etiquetas de bus y metadatos (`IF`, `ID`, `EX`, `WB`, LEDs) | Mono | `8.5–10 px` | `700–800` |

## 3. Geometría y distribución de ventana ($1280 	imes 720$ mínimo)

1. **Header superior (`48 px` fijos, `#131C2E`)**:
   - Izquierda: icono SVG geométrico + `TIKU · RV32I` + selector de programas (6 Ejemplos + Mis programas) + `Nuevo`, `Guardar`, `Importar .s`, `Eliminar`.
   - Derecha: selector de velocidad (`Lento/Normal/Rápido`), badge de estado y botón de silencio (`🔊/🔇` con pulso visual `.sound-pop` al sonar). *(Sin checkbox «Por fase» ni selector «Avance»: `Paso` avanza siempre fase por fase).*
2. **Cuerpo de 3 columnas (`QHBoxLayout`, margen `10 px`, espaciado `10 px`)**:
   - **Área 1 · Biblioteca / Caja de herramientas (`stretch: 2`)**: 5 categorías, buscador, 18 fichas, *tooltip* técnico y tira AABB `↩ Soltar para devolver a la caja`.
   - **Área 2 · Constructor (`stretch: 4`)**: cabecera con `↶` Deshacer, `Preparar` y píldora inline `🧹` (`Borrador` + `Limpiar todo`); carril sobre cuadrícula $20	imes20	ext{ px}$; franja inferior permanente (`Ensamblador RV32I | Tutor IA`).
   - **Área 3 · Procesador y Estado (`stretch: 6`)**:
     - Cabecera oscura (`#131C2E`): título `PROCESADOR RV32I`, 4 píldoras de fase clicables (`1. Búsqueda`, `2. Decodif.`, `3. Ejecución`, `4. Escritura`), botón `Guía` (con punto indicador), control de zoom `− | 100% | +`, botón de pantalla completa (icono SVG) y `↻ Reproducir fases`.
     - **Mitad superior**: `QGraphicsView` planar `960×356` con zoom/pan interactivo.
     - **Mitad inferior**: barra con `Solo usados`, conmutador `Hex | Dec | Bin` y botón **`Ampliar / Restaurar`** (expande Registros y Memoria a altura completa del Área 3), seguida de las tablas paralelas `Registros (x0–x31)` y `Memoria (0x1000–0x13FF)`.
3. **Dock inferior táctil (`56 px` fijos, `#162033`)**: `↺ Reiniciar`, **`▶ Ejecutar / Pausar`**, `Paso ⏭`, cápsula `PC`, explicación en español e historial `‹ Paso N/M ›`.
4. **Capas flotantes sin desplazamiento de layout**:
   - **Tarjeta guía paso a paso (`510×92 px` fijos)**: aparece solo al pulsar `Paso`, centrada sobre el dock (`bottom: 64px`), con agarre lateral de 6 puntos para arrastrar libremente, flechas SVG `‹` / `›`, botón `✕` y 4 puntos de fase. Solo se anima al aparecer desde oculta; al cambiar de fase únicamente actualiza su contenido interno.
   - **Inspector de bloque/señal (`276 px` ancho)**: popover compacto posicionado junto al bloque o LED pulsado, con etiqueta de etapa/señal, descripción técnica y estado en vivo.

## 4. Plano de coordenadas del `QGraphicsScene` planar (`960 × 356`, Cero Cruces)

### A. 4 Columnas de etapa de fondo
| Columna | Rectángulo `(x, y, w, h)` | Etiqueta superior (`y=21`) |
| :--- | :---: | :--- |
| `col-0` | `(8, 6, 224, 344)` | `1. BÚSQUEDA (IF)` |
| `col-1` | `(240, 6, 248, 344)` | `2. DECODIFICACIÓN (ID)` |
| `col-2` | `(496, 6, 320, 344)` | `3. EJECUCIÓN / MEM (EX·MEM)` |
| `col-3` | `(824, 6, 128, 344)` | `4. ESCRITURA (WB)` |

### B. 8 Bloques interactivos clicables
| Bloque (`BlockId`) | Geometría en escena `960 × 356` | Relleno / Borde | Detalles internos |
| :--- | :---: | :---: | :--- |
| `MUXPC` | Polígono `(46,52 134,52 124,82 56,82)` | `#1E293B` / `#475569` | Selecciona `PC + 4` o `SALTO`. |
| `PC` | Rect `(36, 135, 108, 57)` | `#0F172A` / `#38BDF8` | Dirección actual + modo (`+4 / Salto`). |
| `IMEM` | Rect `(20, 242, 184, 72)` | `#111C33` / `#64748B` | Ensamblador activo + palabra hex de 32 bits. |
| `CONTROL` | Rect `(266, 52, 196, 84)` | `#1F1224` / `#F43F5E` | En reposo: `Decodificador · En espera`; 4 LEDs clicables (`RegW`, `MemR`, `MemW`, `Br/J`). |
| `REGFILE` | Rect `(266, 194, 196, 104)` | `#0F1D36` / `#3B82F6` | `rs1/rs2`, delta `xN: old→new` y nota `x0 = 0 cableado`. |
| `ALU` | Trapecio `(544,172 654,198 654,270 544,296 544,250 568,234 544,218)` | `#0B2922` / `#10B981` | Operación y resultado en vivo. |
| `DMEM` | Rect `(700, 176, 98, 106)` | `#271C0C` / `#F59E0B` | Dirección efectiva, operación y `Little-Endian 4B`. |
| `MUXWB` | Polígono `(854,186 938,202 938,262 854,278)` | `#1E293B` / `#475569` | Selecciona `ALU` o `DMEM`. |

### C. Corredores de los 15 buses sin ningún cruce
- **Corredor superior de salto (`y = 36`)**: `bus-branch-muxpc` (`Control → MUX PC`), 16 px por encima de `Control` y `MUX PC`.
- **Lazo `PC + 4` interno en Etapa 1 (`x = 194`)**: `bus-pc-update` (`PC → MUX PC`).
- **Canales separados `IMEM → ID`**: `bus-imem-ctrl` (`x = 224`, termina en `y = 104`) y `bus-imem-reg` (`x = 244`, `y = 284 → 252`).
- **Corredores de control apilados (`30 px` separación)**: `bus-ctrl-dmem` (`y = 74`) y `bus-ctrl-alu` (`y = 104`).
- **Operandos hacia ALU (`54 px` separación)**: `bus-reg-alu1` (`y = 208`, `78 px`) y `bus-reg-alu2` (`y = 262`, `78 px`).
- **Bypass `ALU → MUX WB` por debajo de `DMEM` (`y = 306`)**: elimina completamente cualquier cruce con `Control → DMEM`.
- **Corredor inferior Write-Back (`y = 336`, `30 px` debajo del bypass)**: `bus-wb-reg` (`MUX WB → RegFile`).

## 5. Catálogo de microanimaciones y audio procedimental (*Juicy Feeling*)

| Interacción | Mecánica visual y física | Duración / Curva | SFX procedimental |
| :--- | :--- | :--- | :--- |
| **Arrastre vivo de ficha** | Clon flotante opaco con resorte, inclinación ($\pm 16^\circ$) y ranura magnética con `PC` proyectado. | 60 FPS continuos | `pickup` + `tick` |
| **Aterrizaje elástico** | *Squash & stretch* (`280 ms`, `OutBack`) + 8 chispas cromáticas. | `280 ms` | `snap` (thump + acorde) |
| **Soltar en caja o fuera de pista** | Caída gravitacional suave (`+34 px`, `+3.5°`, `opacity 0`) sin desaparición brusca. | `320 ms`, `cubic-bezier(0.32, 0, 0.67, 0)` | `suction` / `remove` |
| **Limpiar todo (*Hold-to-Clear*)** | Carga `850 ms` con temblor; caída de filas completas de abajo hacia arriba (`360 ms`); reacomodo FLIP del recuadro inferior con aceleración suave, sobrepaso elástico y asentamiento amortiguado. | `360 ms` caída + `480–680 ms` resorte FLIP | `charge` (tono ascendente) + `sweep` |
| **Borrador interactivo** | Cursor goma, vibración anticipatoria y barrido horizontal con migas de tiza. | `210 ms`, `InCubic` | `scrub` (ruido filtrado + caída) |
| **Paquetes vivos en Datapath** | Recorrido interior `8 %–90 %` con escalonamiento por saltos (`hop 0 → hop 1`) y pulso de llegada en el bloque destino. | `250 ms` (`Normal`), `OutCubic` | `pktLaunch` por tipo (`addr`, `ctrl`, `op1`/`op2`, `mem`, `wb`, `branch`) + `pktArrive` por bloque |
| **Ejecución y controles** | Feedback inmediato en categorías, pestañas, bases, parámetros y fin de programa. | Instantáneo | `hover`, `uiClick`, `param`, `runStart`, `pause`, `reset`, `phase0..3`, `done` (arpegio mayor), `save`, `tutor`, `cardPop`, `err` |

## 6. Reglas clave de QSS para replicar el Prototipo v7 en PySide6

- **Botón `Ejecutar`**: `border-radius: 12px; border-bottom: 4px solid #14532D; background: qlineargradient(y1:0, y2:1, stop:0 #22C55E, stop:1 #15803D);`.
- **Fichas RV32I**: `border-radius: 12px; border-bottom: 3px solid rgba(15, 23, 42, 0.25);` con `QComboBox` y `QLineEdit` blancos internos.
- **Controles de zoom y flechas**: botones compactos con iconos vectoriales monocromos (sin emojis) y borde `1px solid #475569` sobre `#1E293B`.
- **Foco accesible (WCAG 2.2)**: `*:focus { outline: 2px solid #2563EB; }` sobre claro y `border: 2px solid #F59E0B` sobre plano oscuro.
