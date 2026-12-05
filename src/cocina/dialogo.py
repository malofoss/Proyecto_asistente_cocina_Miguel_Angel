"""Gestor de diálogo: guarda el estado de la sesión de cocina y decide qué responder.

Estados:
    ELIGIENDO -> el usuario todavía no ha escogido receta.
    COCINANDO -> hay una receta activa y un paso actual (0 = aún no ha empezado).
    FIN       -> el usuario ha pedido salir.

Además del estado hay dos datos que cambian cómo se interpreta la siguiente
frase, y por eso se guardan explícitamente:
    pendiente -> una acción que espera un "sí" o un "no" (salir, cambiar de receta).
    fallos    -> cuántas veces seguidas no se ha entendido al usuario; la ayuda
                 se va ampliando en lugar de repetir siempre la misma frase.
"""

import re
from dataclasses import dataclass
from enum import Enum, auto

from .nlu import Intencion, normalizar
from .recetas import Receta
from .temporizador import Temporizadores, decir_duracion

AYUDA_ELIGIENDO = "Dime qué receta quieres, por ejemplo: quiero hacer {ejemplo}."
AYUDA_COCINANDO = (
    "Puedes decir: siguiente, anterior, repíteme, ve al paso tres, "
    "qué ingredientes necesito, cuántos huevos, pon un temporizador de diez minutos, "
    "o habla más despacio."
)


def enumerar(cosas: list[str]) -> str:
    """["a", "b", "c"] -> "a, b y c", como se diría en voz alta."""
    if len(cosas) <= 1:
        return "".join(cosas)
    return ", ".join(cosas[:-1]) + " y " + cosas[-1]


class Estado(Enum):
    ELIGIENDO = auto()
    COCINANDO = auto()
    FIN = auto()


@dataclass
class Respuesta:
    texto: str
    terminar: bool = False
    # Acción para la capa de audio, por ejemplo cambiar la velocidad de la voz.
    accion: str | None = None


