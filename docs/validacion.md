# Validación de TIKU 1.0

## Resultados del 8 de diciembre de 2026

Windows 11 26H2 de 64 bits, compilación 26300, Intel Core i9-14900HX, Python 3.12.14, Qt 6.12.1, pytest 9.2.0 y PyInstaller 6.22.3.

| Comprobación | Resultado observado |
| --- | --- |
| Suite nativa Windows (pytest -v -s) | 71 aprobadas en 15,85 s. |
| Ejecución automática con QTimer | 10 000 instrucciones en 10,828 s. El bucle dejó x1 = 5000 y la sesión pausó al alcanzar el límite. |
| Pausa automática solicitada por el usuario | 4,94 ms desde el clic hasta confirmar En pausa. El contador quedó estable después de la pausa. |
| Animación de paquetes durante WB | 41 eventos de pintado en 0,6541 s, equivalentes a 61,16 actualizaciones/s en la muestra. Se midió la vista Qt durante un caso, con ventana de 1280 × 720 unidades lógicas y escala 1,5. |
| Ejecutable generado | TIKU.exe, 57 510 872 bytes. Se abrió con PATH limitado a los directorios de Windows y ejecutó la suma con UI Automation. Finalizó en Paso 3/3 con x3 = 12, PC = 0x000C y guía de WB. |
| Contraste del texto de las fichas | Contraste calculado de 5,02:1 a 6,29:1 sobre los extremos claros de los cinco degradados. |

SHA-256 de dist/TIKU.exe

~~~text
638908d91d416e98704b199a36bc21517bcbc8e728e23dbe15810d49a7ce99b4
~~~

## Cobertura

| SRS 0.8 | Verificación |
| --- | --- |
| RF-01 | test_ui comprueba inserción, ranura, reordenamiento, devolución AABB, borrado, limpieza mantenida y deshacer. |
| RF-02 a RF-05 | test_core, test_storage y test_ui cubren ejemplos inmutables, archivos .s, vista de máquina, diagnósticos, inicialización y persistencia. |
| RF-06 a RF-11 | test_session y test_ui verifican cuatro fases, PC sincronizado, pausa, reinicio, equivalencia por lotes, errores atómicos y límite automático. Una prueba nativa adicional reprodujo IF, ID, EX y WB y comprobó que la instantánea se conservara. |
| RF-12 a RF-15 | Las pruebas Qt recorren ocho bloques y cuatro LED, zoom/pan, pantalla completa, guía, filtro, bases y ampliación. test_session comprueba las 256 trazas. |
| RF-16 | El motor sintetiza PCM para gestos, lanzamientos y llegadas. Queda pendiente la evaluación auditiva en los equipos del aula. |
| RNF-02, 03 y 07 | Se ejecutaron inspecciones a 1280 × 720, controles de teclado, foco, contraste de fichas y una muestra de pintado. La validación de accesibilidad y fluidez por dispositivo queda abierta. |
| RNF-05, 06, 08, 09 y 11 | Se comprobaron semántica y codificación, presupuesto de tiempo, núcleo independiente de Qt, catálogo único y estado coherente. |
| RNF-01, 04 y 10 | Pendientes la prueba con estudiantes y la ejecución de los seis ejemplos del paquete en un Windows limpio, con la red desactivada y sin Python instalado. |
| RF-17 a RF-20, RNF-12 y RNF-13 | Tutor conectado y sus criterios de validación para una propuesta posterior. |

## Resultados de los ejemplos

Se observaron los mismos estados arquitectónicos finales con Paso y Ejecutar.

| Ejemplo | Instrucciones | PC final | Resultado |
| --- | ---: | --- | --- |
| Suma de enteros | 3 | 0x000C | x3 = 12 |
| Aritmética y lógica | 11 | 0x002C | x3…x11 = 3, 2, 7, 5, 0, 11, 1, 6, 3 |
| Memoria little-endian | 4 | 0x0010 | x6 = 291, bytes 23 01 00 00 en 0x1004 |
| Bucle con contador | 10 | 0x0010 | x1 = 0, x2 = 3 |
| Bifurcación condicional | 5 | 0x001C | x3 = x4 = 1 |
| Subrutina y retorno | 6 | 0x0018 | x1 = 4, x5 = 9, x6 = x7 = 10 |

## Referencias y decisiones de implementación

- La SRS 0.8 y el contrato v1.6 sustituyen el editor de texto y el paso por instrucción del primer avance. El constructor produce un listado de solo lectura y Paso recorre una fase por clic. El motor confirma la instrucción al crear la traza. El PC visible conserva el origen hasta WB.
- Se respetaron las coordenadas de los ocho bloques y de los 15 buses del prototipo v7. El tamaño de la guía sigue los 500 × 92 del contrato y de la SRS. La guía visual menciona también 510 × 92.
- El prototipo muestra una demostración del tutor en el constructor. La entrega implementa la guía determinista de la línea base. El audio se sintetiza con Qt Multimedia en lugar de Web Audio.
- El video de referencia dura 44,20 s. La secuencia muestra ejecución de memoria, devolución de una ficha, carga de limpieza, borrado y arrastre, suma fase por fase y retorno de una subrutina. El canal de audio presenta ráfagas y tonos asociados a esas acciones.
- Las [capturas de suma](../public/evidencias/01_suma_escritura.png), [memoria](../public/evidencias/02_memoria_inspector.png) y [arrastre](../public/evidencias/03_constructor_arrastre.png) se tomaron de la aplicación Qt. Los [diagramas SVG](../public/diagramas) conservan sus formas y textos editables.

Los comandos de instalación, pruebas y compilación están en el [README](../README.md).
