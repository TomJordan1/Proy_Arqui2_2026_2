<h1 align="center">TIKU</h1>

<p align="center">
  <strong>Tiny Instructions, Knowledge Unlocked</strong><br>
  Simulador educativo de escritorio RV32I con experiencia táctil inspirada en Super Mario Maker
</p>

<p align="center">
  <img src="public/evidencias/v3_tukituki_simulador.png" width="760" alt="TIKU V3 y TukiTuki AI con el resultado de la suma inicial">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Qt_6-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6 Qt 6">
  <img src="https://img.shields.io/badge/ISA-RISC--V_RV32I-1D4ED8?style=for-the-badge" alt="RISC-V RV32I">
  <img src="https://img.shields.io/badge/TukiTuki_AI-DeepSeek_BYOK-0F172A?style=for-the-badge" alt="TukiTuki AI con DeepSeek BYOK">
  <img src="https://img.shields.io/badge/Windows-64--bit-0078D6?style=for-the-badge&logo=windows11&logoColor=white" alt="Windows 64-bit">
</p>

TIKU V3 permite construir programas con **19 instrucciones RV32I**, usar la consola con **ECALL** y seguir el efecto de cada fase sobre el PC, los registros y la memoria. Conserva las fichas vivas, el flujo animado y el audio procedimental del prototipo. **TukiTuki AI** puede controlar y explicar el simulador. Las consultas conectadas usan DeepSeek con la clave del estudiante.

## 👥 Equipo

Curso: Arquitectura del Computador II (Grupo 1)<br>
Docente: **Jorge Zenon Leiva Povis**

- Tom Jordan Pérez López
- Ricardo Gaspar Reyes Campos
- Jonathan Gadiel Leon Cruz
- José Antonio Arredondo Tomairo
- Zhaid Genaro Candia Usca

## Alcance y funcionamiento sin conexión

La entrega de escritorio para Windows de 64 bits (`dist/TIKU.exe`) empaqueta Python, Qt y sus complementos. El motor, la consola, el ensamblador, la guía por fases, los inspectores y los comandos locales de TukiTuki AI funcionan sin Internet.

La instalación inicial descarga dependencias de PyPI. Las consultas conectadas y la comprobación de saldo de TukiTuki AI usan la API de DeepSeek.

## ✨ Características

- **Experiencia táctil inspirada en Super Mario Maker:** Editor sobre cuadrícula con fichas arrastrables vivas, elevación elástica al pasar el ratón, encaje con rebote y partículas, borrador interactivo, limpieza total con cohete de reinicio y efectos de sonido procedurales en cada gesto.
- Edita fichas o importa un archivo `.s` en UTF-8 de hasta 64 KiB. El ensamblador admite registros ABI, las secciones `.text` y `.data`, y pseudoinstrucciones como `li`, `la` y `mv`. Usa **Guardar** para añadir el borrador a **Mis programas**, **Más** para duplicar o renombrar y **Eliminar** para retirar un programa personal tras confirmarlo.
- **Camino de datos interactivo por fases:** Avanza fase por fase con **Paso** o de forma continua con **Ejecutar** y **Pausar**, observando el flujo de paquetes sobre el PC, los registros y la memoria (en el ejemplo inicial, la tercera instrucción escribe `x3 = 12` y deja `PC = 0x000C` en Escritura).
- **Inspectores en vivo y múltiples bases:** Haz clic en cualquier bloque del procesador o LED de control para consultar su función y estado actual; interpreta valores en **Hex**, **Dec** o **Bin** y recorre un historial de los últimos **256 pasos**.
- **Limpieza segura y reversible:** Devuelve fichas a la biblioteca, usa el **Borrador**, o mantén pulsado **Limpiar todo** (`~850 ms`) para vaciar la pista con caída física de tarjetas. Recupera cambios al instante con **Deshacer** o `Ctrl+Z`.
- **Consola ECALL.** Los ejemplos 7 a 9 muestran una suma con entrada, eco de texto y caracteres, y un bucle que imprime su contador.
- **Pantalla completa.** Ejecuta, pausa, detén, reinicia, cambia la velocidad y abre la consola o TukiTuki AI desde el mismo datapath. Usa la rueda o los botones de zoom, arrastra para desplazar y pulsa **Centrar** para recuperar el encuadre. La guía recorre cuatro fases pedagógicas de un procesador secuencial.
- **TukiTuki AI.** Ejecuta comandos locales, prepara demostraciones que avanzan con **Siguiente** y ofrece consultas conectadas con Markdown, ejercicios y ediciones revisables.
- **Navegación completa por teclado:** Recorre controles, selecciona bloques o LED, desplaza el plano ampliado y reordena fichas sin depender del ratón.

