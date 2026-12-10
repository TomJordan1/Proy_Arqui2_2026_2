# TIKU — Identidad Visual, Experiencia de Usuario y Organización de la Interfaz

> La vista normal de V3 conserva las tres áreas del prototipo. La consola y TukiTuki AI comparten la franja inferior del constructor y se pueden abrir como ventanas flotantes en pantalla completa. [Vista y controles de V3](Guia_de_Uso_TIKU.pdf)

**Producto:** **TIKU** (*Tiny Instructions, Knowledge Unlocked*) — Simulador Educativo de Procesador RISC-V (RV32I)  
**Institución:** Universidad Nacional de Ingeniería (UNI) · FIIS · Arquitectura del Computador II · Grupo 1  
**Versión:** 1.5 (Sincronizada con **Prototipo v7 — Fuente de Verdad**: diagrama RV32I planar sin cruces con zoom/arrastre y pantalla completa, inspector emergente de bloques y señales LED, tarjeta guía paso a paso arrastrable sin emojis, audio procedimental de paquetes vivos, panel de registros ampliable y física de caída + inercia elástica)

## Convenciones de estado en este documento
- `[ESTABLECIDO]`: decisión aprobada para la línea base v1.0 offline y consolidada en el Prototipo v7.
- `[PROPUESTA]`: incorporación en evaluación (Tutor IA conectado BYOK) sujeta a aprobación y cronograma.
- `[PENDIENTE DE VALIDACIÓN]`: aspecto técnico o de alcance por confirmar antes de implementar.

## 1. Visión y principios de diseño

**TIKU** (*Tiny Instructions, Knowledge Unlocked*) es una aplicación de escritorio para Windows, 100 % operable sin conexión a Internet `[ESTABLECIDO]`, orientada a comprender visualmente cómo funciona un procesador **RISC-V (RV32I)** y cómo cada instrucción transforma el contador de programa (`PC`), los registros y la memoria.

Combina tres pilares base `[ESTABLECIDO]` y una extensión asistida `[PROPUESTA]`:
- **Facilidad de construcción (Scratch)** `[ESTABLECIDO]`: fichas visuales interactivas fieles a RV32I que eliminan errores tipográficos iniciales.
- **Fluidez táctil y sobria (Super Mario Maker sin adornos infantiles ni emojis genéricos)** `[ESTABLECIDO]`: editor sobre cuadrícula sutil, fichas vivas al arrastrarse, caída suave con gravedad al soltar o limpiar, reacomodo con inercia elástica amortiguada, audio procedimental que da vida a cada paquete y control, y barra inferior tipo *dock* con botón **Ejecutar** prominente.
- **Rigor y trazabilidad académica (Informe Primer Avance)** `[ESTABLECIDO]`: camino de datos planar de 8 bloques y 4 señales LED clicables sobre plano técnico oscuro con zoom/pan, guía paso a paso offline en tarjeta arrastrable, contraste `antes → después`, panel de registros ampliable e historial navegable de 256 pasos.
- **Tutor IA embebido y permanente en el flujo de construcción** `[PROPUESTA]`: un tutor especializado en RV32I integrado en la base del constructor (sin chatbot flotante ni menú lateral), habilitado solo con credenciales propias de DeepSeek (BYOK) e intocable por las mecánicas de limpieza.

### Principios rectores
1. **Simplificar la experiencia, nunca la arquitectura** `[ESTABLECIDO]`: cada ficha representa una instrucción real de RV32I (sin pseudoinstrucciones ni opcodes inventados) y conserva mnemónicos, registros (`x0–x31`) y sintaxis real.
2. **Estética técnica limpia, sin emojis genéricos** `[ESTABLECIDO]`: las explicaciones paso a paso, los inspectores y los controles del procesador usan tipografía limpia, insignias de etapa (`IF`, `ID`, `EX`, `WB`) e iconos vectoriales monocromos.
3. **Motor como única fuente de verdad** `[ESTABLECIDO / PROPUESTA]`: el motor valida y ejecuta; la guía offline explica cada fase con datos exactos del motor; el tutor IA opcional propone fichas sujetas a validación y aprobación explícita.
4. **Offline-First** `[ESTABLECIDO]`: toda la simulación, las explicaciones paso a paso, los inspectores de bloques/señales y el audio procedimental funcionan 100 % sin conexión.
5. **Estabilidad visual sin saltos de layout** `[ESTABLECIDO]`: ningún panel o tarjeta emergente desplaza ni tapa de forma permanente el diagrama o los registros.