class Dialogo:
    def __init__(self, recetas: list[Receta], temporizadores: Temporizadores | None = None):
        self.recetas = recetas
        self.temporizadores = temporizadores or Temporizadores()
        self.estado = Estado.ELIGIENDO
        self.receta: Receta | None = None
        self.paso = 0
        self.ultima = ""
        self.pendiente: str | None = None
        self.fallos = 0
        # Para cuántas personas se cocina; None = las de la receta.
        self.personas: int | None = None

    # ------------------------------------------------------------------ entrada

    def bienvenida(self) -> Respuesta:
        return self._decir(
            f"Hola, soy un asistente automático de cocina. ¿Qué quieres cocinar? "
            f"Tengo {self._nombres()}. Puedes decirme también para cuántas personas. "
            f"Si te pierdes, di ayuda."
        )

    def procesar(self, intencion: Intencion) -> Respuesta:
        if self.pendiente:
            return self._confirmar(intencion)

        nombre = intencion.nombre
        if nombre == "desconocida":
            # Al elegir receta basta con decir su nombre ("ensalada césar").
            if self.estado is Estado.ELIGIENDO and self._receta_en(intencion.texto):
                return self._elegir(intencion)
            return self._no_entendido()
        self.fallos = 0

        if nombre == "salir":
            return self._salir()
        if nombre == "ayuda":
            return self._decir(self._ayuda())
        if nombre == "repetir":
            return Respuesta(self.ultima or "Todavía no he dicho nada.")
        if nombre == "velocidad":
            if intencion.entidades.get("sentido") == "lento":
                return Respuesta("Vale, hablaré más despacio.", accion="mas_lento")
            return Respuesta("Vale, hablaré más rápido.", accion="mas_rapido")
        if nombre == "tiempo_restante":
            return self._tiempo_restante()
        if nombre == "cancelar_temporizador":
            n = self.temporizadores.cancelar_todos()
            return self._decir("He quitado el temporizador." if n == 1 else
                               f"He quitado {n} temporizadores." if n else "No había ningún temporizador.")
        if nombre == "temporizador":
            return self._temporizador(intencion)
        if nombre == "estado":
            return self._decir(self._donde_estoy())
        if nombre == "personas":
            return self._personas(intencion)
        if self.estado is Estado.ELIGIENDO:
            return self._elegir(intencion)
        return self._cocinar(intencion)

    def procesar_oido(self, intencion: Intencion, confianza: float,
                      minima: float, dudosa: float) -> tuple[Respuesta, str]:
        """Decide según la confianza del reconocedor, por el coste del error (U2T3).

        - Por debajo de `minima`: casi seguro mal oído, se pide repetir.
        - Entre `minima` y `dudosa`: si la frase encaja con una orden conocida se
          ejecuta, porque todas se pueden deshacer ("anterior") o ya piden
          confirmación (salir, cambiar de receta). Si no encaja, se pide repetir.
        - Por encima de `dudosa`: se procesa normal.
        Devuelve la respuesta y la etiqueta para el log.
        """
        if confianza < minima:
            return self.no_oido(), "baja_confianza"
        if confianza < dudosa:
            conocida = intencion.nombre != "desconocida" or (
                self.estado is Estado.ELIGIENDO and self._receta_en(intencion.texto))
            if not conocida:
                return self.no_oido(), "baja_confianza"
        return self.procesar(intencion), intencion.nombre

    def no_oido(self) -> Respuesta:
        """El reconocedor ha oído algo pero con poca confianza: no se actúa, se pregunta."""
        self.fallos += 1
        if self.fallos >= 3:
            return Respuesta(
                "Sigo sin oírte bien. Puede que haya mucho ruido: acércate al micrófono "
                "o apaga el extractor, y repítelo despacio."
            )
        return Respuesta("Perdona, no te he oído bien. ¿Puedes repetirlo?")

    def avisos_temporizador(self) -> list[str]:
        """Frases para los temporizadores que han terminado desde la última consulta."""
        return [f"¡Tiempo! Ha terminado el temporizador {t.etiqueta}, de {decir_duracion(t.segundos)}.".replace("  ", " ")
                for t in self.temporizadores.vencidos()]

    def instantanea(self) -> dict:
        """Estado visible de la sesión, para pintarlo en la página web.

        Solo lectura: la web enseña el estado, pero quien lo cambia es siempre
        el diálogo (la web manda frases, igual que el micrófono).
        """
        receta = self.receta
        paso = receta.pasos[self.paso - 1] if receta and self.paso else None
        return {
            "estado": self.estado.name.lower(),
            "recetas": [r.nombre for r in self.recetas],
            "receta": receta.nombre if receta else None,
            "raciones": receta.raciones if receta else None,
            "paso": self.paso,
            "total": len(receta.pasos) if receta else 0,
            "texto_paso": paso.texto if paso else None,
            "ingredientes": [
                {"texto": i.describir(), "en_paso": bool(paso and i.nombre in paso.ingredientes)}
                for i in (receta.ingredientes if receta else [])
            ],
            "temporizadores": [
                {"etiqueta": t.etiqueta, "segundos": t.segundos, "restantes": max(0, round(r))}
                for t, r in self.temporizadores.restantes()
            ],
            "pendiente": self.pendiente,
        }

    # ---------------------------------------------------------------- privados

    def _nombres(self) -> str:
        return enumerar([r.nombre for r in self.recetas])

    def _ayuda(self) -> str:
        if self.estado is Estado.ELIGIENDO:
            return AYUDA_ELIGIENDO.format(ejemplo=self.recetas[0].nombre)
        return AYUDA_COCINANDO

    def _no_entendido(self) -> Respuesta:
        # Primera vez: corto, para no castigar un fallo puntual del reconocedor.
        # Segunda y siguientes: se explica qué se puede decir en este momento.
        self.fallos += 1
        if self.fallos == 1:
            return Respuesta("No te he entendido. ¿Puedes decirlo de otra forma?")
        return Respuesta("No te he entendido. " + self._ayuda())

    def _confirmar(self, intencion: Intencion) -> Respuesta:
        accion = self.pendiente
        if intencion.nombre in ("afirmar", "salir", "cambiar_receta"):
            self.pendiente = None
            if accion == "salir":
                self.estado = Estado.FIN
                return Respuesta("Hasta luego, que aproveche.", terminar=True)
            self.temporizadores.cancelar_todos()
            self.estado, self.receta, self.paso = Estado.ELIGIENDO, None, 0
            return self._decir(f"De acuerdo. ¿Qué quieres cocinar? Tengo {self._nombres()}.")
        if intencion.nombre == "negar":
            self.pendiente = None
            return self._decir("Vale, seguimos. " + self._donde_estoy())
        # Cualquier otra cosa: se vuelve a preguntar, sin perder la acción pendiente.
        return Respuesta("Perdona, necesito que me digas sí o no.")

    def _en_mitad(self) -> bool:
        return self.estado is Estado.COCINANDO and 0 < self.paso < len(self.receta.pasos)

    def _salir(self) -> Respuesta:
        if self._en_mitad() or self.temporizadores.activos:
            self.pendiente = "salir"
            aviso = " y quitaré los temporizadores" if self.temporizadores.activos else ""
            if self._en_mitad():
                return Respuesta(f"Vas por el paso {self.paso}{aviso}. ¿Seguro que quieres salir? Di sí o no.")
            return Respuesta("Hay un temporizador en marcha y lo quitaré. ¿Seguro que quieres salir? Di sí o no.")
        self.estado = Estado.FIN
        return Respuesta("Hasta luego, que aproveche.", terminar=True)

    def _receta_en(self, texto: str) -> Receta | None:
        """La receta cuyo nombre (o su primera palabra) aparece en la frase."""
        palabras = set(texto.split())
        for receta in self.recetas:
            clave = normalizar(receta.nombre)
            # Basta con una palabra con significado del nombre: "césar",
            # "ensalada", "tortilla" o "patatas".
            importantes = {p for p in clave.split() if len(p) > 3}
            if clave in texto or receta.id in texto or importantes & palabras:
                return receta
        return None

    def _personas(self, intencion: Intencion) -> Respuesta:
        """"Tortilla para 2", "somos tres": cambia las cantidades de la receta."""
        n = intencion.entidades.get("personas")
        if not n or not 1 <= n <= 12:
            return self._decir("Puedo calcular las cantidades para entre 1 y 12 personas. Dime para cuántas.")
        otra = self._receta_en(intencion.texto)
        if self.estado is not Estado.ELIGIENDO and otra and otra.id != self.receta.id:
            return self._decir(f"Ya estamos con {self.receta.nombre}. Si quieres otra, di otra receta.")
        self.personas = n
        gente = "una persona" if n == 1 else f"{n} personas"
        if self.estado is Estado.ELIGIENDO:
            if self._receta_en(intencion.texto):
                return self._elegir(intencion)
            return self._decir(f"Vale, para {gente}. ¿Qué quieres cocinar? Tengo {self._nombres()}.")
        original = next(r for r in self.recetas if r.id == self.receta.id)
        self.receta = original.para(n)
        ingredientes = enumerar([i.describir() for i in self.receta.ingredientes])
        return self._decir(f"Vale, ahora para {gente}. Necesitas {ingredientes}.")

    def _elegir(self, intencion: Intencion) -> Respuesta:
        receta = self._receta_en(intencion.texto)
        if receta:
            if self.personas:
                receta = receta.para(self.personas)
            self.receta = receta
            self.estado = Estado.COCINANDO
            self.paso = 0
            ingredientes = enumerar([i.describir() for i in receta.ingredientes])
            return self._decir(
                f"Vamos con {receta.nombre} para "
                f"{'una persona' if receta.raciones == 1 else f'{receta.raciones} personas'}. "
                f"Necesitas {ingredientes}. Di siguiente cuando quieras empezar."
            )
        if intencion.nombre in ("elegir_receta", "afirmar"):
            return self._decir(f"No tengo esa receta. Puedo hacer {self._nombres()}.")
        # Ha pedido algo de cocinar (siguiente, ingredientes...) sin receta elegida.
        return self._decir(f"Primero dime qué receta quieres. Tengo {self._nombres()}.")

    def _cocinar(self, intencion: Intencion) -> Respuesta:
        receta = self.receta
        total = len(receta.pasos)
        nombre = intencion.nombre

        if nombre == "ir_a_paso" and intencion.entidades.get("paso") is None:
            nombre = "anterior" if "vuelve" in intencion.texto else "desconocida"
        if nombre == "afirmar":
            # "Vale" o "sí" mientras se cocina significa "hecho, sigamos".
            nombre = "siguiente"

        if nombre == "siguiente":
            if self.paso >= total:
                return self._decir("Ya has terminado la receta. Di otra receta o salir.")
            self.paso += 1
            return self._decir_paso()
        if nombre == "anterior":
            if self.paso <= 1:
                return self._decir("Estás en el primer paso. " + self._donde_estoy())
            self.paso -= 1
            return self._decir_paso()
        if nombre == "ir_a_paso":
            numero = intencion.entidades["paso"]
            if not 1 <= numero <= total:
                return self._decir(f"Esta receta tiene {total} pasos. Dime un número del 1 al {total}.")
            self.paso = numero
            return self._decir_paso()
        if nombre == "reiniciar":
            self.paso = 1
            return self._decir_paso()
        if nombre == "cambiar_receta":
            if self._en_mitad():
                self.pendiente = "cambiar_receta"
                return Respuesta(f"Vas por el paso {self.paso}. ¿Seguro que quieres dejar esta receta? Di sí o no.")
            self.estado, self.receta, self.paso = Estado.ELIGIENDO, None, 0
            return self._decir(f"¿Qué quieres cocinar? Tengo {self._nombres()}.")
        if nombre == "cantidad":
            ing = receta.buscar_ingrediente(intencion.texto)
            if ing is None:
                return self._decir("Ese ingrediente no está en esta receta. "
                                   "Pregúntame qué ingredientes necesito para oír la lista.")
            return self._decir(f"Necesitas {ing.describir()}.")
        if nombre == "ingredientes":
            # Por defecto, la lista completa de la receta. Solo si pide los de
            # "este paso" (o "ahora") se dicen los del paso actual.
            solo_paso = re.search(r"\b(este paso|paso actual|ahora)\b", intencion.texto)
            paso = receta.pasos[self.paso - 1] if self.paso else None
            if solo_paso and paso and paso.ingredientes:
                lista = [i for i in receta.ingredientes if i.nombre in paso.ingredientes]
                inicio = f"Para el paso {self.paso} necesitas "
            else:
                lista = receta.ingredientes
                inicio = "Necesitas "
            return self._decir(inicio + enumerar([i.describir() for i in lista]) + ".")
        if nombre == "elegir_receta":
            return self._decir(f"Ya estamos con {receta.nombre}. Si quieres otra, di otra receta.")
        return self._no_entendido()

    def _temporizador(self, intencion: Intencion) -> Respuesta:
        segundos = intencion.entidades.get("segundos")
        paso = self.receta.pasos[self.paso - 1] if self.estado is Estado.COCINANDO and self.paso else None
        if segundos is None and paso and paso.minutos:
            segundos = int(paso.minutos * 60)
        if not segundos:
            return Respuesta("¿De cuánto tiempo? Por ejemplo: pon un temporizador de diez minutos.")
        etiqueta = f"del paso {self.paso}" if paso else ""
        self.temporizadores.crear(segundos, etiqueta)
        return self._decir(f"Temporizador de {decir_duracion(segundos)}. Te aviso cuando acabe.")

    def _tiempo_restante(self) -> Respuesta:
        restantes = self.temporizadores.restantes()
        if not restantes:
            return Respuesta("No hay ningún temporizador en marcha.")
        partes = [f"{decir_duracion(r)} en el temporizador {t.etiqueta}".strip() for t, r in restantes]
        return Respuesta("Quedan " + enumerar(partes) + ".")

    def _donde_estoy(self) -> str:
        if self.estado is not Estado.COCINANDO:
            return f"¿Qué quieres cocinar? Tengo {self._nombres()}."
        if self.paso == 0:
            return f"Estamos con {self.receta.nombre} y aún no has empezado. Di siguiente para el primer paso."
        return self._texto_paso()

    def _texto_paso(self) -> str:
        total = len(self.receta.pasos)
        paso = self.receta.pasos[self.paso - 1]
        texto = f"Paso {self.paso} de {total}. {paso.texto}"
        if paso.minutos:
            # Feedforward: se dice qué se puede pedir justo cuando tiene sentido pedirlo.
            texto += " Si quieres, di pon el temporizador y te aviso."
        if self.paso == total:
            texto += " Este es el último paso."
        return texto

    def _decir_paso(self) -> Respuesta:
        return self._decir(self._texto_paso())

    def _decir(self, texto: str) -> Respuesta:
        self.ultima = texto
        return Respuesta(texto)