## 🛠️ Stack Tecnológico

- **Núcleo y simulación:** Python 3.12 (64 bits), motor RV32I, ensamblador local y gestión de sesiones.
- **Interfaz de escritorio:** Qt 6 (`PySide6`), camino de datos interactivo, motor de animaciones y partículas, audio procedural, guía por fases e inspectores.
- **Asistente IA:** API de DeepSeek sobre HTTPS (BYOK) con cifrado local de credenciales en Windows (DPAPI).
- **Empaquetado y pruebas:** PyInstaller (`dist/TIKU.exe`), suite de pruebas automatizadas y script de automatización en PowerShell (`scripts/tiku.ps1`).

## 📂 Estructura del repositorio

```text
TIKU/
│
├── app/
│   ├── backend/                 # Núcleo RV32I, contratos, sesión, persistencia y asistente DeepSeek.
│   └── frontend/                # Constructor Qt, camino de datos, animaciones, audio, guía, inspectores y panel del tutor.
├── tests/                       # Pruebas unitarias, de integración e interacción.
├── scripts/
│   ├── tiku.ps1                 # Instalación, ejecución, pruebas y compilación.
│   └── README.md                # Requisitos, comandos y diagnóstico del script.
├── docs/
│   ├── Guia_de_Uso_TIKU.pdf     # Guía práctica independiente (también en .docx).
│   ├── informe_final_tiku.pdf   # Informe académico (también en .docx).
│   ├── validacion.md            # Pruebas, trazabilidad, comandos y alcance de la verificación.
│   └── entrega_local/           # Copia académica local con carátula completa.
├── public/
│   ├── evidencias/              # Capturas de TIKU.
│   └── diagramas/               # Diagramas SVG editables (incluye tutor_deepseek.svg).
├── CONVENTIONS.md               # Convenciones de trabajo y commits del equipo.
└── dist/
    └── TIKU.exe                 # Ejecutable compilado para Windows 64-bit.
```

## 🚀 Ejecución, pruebas y compilación

### Ejecutable en Windows
1. Abre `dist/TIKU.exe` desde la entrega local en Windows de 64 bits.
2. Consulta la [Guía de uso en PDF](docs/Guia_de_Uso_TIKU.pdf) para instalación y solución de problemas.

### Compilar desde el ZIP de GitHub