## 2. Identidad visual: «Mesa de Circuito Táctil Sobria» `[ESTABLECIDO]`

- **Marca en interfaz**: cabecera delgada en azul pizarra oscuro (`#131C2E`) con icono geométrico minimalista chip-ficha, logotipo `TIKU` e insignia técnica `RV32I`.
- **Tema de alto contraste**: área de trabajo clara (`#E9EFF6` fondo, `#FFFFFF` tarjetas) combinada con cabecera, *dock* inferior, tarjeta guía, inspector y **plano técnico oscuro del procesador (`#0B1220`)** que cumplen **WCAG 2.2** (contraste $\ge 4{,}5:1$).
- **Tipografía**: *sans-serif* geométrica (`Segoe UI` / `Inter`) para interfaz y monoespaciada (`JetBrains Mono` / `Consolas`) para direcciones, valores binarios/hexadecimales y ensamblador.

### Anatomía y código cromático de las fichas RV32I `[ESTABLECIDO]`
| Familia funcional | Instrucciones reales | Color funcional | Sintaxis en ficha |
| :--- | :--- | :--- | :--- |
| Aritmética (3) | `add`, `sub`, `addi` | Azul cobalto (`#1D4ED8`) | `ADD [rd], [rs1], [rs2]` |
| Lógica (5) | `and`, `or`, `xor`, `andi`, `ori` | Índigo (`#4338CA`) | `ANDI [rd], [rs1], [imm]` |
| Desplaz. y Comp. (3) | `sll`, `srl`, `slt` | Turquesa (`#0F766E`) | `SLL [rd], [rs1], [rs2]` |
| Memoria y Const. (3) | `lw`, `sw`, `lui` | Ámbar (`#B45309`) | `LW [rd], [imm]([rs1])` |
| Control de flujo (4) | `beq`, `bne`, `jal`, `jalr` | Esmeralda (`#047857`) | `BEQ [rs1], [rs2], [etiqueta]` |

### Experiencia de arrastrar, soltar y física táctil (*Juicy Feeling*) `[ESTABLECIDO]`
- **Fichas vivas y ranura magnética**: al arrastrar una ficha, el clon flotante sigue el puntero con física de resorte e inclinación por velocidad ($\pm 16^\circ$); sobre la pista se abre una ranura luminosa con la dirección `PC` proyectada y aterrizaje elástico con microchispas.
- **Caída suave al soltar fuera o en caja**: si se suelta una ficha nueva sobre la biblioteca o fuera de la pista, o se devuelve una ficha colocada al tocar el Área 1 (AABB), la ficha cae suavemente hacia abajo con ligera inclinación y desvanecimiento progresivo en lugar de desaparecer de golpe.

## 3. Diferenciadores pedagógicos y flujo del procesador RV32I `[ESTABLECIDO]`

1. **Camino de datos planar sin cruces (`960×356`) con zoom/pan y pantalla completa**:
   - **4 columnas de etapa** (`IF`, `ID`, `EX·MEM`, `WB`) y **15 buses con corredores propios sin ningún cruce** (salto por corredor superior, bypass `ALU → MUX WB` por debajo de `Mem. Datos`, lazo inferior de `Write-Back` y etiquetas de bus que se iluminan al activarse).
   - **Zoom real (`−` / `100%` / `+`, rueda del mouse hasta 260 %)** con arrastre (*pan*) y **botón de pantalla completa** (`Esc` para salir) para inspeccionar textos, LEDs y paquetes de cerca.
   - **Paquetes vivos con escalonamiento causal y audio propio**: los paquetes viajan por el interior del cable (`8 %–90 %`) sin cubrir bloques, respetando el orden causal (`hop 0 → hop 1`), con sonidos distintivos de lanzamiento por tipo de dato y de llegada según la unidad receptora.
2. **Inspector emergente para los 8 bloques y las 4 señales LED**:
   - Hacer clic en cualquier bloque (`MUX PC`, `PC`, `Mem. Instrucciones`, `Unidad de Control`, `Banco de Registros`, `ALU`, `Mem. Datos`, `MUX WB`) o directamente sobre `RegW`, `MemR`, `MemW` o `Br/J` abre un popover compacto junto al componente con su rol arquitectónico y estado en vivo. En reposo, la Unidad de Control muestra `Decodificador · En espera`.
