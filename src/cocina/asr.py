"""Reconocimiento de voz local con Vosk leyendo del micrófono."""

import json
import queue
from dataclasses import dataclass
from typing import Callable

import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel


@dataclass
class Transcripcion:
    texto: str
    confianza: float


class Reconocedor:
    def __init__(self, ruta_modelo: str, frecuencia: int = 16000):
        SetLogLevel(-1)
        self.frecuencia = frecuencia
        self.modelo = Model(ruta_modelo)
        self.cola: queue.Queue[bytes] = queue.Queue()
        self.escuchando = True
        # Bloques de 0,25 s: cada cuánto se comprueba si hay que interrumpir la escucha.
        self.stream = sd.RawInputStream(
            samplerate=frecuencia, blocksize=frecuencia // 4, dtype="int16",
            channels=1, callback=self._callback,
        )
        self.stream.start()

    def _callback(self, datos, frames, tiempo, estado):
        # Mientras el asistente habla se descarta el audio para que no se oiga a sí mismo.
        if self.escuchando:
            self.cola.put(bytes(datos))

    def pausar(self):
        self.escuchando = False

    def reanudar(self):
        # Se vacía lo que pudiera quedar del eco de la última respuesta.
        while not self.cola.empty():
            self.cola.get_nowait()
        self.escuchando = True

    def escuchar(self, interrumpir: Callable[[], bool] = lambda: False) -> Transcripcion | None:
        """Bloquea hasta que el usuario dice una frase completa.

        Devuelve None si `interrumpir()` pide cortar la escucha, por ejemplo
        porque ha terminado un temporizador y hay que avisar.
        """
        rec = KaldiRecognizer(self.modelo, self.frecuencia)
        rec.SetWords(True)
        hablando = False
        while True:
            # No se corta al usuario a mitad de frase: se espera a que acabe.
            if not hablando and interrumpir():
                return None
            try:
                bloque = self.cola.get(timeout=0.25)
            except queue.Empty:
                continue
            if not rec.AcceptWaveform(bloque):
                hablando = bool(json.loads(rec.PartialResult()).get("partial"))
            else:
                hablando = False
                resultado = json.loads(rec.Result())
                texto = resultado.get("text", "")
                if not texto:
                    continue
                palabras = resultado.get("result", [])
                confianza = sum(p["conf"] for p in palabras) / len(palabras) if palabras else 0.0
                return Transcripcion(texto, confianza)

    def cerrar(self):
        self.stream.stop()
        self.stream.close()
