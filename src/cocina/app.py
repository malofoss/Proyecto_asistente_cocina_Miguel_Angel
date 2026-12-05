"""Bucle principal de interacción: escuchar, interpretar, responder."""

import csv
import time
from datetime import datetime
from pathlib import Path

from .dialogo import Dialogo
from .nlu import interpretar
from .recetas import cargar_recetas


class RegistroLatencia:
    """Guarda en CSV cuánto tarda el sistema desde que el usuario acaba de hablar."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = not self.ruta.exists()
        self.fichero = self.ruta.open("a", newline="", encoding="utf-8")
        self.csv = csv.writer(self.fichero)
        if nuevo:
            self.csv.writerow(["fecha", "texto", "confianza", "intencion", "ms_hasta_voz", "cache"])

    def apuntar(self, texto, confianza, intencion, ms, cache=False):
        self.csv.writerow([datetime.now().isoformat(timespec="seconds"), texto,
                           f"{confianza:.2f}", intencion, f"{ms:.0f}", int(cache)])
        self.fichero.flush()


class _Avisos:
    """Manda a la página web (si está abierta) lo que pasa en cada turno."""

    def __init__(self, panel, dialogo):
        self.panel, self.dialogo = panel, dialogo

    def actividad(self, que: str):
        if self.panel:
            self.panel.publicar("actividad", que=que)

    def usuario(self, texto, confianza=1.0, via="voz", etiqueta=""):
        if self.panel:
            entendido = etiqueta not in ("baja_confianza", "desconocida")
            self.panel.publicar("usuario", texto=texto, confianza=round(confianza, 2),
                                via=via, entendido=entendido)

    def asistente(self, texto, alarma=False):
        if self.panel:
            self.panel.publicar("asistente", texto=texto, alarma=alarma)
            self.estado()

    def estado(self):
        if self.panel:
            self.panel.publicar("estado", estado=self.dialogo.instantanea())


def ejecutar_texto(config: dict, raiz: Path, panel=None):
    """Modo sin micrófono ni altavoz.

    Sin `panel` se escribe y se lee por consola. Los temporizadores funcionan,
    pero el aviso sale al pulsar Intro, porque input() no se puede interrumpir
    de forma portable. Con `panel` (python -m cocina --texto --web) se escribe
    en la página web y los avisos salen en cuanto vencen.
    """
    dialogo = Dialogo(cargar_recetas(raiz / config["recetas_dir"]))
    avisos = _Avisos(panel, dialogo)
    avisos.actividad("texto")
    bienvenida = dialogo.bienvenida().texto
    print(f"asistente> {bienvenida}")
    avisos.asistente(bienvenida)

    def leer() -> str | None:
        if panel is None:
            return input("tú> ")
        while True:
            for aviso in dialogo.avisos_temporizador():
                print(f"asistente> {aviso}")
                avisos.asistente(aviso, alarma=True)
            frase = panel.frase_pendiente()
            if frase is not None:
                print(f"tú (web)> {frase}")
                return frase
            time.sleep(0.2)

    try:
        while True:
            try:
                frase = leer()
            except EOFError:
                break
            if panel is None:
                for aviso in dialogo.avisos_temporizador():
                    print(f"asistente> {aviso}")
            if not frase.strip():
                continue
            intencion = interpretar(frase)
            avisos.usuario(frase, via="escrito", etiqueta=intencion.nombre)
            respuesta = dialogo.procesar(intencion)
            print(f"asistente> {respuesta.texto}")
            avisos.asistente(respuesta.texto)
            if respuesta.terminar:
                break
    except KeyboardInterrupt:
        pass


def ejecutar_voz(config: dict, raiz: Path, panel=None):
    # Se importan aquí para que el modo texto funcione sin audio instalado.
    from .asr import Reconocedor, Transcripcion
    from .tts import Sintetizador

    dialogo = Dialogo(cargar_recetas(raiz / config["recetas_dir"]))
    avisos = _Avisos(panel, dialogo)
    print("Cargando modelos de voz...")
    reconocedor = Reconocedor(str(raiz / config["asr"]["modelo"]), config["asr"]["frecuencia"])
    sintetizador = Sintetizador(str(raiz / config["tts"]["voz"]), config["tts"].get("velocidad", 1.0))
    registro = RegistroLatencia(raiz / config["log_latencia"])
    minima = config["asr"]["confianza_minima"]
    dudosa = config["asr"].get("confianza_dudosa", minima)
    pitido = config.get("sonidos", True)

    # Frases que se repiten mucho: se sintetizan una vez al arrancar.
    sintetizador.precargar([
        "Perdona, no te he oído bien. ¿Puedes repetirlo?",
        "No te he entendido. ¿Puedes decirlo de otra forma?",
        "Perdona, necesito que me digas sí o no.",
    ])

    def hablar(texto, inicio=None, oido=None, intencion="", sonido=None):
        print(f"asistente> {texto}")
        avisos.asistente(texto, alarma=sonido is not None)
        avisos.actividad("hablando")
        reconocedor.pausar()
        if sonido is not None:
            sintetizador.reproducir(*sonido)
        en_cache = (texto, round(sintetizador.velocidad, 2)) in sintetizador.cache
        audio, frecuencia = sintetizador.sintetizar(texto)
        if inicio is not None:
            # Latencia percibida: desde que Vosk cierra la frase hasta que empieza a sonar la respuesta.
            registro.apuntar(oido.texto, oido.confianza, intencion,
                             (time.perf_counter() - inicio) * 1000, en_cache)
        sintetizador.reproducir(audio, frecuencia)
        reconocedor.reanudar()
        avisos.actividad("escuchando")

    def avisar_temporizadores():
        for aviso in dialogo.avisos_temporizador():
            hablar(aviso, sonido=sintetizador.alarma)

    hablar(dialogo.bienvenida().texto)
    print("(Escuchando. Ctrl+C para salir.)")
    try:
        while True:
            oido = reconocedor.escuchar(interrumpir=lambda: dialogo.temporizadores.vencidos_pendientes()
                                        or (panel is not None and panel.hay_frase()))
            via = "voz"
            if oido is None:
                frase = panel.frase_pendiente() if panel else None
                if frase is None:
                    avisar_temporizadores()
                    continue
                # Escrito o pulsado en la web: se trata igual que lo dicho, con confianza total.
                oido, via = Transcripcion(frase, 1.0), "escrito"
            inicio = time.perf_counter()
            avisos.actividad("pensando")
            reconocedor.pausar()
            if pitido:
                # Confirmación inmediata de "te he oído" mientras se prepara la respuesta.
                sintetizador.empezar(*sintetizador.pitido)
            print(f"tú> {oido.texto}  (confianza {oido.confianza:.2f})")
            respuesta, intencion = dialogo.procesar_oido(
                interpretar(oido.texto), oido.confianza, minima, dudosa)
            avisos.usuario(oido.texto, oido.confianza, via, intencion)
            if respuesta.accion in ("mas_lento", "mas_rapido"):
                sintetizador.cambiar_velocidad(respuesta.accion)
            hablar(respuesta.texto, inicio, oido, intencion)
            avisar_temporizadores()
            if respuesta.terminar:
                break
    except KeyboardInterrupt:
        pass
    finally:
        reconocedor.cerrar()
