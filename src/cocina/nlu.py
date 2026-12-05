"""Comprensión del lenguaje: convierte una frase en una intención con entidades.

Son reglas por palabras clave. Es deliberadamente simple para que sea
explicable y predecible: la misma frase da siempre la misma intención, y si
falla se sabe por qué (ver Unidad V, "intents y slots").
"""

import re
import unicodedata
from dataclasses import dataclass, field

NUMEROS = {
    "un": 1, "uno": 1, "una": 1, "primer": 1, "primero": 1,
    "dos": 2, "segundo": 2, "tres": 3, "tercero": 3, "tercer": 3,
    "cuatro": 4, "cuarto": 4, "cinco": 5, "quinto": 5, "seis": 6, "sexto": 6,
    "siete": 7, "septimo": 7, "ocho": 8, "octavo": 8, "nueve": 9, "noveno": 9,
    "diez": 10, "decimo": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veinticinco": 25,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
}

# Palabras que, dichas solas, significan "sí". Se usan para confirmar y,
# fuera de una confirmación, para avanzar ("vale" cuando el paso está hecho).
AFIRMACIONES = r"(si|vale|ok|okay|venga|claro|de acuerdo|correcto|eso es)"
NEGACIONES = r"(no|mejor no|cancela|cancelar|no quiero|para nada)"

# Un número dicho con cifras o con palabras ("2", "dos").
NUMERO = r"\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|veinte|treinta"

# El orden importa: se devuelve la primera intención que coincide.
PATRONES = [
    ("afirmar", [rf"^{AFIRMACIONES}( {AFIRMACIONES})*$"]),
    ("negar", [rf"^{NEGACIONES}$"]),
    ("cancelar_temporizador", [r"\b(cancela|quita|para|apaga|borra)\w*\b.*\b(temporizador|alarma|cronometro)"]),
    ("tiempo_restante", [r"\bcuant[oa] (tiempo )?(falta|queda)", r"\b(falta|queda) mucho\b"]),
    ("temporizador", [r"\b(temporizador|alarma|cronometro|avisame)\b"]),
    ("salir", [r"\b(salir|adios|terminar|para ya|apagate)\b"]),
    ("cambiar_receta", [r"\b(otra receta|cambia\w* de receta|cambia\w* la receta)\b"]),
    ("reiniciar", [r"\b(desde el (principio|inicio|primer paso)|(empie|empez|comienz|comenz)\w* (de nuevo|otra vez|desde)|(vuelve|volver|vamos|volvemos) a (empezar|comenzar)|reinici\w*|al (principio|inicio))\b"]),
    ("velocidad", [r"\bmas (despacio|lento|rapido|deprisa)\b", r"\bhabla (mas )?(despacio|lento|rapido|deprisa)\b"]),
    ("personas", [rf"\b(?:para|somos|seremos|vamos a ser)\s+({NUMERO})\b(?!\s*(?:minutos?|segundos?|horas?|paso))",
                  rf"\b({NUMERO})\s+(?:personas?|comensales|raciones)\b"]),
    ("estado", [r"^(hola|buenas|buenos dias|buenas tardes|buenas noches)\b", r"\b(que (hago|toca) ahora|en que paso (estoy|voy|estamos)|donde (estoy|estamos|iba|ibamos)|por donde (voy|iba|ibamos))\b"]),
    ("ir_a_paso", [r"\b(ve|ir|vuelve|vete|pasa|salta|repit\w*|dime|lee\w*)\b.*\bpaso\b"]),
    ("anterior", [r"\b(anterior|atras|paso previo)\b"]),
    ("siguiente", [r"^ya$", r"\b(siguientes?|siguiendo|sigue|seguimos|continua|continuamos|adelante|proximo|hecho|listo|lista|ya estan?|ya lo tengo)\b"]),
    ("ingredientes", [r"\bingredientes\b"]),
    ("repetir", [r"\b(repite|repiteme|repitelo|repita|repitas|repetir|otra vez|como era|no te he oido|no te oi|que has dicho)\b"]),
    ("cantidad", [r"\bcuant[oa]s?\b", r"\bcantidad\b"]),
    ("ingredientes", [r"\bingredientes?\b", r"\bque (necesito|me hace falta)\b"]),
    ("elegir_receta", [r"\b(quiero|vamos a|hacer|preparar|cocinar|receta)\b"]),
    ("ayuda", [r"\b(ayuda|que puedo decir|opciones|que se puede hacer)\b"]),
]


