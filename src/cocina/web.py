"""Página web local que muestra lo que pasa en el asistente.

Solo usa la biblioteca estándar de Python (no hay que instalar nada más).

    cocina (dialogo.py)  ->  Panel  ->  navegador
    la lógica            la "API"     lo que ve el usuario

Rutas de la API:
    GET  /                 la página (pagina/index.html)
    GET  /api/estado       estado actual en JSON (receta, paso, temporizadores...)
    GET  /api/eventos      flujo en directo (Server-Sent Events): cada frase y cada cambio
    POST /api/decir        {"texto": "siguiente"}: como si el usuario lo hubiera dicho

Todo es local: el servidor solo escucha en 127.0.0.1, así que nadie más
de la red puede verlo, y no se manda nada fuera del ordenador.
"""

import json
import queue
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGINA = Path(__file__).with_name("pagina") / "index.html"


class Panel:
    """Puente entre el bucle del asistente y los navegadores conectados."""

    def __init__(self, puerto: int = 8000):
        self.puerto = puerto
        self.entrada: queue.Queue[str] = queue.Queue()   # frases escritas o botones
        self._suscriptores: list[queue.Queue] = []
        self._cerrojo = threading.Lock()
        self._estado: dict = {}
        self._actividad = "escuchando"
        self._historial: list[dict] = []                 # para quien se conecte tarde
        self._servidor: ThreadingHTTPServer | None = None

    # ----------------------------------------------------- lado del asistente

    def publicar(self, tipo: str, **datos):
        evento = {"tipo": tipo, **datos}
        with self._cerrojo:
            if tipo == "actividad":
                self._actividad = datos["que"]
            elif tipo == "estado":
                self._estado = datos["estado"]
            elif tipo in ("usuario", "asistente"):
                self._historial = (self._historial + [evento])[-100:]
            for cola in list(self._suscriptores):
                cola.put(evento)

    def frase_pendiente(self) -> str | None:
        try:
            return self.entrada.get_nowait()
        except queue.Empty:
            return None

    def hay_frase(self) -> bool:
        return not self.entrada.empty()

    def arrancar(self, abrir_navegador: bool = True):
        panel = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *args):  # sin ruido en la terminal
                pass

            def _json(self, datos, codigo=200):
                cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def do_GET(self):
                if self.path in ("/", "/index.html"):
                    cuerpo = PAGINA.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                elif self.path == "/api/estado":
                    with panel._cerrojo:
                        self._json({"estado": panel._estado, "historial": panel._historial})
                elif self.path == "/api/eventos":
                    self._eventos()
                else:
                    self._json({"error": "no existe"}, 404)

            def do_POST(self):
                if self.path != "/api/decir":
                    return self._json({"error": "no existe"}, 404)
                try:
                    largo = int(self.headers.get("Content-Length", 0))
                    texto = str(json.loads(self.rfile.read(largo) or b"{}").get("texto", "")).strip()
                except (ValueError, json.JSONDecodeError):
                    return self._json({"error": "JSON no válido"}, 400)
                if not texto:
                    return self._json({"error": "falta el texto"}, 400)
                panel.entrada.put(texto[:200])
                self._json({"ok": True})

            def _eventos(self):
                cola: queue.Queue = queue.Queue()
                with panel._cerrojo:
                    panel._suscriptores.append(cola)
                    inicial = {"tipo": "inicio", "estado": panel._estado, "historial": panel._historial,
                               "actividad": panel._actividad}
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    self._enviar(inicial)
                    while True:
                        try:
                            self._enviar(cola.get(timeout=15))
                        except queue.Empty:
                            self.wfile.write(b": sigo aqui\n\n")   # mantiene viva la conexión
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass
                finally:
                    with panel._cerrojo:
                        if cola in panel._suscriptores:
                            panel._suscriptores.remove(cola)

            def _enviar(self, evento):
                datos = json.dumps(evento, ensure_ascii=False)
                self.wfile.write(f"data: {datos}\n\n".encode("utf-8"))
                self.wfile.flush()

        ThreadingHTTPServer.daemon_threads = True
        self._servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), Manejador)
        threading.Thread(target=self._servidor.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{self._servidor.server_address[1]}"
        print(f"Página del asistente: {url}")
        if abrir_navegador:
            webbrowser.open(url)

    def parar(self):
        if self._servidor:
            self._servidor.shutdown()
