"""Síntesis de voz local con Piper, más tonos cortos de confirmación y alarma."""

import numpy as np
import sounddevice as sd
from piper import PiperVoice, SynthesisConfig

# length_scale de Piper: > 1 habla más despacio, < 1 más rápido.
VELOCIDAD_MIN, VELOCIDAD_MAX, PASO_VELOCIDAD = 0.7, 1.6, 0.15


def tono(frecuencias: list[float], ms: int = 120, volumen: float = 0.25,
         frecuencia_muestreo: int = 22050) -> tuple[np.ndarray, int]:
    """Uno o varios pitidos seguidos, con rampa para que no hagan clic."""
    trozos = []
    for f in frecuencias:
        t = np.arange(int(frecuencia_muestreo * ms / 1000)) / frecuencia_muestreo
        onda = np.sin(2 * np.pi * f * t)
        rampa = np.minimum(1, np.minimum(t, t[::-1]) / 0.01)
        trozos += [onda * rampa, np.zeros(int(frecuencia_muestreo * 0.05))]
    audio = np.concatenate(trozos) * volumen * 32767
    return audio.astype(np.int16), frecuencia_muestreo


class Sintetizador:
    def __init__(self, ruta_voz: str, velocidad: float = 1.0):
        self.voz = PiperVoice.load(ruta_voz)
        self.velocidad = velocidad
        # Caché de frases ya sintetizadas: las respuestas fijas ("no te he oído
        # bien", la ayuda, los pasos al repetirlos) suenan sin esperar a Piper.
        self.cache: dict[tuple[str, float], tuple[np.ndarray, int]] = {}
        self.pitido = tono([880], ms=90)
        self.alarma = tono([660, 880, 660, 880], ms=160, volumen=0.4)

    def precargar(self, frases: list[str]):
        for frase in frases:
            self.sintetizar(frase)

    def cambiar_velocidad(self, accion: str):
        delta = PASO_VELOCIDAD if accion == "mas_lento" else -PASO_VELOCIDAD
        self.velocidad = min(VELOCIDAD_MAX, max(VELOCIDAD_MIN, self.velocidad + delta))

    def sintetizar(self, texto: str) -> tuple[np.ndarray, int]:
        clave = (texto, round(self.velocidad, 2))
        if clave not in self.cache:
            config = SynthesisConfig(length_scale=self.velocidad)
            trozos = list(self.voz.synthesize(texto, syn_config=config))
            audio = np.concatenate([t.audio_int16_array for t in trozos])
            self.cache[clave] = (audio, trozos[0].sample_rate)
        return self.cache[clave]

    def empezar(self, audio: np.ndarray, frecuencia: int):
        """Empieza a reproducir sin esperar (para el pitido de "te he oído")."""
        sd.play(audio, frecuencia)

    def reproducir(self, audio: np.ndarray, frecuencia: int):
        """Espera a que acabe lo que estuviera sonando, reproduce y bloquea hasta terminar."""
        sd.wait()
        sd.play(audio, frecuencia)
        sd.wait()
