# Asistente de cocina manos libres

Proyecto de la asignatura Sistemas Interactivos Inteligentes. Un asistente que te guía por una receta paso a paso hablando, y al que le hablas mientras cocinas: "siguiente", "repíteme", "ve al paso tres", "¿cuántos huevos necesitaba?".

Todo se ejecuta en local: el audio no sale del ordenador.

## Qué hace

- Reconocimiento de voz en español con [Vosk](https://alphacephei.com/vosk/) (modelo pequeño, funciona en CPU).
- Síntesis de voz con [Piper](https://github.com/rhasspy/piper), con caché de frases y velocidad ajustable ("habla más despacio").
- Intenciones por reglas: siguiente, anterior, repetir, ir a un paso, empezar de nuevo, en qué paso estoy, cantidad de un ingrediente, ingredientes del paso, temporizadores, cambiar de receta, ayuda y salir.
- Cantidades para otro número de personas, de 1 a 12: "tortilla para dos", "somos tres" o, a mitad de receta, "ahora somos seis". Se redondean a cifras fáciles de medir.
- Temporizadores por voz. Si el paso tiene tiempo en la receta, basta con decir "pon el temporizador". El aviso suena aunque el usuario no esté hablando, pero nunca le corta a mitad de frase.
- Gestor de diálogo con estados (eligiendo receta, cocinando, fin), confirmación antes de salir o de cambiar de receta a mitad, y ayuda que se amplía si no se entiende al usuario varias veces seguidas.
- Si la confianza del reconocimiento es baja, pide repetir en lugar de actuar. Al tercer fallo seguido sugiere qué hacer (ruido, distancia al micrófono).
- Pitido corto nada más oír una frase, para que el usuario sepa que se le ha oído antes de que llegue la respuesta hablada.
- El micrófono se silencia mientras el asistente habla, para que no se oiga a sí mismo.
- Se registra la latencia de cada respuesta en `logs/latencia.csv`, y `scripts/analizar_log.py` la resume.

## Requisitos

- Python 3.10 o superior.
- Micrófono y altavoces.
- En Linux, PortAudio: `sudo apt install libportaudio2`. En Windows y macOS viene incluido con `sounddevice`.
- Unos 100 MB de disco para los modelos.

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python scripts/descargar_modelos.py
```

## Ejecución

Con voz:

```bash
python -m cocina
```

Sin micrófono, escribiendo por consola (útil para probar el diálogo):

```bash
python -m cocina --texto
```

Escenario de demostración: "quiero hacer tortilla para dos", "siguiente", "vale", "siguiente", "pon el temporizador", "¿cuánto falta?", "¿cuántos huevos necesitaba?", "repíteme", "ve al paso cuatro", "¿qué ingredientes necesito?", "ahora somos tres", "habla más despacio", "adiós", "sí".

En modo texto los temporizadores funcionan, pero el aviso aparece al pulsar Intro.

Si faltan los modelos o no hay micrófono, el programa lo dice y explica qué hacer.

## Página web (opcional)

Además de la voz, el asistente puede enseñar lo que pasa en una página web local:

```bash
python -m cocina --web            # voz + página web
python -m cocina --texto --web    # sin micrófono: se escribe o se pulsa en la página
```

Se abre sola en el navegador (si no, entra en http://127.0.0.1:8000). Muestra:

- el paso actual en grande, con una barra de progreso;
- los temporizadores con cuenta atrás;
- los ingredientes, con los del paso actual resaltados;
- la conversación en burbujas, con la confianza del reconocimiento;
- si el asistente está escuchando, pensando o hablando.

También tiene botones grandes (anterior, repetir, siguiente) y una caja para escribir. Sirven de alternativa a la voz cuando hay mucho ruido. Lo que se escribe o se pulsa pasa por el mismo diálogo que lo que se dice.

No hace falta instalar nada más: el servidor usa solo la biblioteca estándar de Python y escucha solo en `127.0.0.1`, así que no es visible desde otros equipos y nada sale del ordenador. Si el puerto 8000 está ocupado: `python -m cocina --web --puerto 8001`.

La API que usa la página:

| Ruta | Qué hace |
|---|---|
| `GET /api/estado` | Estado actual en JSON: receta, paso, ingredientes, temporizadores |
| `GET /api/eventos` | Eventos en directo (Server-Sent Events): cada frase y cada cambio de estado |
| `POST /api/decir` | `{"texto": "siguiente"}`: como si el usuario lo hubiera dicho |

## Resumen de la latencia

Para resumir el log de una sesión:

```bash
python scripts/analizar_log.py --desde 2026-12-03T10:00 --hasta 2026-12-03T10:15
```

## Configuración

`config.yaml` define las rutas de los modelos, la carpeta de recetas, la confianza mínima del reconocimiento, la velocidad de la voz y si suenan los pitidos. Las recetas son ficheros JSON en `recetas/`: cada ingrediente lleva nombre, cantidad y unidad, y cada paso indica qué ingredientes usa.

## Estructura

```
src/cocina/
  __main__.py   punto de entrada y lectura de la configuración
  app.py        bucle de interacción y registro de latencia
  asr.py        micrófono + Vosk
  tts.py        Piper + reproducción
  nlu.py        frase -> intención y entidades
  dialogo.py    estado de la sesión y respuestas
  recetas.py    carga y consulta de recetas, y cantidades dichas en voz alta
  temporizador.py  temporizadores sin hilos
  web.py        servidor local y API para la página web
  pagina/index.html  la página (HTML, CSS y JavaScript, sin dependencias)
recetas/        recetas en JSON
scripts/        descarga de modelos y análisis del log
```

## Limitaciones conocidas

- La latencia registrada mide desde que Vosk da la frase por terminada hasta que empieza a sonar la respuesta. No incluye el silencio que Vosk espera para decidir que has acabado de hablar.
- No se puede interrumpir al asistente mientras habla, porque el micrófono está silenciado para evitar el eco.
- Un aviso de temporizador espera a que el usuario termine de hablar, así que puede llegar unos segundos tarde.
- El tiempo que se tarda en sintetizar no se oculta todavía con streaming: la respuesta empieza a sonar cuando está sintetizada entera (salvo si está en caché).
- El reconocimiento empeora con ruido de cocina (extractor, agua).
- Las intenciones son por palabras clave; frases fuera de ese vocabulario no se entienden.