@dataclass
class Intencion:
    nombre: str
    texto: str
    entidades: dict = field(default_factory=dict)


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes ni signos, para que "¿Repíteme?" y "repiteme" sean iguales."""
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^\w\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def extraer_numero(texto: str) -> int | None:
    cifra = re.search(r"\d+", texto)
    if cifra:
        return int(cifra.group())
    palabras = texto.split()
    for i, palabra in enumerate(palabras):
        if palabra in NUMEROS:
            valor = NUMEROS[palabra]
            # "treinta y cinco", "cuarenta y dos"
            if valor >= 30 and i + 2 < len(palabras) and palabras[i + 1] == "y" and palabras[i + 2] in NUMEROS:
                valor += NUMEROS[palabras[i + 2]]
            return valor
    return None


def extraer_duracion(texto: str) -> int | None:
    """Segundos de un temporizador: "diez minutos", "media hora", "30 segundos"."""
    if "media hora" in texto:
        return 30 * 60
    if re.search(r"\b(una|1) hora\b", texto):
        return 60 * 60
    if "medio minuto" in texto:
        return 30
    # El número va normalmente detrás de "temporizador": así "un temporizador"
    # no se lee como "1". Si no hay nada detrás ("diez minutos de temporizador"),
    # se busca en la frase entera sin los artículos.
    # Solo se acepta un número si va con su unidad ("cinco minutos") o detrás
    # de "de" ("temporizador de diez"). Así un "uno" suelto mal reconocido
    # ("uno el temporizador" en vez de "pon el temporizador") no pone 1 minuto,
    # y se usa el tiempo del paso.
    con_unidad = re.search(r"\b(segundos?|minutos?|horas?)\b", texto)
    partes = re.split(r"\b(?:temporizador|alarma|cronometro|avisame)\b", texto)
    cola = partes[-1]
    numero = None
    if con_unidad:
        numero = extraer_numero(cola)
        if numero is None:
            numero = extraer_numero(" ".join(p for p in texto.split() if p not in ("un", "una")))
    elif re.match(r"\s*(de|en)\s", cola):
        numero = extraer_numero(cola)
    if numero is None:
        return None
    if re.search(r"\bsegundos?\b", texto):
        return numero
    if re.search(r"\bhoras?\b", texto):
        return numero * 3600
    return numero * 60  # por defecto, minutos


def interpretar(texto: str) -> Intencion:
    limpio = normalizar(texto)
    for nombre, patrones in PATRONES:
        if any(re.search(p, limpio) for p in patrones):
            intencion = Intencion(nombre, limpio)
            if nombre == "ir_a_paso":
                # Solo cuenta el número que va detrás de "paso".
                cola = limpio.split("paso", 1)[1]
                intencion.entidades["paso"] = extraer_numero(cola)
                # "repíteme el paso" sin número es repetir el actual, no saltar.
                if intencion.entidades["paso"] is None and re.search(r"\b(repit\w*|dime|lee\w*)\b", limpio):
                    intencion = Intencion("repetir", limpio)
            elif nombre == "temporizador":
                intencion.entidades["segundos"] = extraer_duracion(limpio)
            elif nombre == "personas":
                intencion.entidades["personas"] = extraer_numero(re.sub(r"\b(un|una) (receta|tortilla|ensalada)\b", "", limpio))
            elif nombre == "velocidad":
                lento = re.search(r"\b(despacio|lento)\b", limpio)
                intencion.entidades["sentido"] = "lento" if lento else "rapido"
            return intencion
    return Intencion("desconocida", limpio)
