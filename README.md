<h1 align="center">TIKU</h1>

<p align="center">
  <strong>Tiny Instructions, Knowledge Unlocked</strong><br>
  Simulador educativo de escritorio RV32I con experiencia táctil inspirada en Super Mario Maker
</p>

<p align="center">
  <img src="public/evidencias/v3_datapath.png" width="760" alt="TIKU V3 en la fase de escritura de la suma inicial">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Qt_6-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6 Qt 6">
  <img src="https://img.shields.io/badge/ISA-RISC--V_RV32I-1D4ED8?style=for-the-badge" alt="RISC-V RV32I">
  <img src="https://img.shields.io/badge/Tutor_IA-DeepSeek_BYOK-0F172A?style=for-the-badge" alt="DeepSeek BYOK">
  <img src="https://img.shields.io/badge/Windows-64--bit-0078D6?style=for-the-badge&logo=windows11&logoColor=white" alt="Windows 64-bit">
</p>

Permite construir programas con **18 instrucciones RV32I**, inspeccionar su palabra de máquina de 32 bits y recorrer visualmente el efecto de cada fase sobre el **PC**, el banco de registros y la memoria. Su experiencia táctil se inspira en **Super Mario Maker**, con fichas vivas, animaciones físicas y audio procedural. **TIKU V3** incorpora el tutor opcional con clave propia de DeepSeek, respuestas en Markdown y presupuesto local.

## 👥 Equipo

Curso: Arquitectura del Computador II (Grupo 1)<br>
Docente: **Jorge Zenon Leiva Povis**

- Tom Jordan Pérez López
- Ricardo Gaspar Reyes Campos
- Jonathan Gadiel Leon Cruz
- José Antonio Arredondo Tomairo
- Zhaid Genaro Candia Usca

## Alcance y funcionamiento sin conexión

La entrega de escritorio para Windows de 64 bits (`dist/TIKU.exe`) empaqueta Python, Qt y todos los recursos necesarios. La simulación, el ensamblador local, los ejemplos integrados, la guía por fases, los inspectores de bloques y LED, el audio táctil y la referencia local de instrucciones funcionan **100 % sin Internet**.

La conexión de red se utiliza únicamente cuando el usuario configura su propia clave de DeepSeek para el **Tutor IA** o durante la instalación inicial de dependencias desde PyPI al ejecutar desde código fuente.

## ✨ Características

- **Experiencia táctil inspirada en Super Mario Maker:** Editor sobre cuadrícula con fichas arrastrables vivas, elevación elástica al pasar el ratón, encaje con rebote y partículas, borrador interactivo, limpieza total con cohete de reinicio y efectos de sonido procedurales en cada gesto.
- Construye programas con las 18 instrucciones RV32I. Edita registros, inmediatos y etiquetas en la pista o importa un archivo `.s` en UTF-8 de hasta `64 KiB`. Usa **Guardar** para añadirlo a **Mis programas**, **Más** para duplicar o renombrar y **Eliminar** para retirar un programa personal tras confirmarlo. Puedes duplicar un ejemplo integrado.
- **Camino de datos interactivo por fases:** Avanza fase por fase con **Paso** o de forma continua con **Ejecutar** y **Pausar**, observando el flujo de paquetes sobre el PC, los registros y la memoria (en el ejemplo inicial, la tercera instrucción escribe `x3 = 12` y deja `PC = 0x000C` en Escritura).
- **Inspectores en vivo y múltiples bases:** Haz clic en cualquier bloque del procesador o LED de control para consultar su función y estado actual; interpreta valores en **Hex**, **Dec** o **Bin** y recorre un historial de los últimos **256 pasos**.
- **Limpieza segura y reversible:** Devuelve fichas a la biblioteca, usa el **Borrador**, o mantén pulsado **Limpiar todo** (`~850 ms`) para vaciar la pista con caída física de tarjetas. Recupera cambios al instante con **Deshacer** o `Ctrl+Z`.
- **Tutor IA conectado a DeepSeek (BYOK):** Explica la fase en inspección (**Explicar paso**), propone fichas validadas por el ensamblador local (**Proponer** con vista previa obligatoria antes de insertar) y genera ejercicios verificables (**Ejercicio**, hasta 3 **Pistas** graduales y **Comprobar** contra el estado real del simulador).
- **Referencia local de respaldo:** Si DeepSeek no está configurado o falla la conexión, puedes consultar la guía por fases o escribir el nombre de una instrucción en el Tutor IA para abrir la **Referencia local**.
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

## 🤖 Configurar el Tutor IA (DeepSeek BYOK)

1. Inicia sesión en el [portal de claves de DeepSeek](https://platform.deepseek.com/api_keys), crea una clave y cópiala (**Usage** muestra el consumo y **Top up** permite recargar saldo).
2. En TIKU abre **Tutor TIKU → Clave** y pega la clave en el campo enmascarado.
   - Marca **Recordar en este equipo** para guardarla cifrada por Windows para tu usuario.
   - Déjala desmarcada para usarla solo en la sesión actual.
3. Pulsa **Guardar clave → Comprobar saldo** para confirmar la conexión. Para cambiarla, guarda una nueva clave; **Retirar** borra la copia local (para invalidarla, revócala en el portal).
4. Cierra el panel **Clave** y usa:
   - **Explicar paso:** consulta la fase que estás inspeccionando.
   - **Proponer:** describe un objetivo, revisa la vista previa validada y elige **Aceptar e insertar** o **Descartar**.
   - **Ejercicio, Pista y Comprobar:** genera una tarea, pide hasta 3 pistas graduales y verifica tu resultado contra el simulador.

### Privacidad y control del asistente
- TIKU envía por **HTTPS** solo tu consulta y el contexto acotado del simulador necesario para responder, conservando hasta **6 intercambios** recientes.
- Todo envío es cancelable, el ensamblador local valida cualquier ficha propuesta y la aplicación exige aprobación explícita antes de modificar el borrador.
- **Consumo** muestra los tokens locales del día y permite ajustar los límites o desactivar la conexión. Los valores iniciales son 8 192 tokens estimados de entrada, 1 024 de salida por solicitud, tres llamadas y un reintento por interacción, y 50 000 tokens diarios. **Nueva** limpia el chat y **Copiar código** copia el último bloque. [Validación](docs/validacion.md)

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
