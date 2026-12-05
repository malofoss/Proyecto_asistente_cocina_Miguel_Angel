"""Carga y consulta de recetas guardadas en JSON."""

import json
import math
from dataclasses import dataclass, field, replace
from pathlib import Path

from .nlu import normalizar

# Fracciones que se dicen con palabras: Piper leería "0.5" como "cero punto cinco".
FRACCIONES = {0.25: "un cuarto de", 0.5: "medio", 0.75: "tres cuartos de", 1.5: "uno y medio"}


def _femenino(palabra: str) -> bool:
    """Aproximación suficiente para las recetas: "cebolla" -> una, "diente" -> un."""
    return palabra.rstrip("s").endswith("a")


def _singular(palabras: str) -> str:
    """"rebanadas" -> "rebanada", "huevos" -> "huevo" (solo la primera palabra)."""
    primera, _, resto = palabras.partition(" ")
    if primera.endswith("es") and not primera.endswith(("ues", "aes")) and primera[-3] not in "aeiou":
        primera = primera[:-2]
    elif primera.endswith("s"):
        primera = primera[:-1]
    return f"{primera} {resto}".strip()


def decir_cantidad(cantidad: float, unidad: str, nombre: str) -> str:
    """Convierte cantidad + unidad + nombre en algo que suene natural en voz alta."""
    if cantidad <= 1:
        # "una rebanada", "un huevo", "media cucharada": en singular.
        if unidad:
            unidad = _singular(unidad)
        elif " " not in nombre:
            nombre = _singular(nombre)
    elif not unidad and " " not in nombre and not nombre.endswith("s"):
        # Al multiplicar: "una lechuga" -> "2 lechugas".
        nombre += "es" if nombre[-1] not in "aeiou" else "s"
    sustantivo = unidad or nombre
    if cantidad == 1:
        numero = "una" if _femenino(sustantivo.split()[0]) else "un"
    elif cantidad == 0.5:
        numero = "media" if _femenino(sustantivo.split()[0]) else "medio"
    elif cantidad in FRACCIONES:
        numero = FRACCIONES[cantidad]
    elif float(cantidad).is_integer():
        numero = str(int(cantidad))
    else:
        numero = str(cantidad).replace(".", ",")
    if unidad:
        return f"{numero} {unidad} de {nombre}"
    return f"{numero} {nombre}"


@dataclass
class Ingrediente:
    nombre: str
    cantidad: float
    unidad: str = ""

    def describir(self) -> str:
        if self.unidad == "pizca":
            return f"una pizca de {self.nombre}"
        return decir_cantidad(self.cantidad, self.unidad, self.nombre)


@dataclass
class Paso:
    texto: str
    ingredientes: list[str] = field(default_factory=list)
    minutos: float | None = None


@dataclass
class Receta:
    id: str
    nombre: str
    raciones: int
    ingredientes: list[Ingrediente]
    pasos: list[Paso]

    def para(self, personas: int) -> "Receta":
        """La misma receta con las cantidades para otro número de personas.

        Se redondea para que se pueda decir y medir en una cocina: los gramos y
        mililitros, de 5 en 5 o de 10 en 10; lo que se cuenta (huevos,
        cucharadas, rebanadas), en unidades enteras, con "media" si sale menos
        de una. La pizca se queda igual.
        """
        if personas == self.raciones:
            return self
        factor = personas / self.raciones
        nuevos = []
        for ing in self.ingredientes:
            if ing.unidad == "pizca":
                nuevos.append(ing)
                continue
            valor = ing.cantidad * factor
            if ing.unidad in ("gramos", "mililitros"):
                paso = 10 if valor >= 50 else 5
                valor = max(paso, math.floor(valor / paso + 0.5) * paso)
            elif valor < 0.75:
                valor = 0.5
            else:
                valor = max(1, math.floor(valor + 0.5))
            nuevos.append(replace(ing, cantidad=valor))
        return replace(self, raciones=personas, ingredientes=nuevos)

    def buscar_ingrediente(self, texto: str) -> Ingrediente | None:
        """Devuelve el ingrediente cuyo nombre aparece en el texto."""
        texto = normalizar(texto)
        palabras = {p.rstrip("s") for p in texto.split()}
        for ing in self.ingredientes:
            nombre = normalizar(ing.nombre)
            # Basta con una palabra del nombre, en singular o plural:
            # "huevo" encuentra "huevos" y "pollo" encuentra "pechuga de pollo".
            claves = {p.rstrip("s") for p in nombre.split() if len(p) > 2 and p not in ("de", "del", "con")}
            if nombre in texto or claves & palabras:
                return ing
        return None


def cargar_receta(ruta: Path) -> Receta:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return Receta(
        id=datos["id"],
        nombre=datos["nombre"],
        raciones=datos["raciones"],
        ingredientes=[Ingrediente(**i) for i in datos["ingredientes"]],
        pasos=[Paso(**p) for p in datos["pasos"]],
    )


def cargar_recetas(directorio: Path) -> list[Receta]:
    recetas = [cargar_receta(r) for r in sorted(directorio.glob("*.json"))]
    if not recetas:
        raise FileNotFoundError(f"No hay recetas en {directorio}. Revisa 'recetas_dir' en config.yaml.")
    return recetas