Abre la rama V3, selecciona **Code → Download ZIP** y usa **Extraer todo** en Windows. Entra a la carpeta que contiene `scripts` y abre PowerShell allí. TIKU admite CPython **3.12 x64**. Si tienes `uv`, puedes añadir `-InstalarPython` al primer comando para obtener un intérprete local compatible. [Rama V3](https://github.com/TomJordan1/Proy_Arqui2_2026_2/tree/feature/v3-qa-stabilization) · [ZIP de V3](https://github.com/TomJordan1/Proy_Arqui2_2026_2/archive/refs/heads/feature/v3-qa-stabilization.zip) · [Requisitos y versiones](scripts/README.md)

```powershell
Test-Path .\scripts\tiku.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion instalar
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\tiku.ps1 -Accion compilar
Get-Item .\dist\TIKU.exe
```

El primer comando debe devolver `True`. La instalación crea `.venv` y descarga las dependencias. **Compilar** genera `dist/TIKU.exe` con Python, Qt y sus complementos. Los modos **ejecutar** y **probar** abren TIKU desde el código y ejecutan pytest, respectivamente. [Guía ilustrada en PDF](docs/Guia_de_Uso_TIKU.pdf)

## Entrada y salida con ECALL

Carga **Ej. 7 · Consola · suma de dos enteros**, pulsa **Ejecutar** e introduce `25` y `-8` cuando se soliciten. La salida termina en `Suma = 17`. **Copiar salida** copia el texto de salida o la selección y **Limpiar** borra el historial de la consola.

| Servicio en `a7` | Uso |
| --- | --- |
| 1 · PrintInt | Imprime el entero de 32 bits con signo en `a0`. |
| 4 · PrintString | Lee una cadena UTF-8 terminada en cero desde la dirección en `a0`. |
| 5 · ReadInt | Espera un entero decimal de 32 bits con signo y lo escribe en `a0`. |
| 8 · ReadString | Escribe una línea UTF-8 en el búfer apuntado por `a0`, con capacidad `a1` y terminador cero. Si sobra espacio, añade el salto de línea. |
| 10 · Exit | Finaliza el programa educativo con código 0. |
| 11 · PrintChar | Imprime el carácter del byte bajo de `a0`. |
| 12 · ReadChar | Lee un carácter de 8 bits en `a0`. |

El búfer debe estar dentro de `0x1000–0x13FF`. Durante una lectura, el PC conserva la dirección de `ecall`. En ejecución continua manual, una entrada válida reanuda el programa. Con **Paso** la instrucción recorre sus fases. Una ejecución del agente con límites se detiene al esperar y puede continuarse con otro comando. [Convenciones de RARS](https://github.com/TheThirdOne/rars/wiki/Environment-Calls)

## TukiTuki AI

| Modo | Uso |
| --- | --- |
| Consultivo | Pregunta por una instrucción o consulta el estado, por ejemplo «¿Qué valor tiene x5?». |
| Interactivo | Escribe «Dale play», «Ejecuta tres instrucciones», «Muéstrame la ALU», «Mueve la ALU a la derecha», «Abre la consola» o «Introduce 25». |
| Demostración guiada | Prueba «Enséñame visualmente cómo funciona un bucle». Pulsa **Siguiente** cuando quieras avanzar. |

Con «Inserta addi x5, x0, 25» puedes revisar una edición local antes de aplicarla. «Corrige mi código» solicita una vista previa a DeepSeek. Las ediciones del borrador se recuperan con **Deshacer**. Las escrituras en registros y memoria simulados requieren un programa preparado o pausado entre instrucciones y pueden deshacerse antes del siguiente paso.

### Configurar DeepSeek con tu propia clave

1. Inicia sesión en el [portal de claves de DeepSeek](https://platform.deepseek.com/api_keys), crea una clave y cópiala (**Usage** muestra el consumo y **Top up** permite recargar saldo).
2. En TIKU abre **TukiTuki AI → Clave** y pega la clave en el campo enmascarado.
   - Marca **Recordar en este equipo** para guardarla cifrada por Windows para tu usuario.
   - Déjala desmarcada para usarla solo en la sesión actual.
3. Pulsa **Guardar clave → Comprobar saldo** para confirmar la conexión. Para cambiarla, guarda una nueva clave; **Retirar** borra la copia local (para invalidarla, revócala en el portal).
4. Cierra el panel **Clave** y usa:
   - **Explicar paso:** consulta la fase que estás inspeccionando.
   - **Proponer:** describe un objetivo, revisa la vista previa validada y elige **Aceptar e insertar** o **Descartar**.
   - **Ejercicio, Pista y Comprobar:** genera una tarea, pide hasta 3 pistas graduales y verifica tu resultado contra el simulador.

### Privacidad y control del asistente
- TIKU usa HTTPS y envía el contexto pertinente y hasta seis intercambios consultados recientemente. El historial del chat se guarda en el perfil local. **Nueva** limpia la conversación y **Copiar código** copia el último bloque.
- Las acciones locales se validan en TIKU. Las herramientas de DeepSeek pueden preparar una acción para revisar. **Ejecutar acción** comprueba de nuevo que el estado corresponda a la solicitud. **Cancelar** interrumpe una solicitud o la ejecución iniciada por TukiTuki AI.
- **Consumo** muestra tokens y solicitudes del día, herramientas y reintentos. Permite ajustar el presupuesto local, los límites y la conexión. Los valores iniciales incluyen 8 192 tokens estimados de entrada, 1 024 de salida, tres llamadas y dos herramientas por interacción, un reintento, 50 000 tokens diarios y 256 instrucciones o 30 segundos por ejecución desde el agente. El saldo de DeepSeek se gestiona en la cuenta. [Validación](docs/validacion.md)

## ⌨️ Atajos y accesibilidad

| Atajo | Acción |
| --- | --- |
| `Tab` / `Espacio` | Recorrer controles y activarlos |
| `Ctrl+Z` | Deshacer cambios en el borrador |
| `Esc` | Salir del borrador, cerrar un inspector o restaurar la vista |
| `Flechas` (en el plano) | Seleccionar un bloque del procesador o LED |
| `Enter` (en el plano) | Abrir el inspector del bloque o LED seleccionado |
| `Ctrl + Flechas` | Desplazar el plano del procesador ampliado |
| `Flechas` (en el asa de una ficha) | Reordenar la ficha en la pista |

## 🤝 Colaboración

La revisión V3 se publica en `feature/v3-qa-stabilization`. Para futuros cambios, sincroniza `main`, crea una rama de trabajo, ejecuta la suite y abre un *pull request* antes de integrar. [Convenciones del equipo](CONVENTIONS.md)