3. **Recorrido fase por fase con tarjeta guía arrastrable 100 % offline**:
   - Pulsar **Paso** avanza exactamente una fase por clic (`IF → ID → EX → WB`) sin requerir conmutadores adicionales en la barra superior.
   - La tarjeta guía (`510×92 px` fijos) solo aparece al pulsar `Paso`, flota encima del dock inferior sin tapar el diagrama ni mover el layout, se puede arrastrar libremente a cualquier zona de la ventana y actualiza solo su contenido interno sin redibujar el marco al avanzar con `‹` / `›`.
   - El `PC` se actualiza de forma sincronizada al llegar a la Fase 4 en el diagrama, el dock inferior, el carril de fichas (`▶ PC`) y el ensamblador.
4. **Panel de Registros y Memoria ampliable**:
   - Incluye contraste `antes → después`, `Hex / Dec / Bin`, filtro `Solo usados`, vista *little-endian* en `0x1000–0x13FF` y botón **`Ampliar / Restaurar`** para expandir la tabla a toda la altura del Área 3.

## 4. Gestión lúdica y reversible del espacio de trabajo `[ESTABLECIDO]`

- **Borrador interactivo (`🧹` → `Borrador`)**: cursor goma, vibración anticipatoria, borrado por clic o barrido y múltiples salidas seguras (`Esc`, clic derecho, barra inline, toma de ficha o cambio de acción).
- **Limpiar todo (*Hold-to-Clear*)**: pulsación mantenida ($pprox 850	ext{ ms}$) con carga progresiva y tono ascendente; al completarse, las filas completas caen suavemente de abajo hacia arriba y el recuadro **«+ Arrastra una ficha aquí o haz clic en la biblioteca»** se desliza hacia arriba con inercia de resorte amortiguado.
- **Devolución a caja (AABB)** y **Deshacer (`↶` / `Ctrl+Z`, 30 estados)**: toda eliminación es reversible; el Tutor IA en la base del Área 2 permanece siempre intacto (`RN-13`).

## 5. Integración visual y UX del Tutor IA en el Área 2 `[PROPUESTA]`

Integrado de forma nativa y permanente en la franja inferior del Área 2 (`Ensamblador RV32I | Tutor IA`) con estados compacto y expandido, BYOK DeepSeek opcional y vista previa punteada de fichas validada por `core/` con decisión explícita (*Aceptar e insertar* / *Descartar*).

## 6. Organización de la interfaz (3 áreas fijas + dock inferior)

| Zona | Estado | Contenido principal |
| :--- | :---: | :--- |
| **Barra superior (~48 px)** | `[ESTABLECIDO]` | Marca `TIKU · RV32I`, biblioteca interna (`Ejemplos` / `Mis programas` + `Nuevo`, `Guardar`, `Importar .s`), velocidad, estado de sesión y silencio (`🔊/🔇`). |
| **Área 1 · Izquierda (~20 %)** | `[ESTABLECIDO]` | 5 categorías, buscador, 18 fichas RV32I arrastrables/clicables, *tooltip* técnico y zona receptora AABB con caída suave. |
| **Área 2 · Centro (~36 %)** | `[ESTABLECIDO]` + `[PROPUESTA]` | Cabecera con `↶`, `Preparar` y grupo `🧹` (`Borrador` + `Limpiar todo`); carril táctil sobre cuadrícula con caída en cascada y FLIP elástico; franja inferior permanente (`Ensamblador RV32I | Tutor IA`). |
| **Área 3 · Derecha (~44 %)** | `[ESTABLECIDO]` | Cabecera con 4 píldoras de fase, `Guía`, zoom `− 100% +`, pantalla completa y `↻ Reproducir fases`; **camino de datos planar `960×356`** con 8 bloques y 4 LEDs inspeccionables; **Registros y Memoria** con `Hex/Dec/Bin`, `Solo usados` y botón **Ampliar**. |
| **Dock inferior (~56 px)** | `[ESTABLECIDO]` | `↺ Reiniciar`, **`▶ Ejecutar / Pausar`**, `Paso ⏭`, cápsula `PC` sincronizada por fase, explicación contextual e historial `‹ Paso N / M ›`. |
| **Capas flotantes (bajo demanda)** | `[ESTABLECIDO]` | Tarjeta guía paso a paso arrastrable (`510×92 px`, solo al pulsar `Paso`) e inspector emergente de bloques/señales LED. |
