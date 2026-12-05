"""Temporizadores de cocina.

No usa hilos: guarda cuándo vence cada temporizador y el bucle principal
pregunta qué ha vencido. Así el diálogo se puede probar con un reloj falso.
"""

import time
from dataclasses import dataclass
from typing import Callable


@dataclass
class Temporizador:
    etiqueta: str
    segundos: int
    fin: float


def decir_duracion(segundos: float) -> str:
    """Duración en palabras que se entiendan al oírlas: "3 minutos y 20 segundos"."""
    segundos = max(0, round(segundos))
    minutos, resto = divmod(segundos, 60)
    if minutos == 0:
        return "1 segundo" if resto == 1 else f"{resto} segundos"
    texto = "1 minuto" if minutos == 1 else f"{minutos} minutos"
    # Por encima de 5 minutos los segundos no aportan y alargan la frase.
    if resto and minutos < 5:
        texto += f" y {resto} segundos"
    return texto


class Temporizadores:
    def __init__(self, reloj: Callable[[], float] = time.monotonic):
        self.reloj = reloj
        self.activos: list[Temporizador] = []

    def crear(self, segundos: int, etiqueta: str) -> Temporizador:
        t = Temporizador(etiqueta, segundos, self.reloj() + segundos)
        self.activos.append(t)
        self.activos.sort(key=lambda x: x.fin)
        return t

    def restantes(self) -> list[tuple[Temporizador, float]]:
        ahora = self.reloj()
        return [(t, t.fin - ahora) for t in self.activos]

    def vencidos_pendientes(self) -> bool:
        """True si algún temporizador ha terminado y aún no se ha avisado."""
        ahora = self.reloj()
        return any(t.fin <= ahora for t in self.activos)

    def vencidos(self) -> list[Temporizador]:
        """Devuelve y quita los temporizadores que ya han terminado."""
        ahora = self.reloj()
        listos = [t for t in self.activos if t.fin <= ahora]
        self.activos = [t for t in self.activos if t.fin > ahora]
        return listos

    def cancelar_todos(self) -> int:
        n = len(self.activos)
        self.activos.clear()
        return n
