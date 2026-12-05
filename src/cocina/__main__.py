"""Punto de entrada: python -m cocina [--texto]"""

import argparse
import sys
from pathlib import Path

import yaml

from .app import ejecutar_texto, ejecutar_voz

RAIZ = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description="Asistente de cocina manos libres")
    parser.add_argument("--texto", action="store_true", help="usar teclado y consola en lugar de micrófono y altavoz")
    parser.add_argument("--web", action="store_true", help="abrir además una página web con la conversación, el paso y los temporizadores")
    parser.add_argument("--puerto", type=int, default=8000, help="puerto de la página web (por defecto 8000)")
    parser.add_argument("--config", default=str(RAIZ / "config.yaml"))
    args = parser.parse_args()

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    panel = None
    if args.web:
        from .web import Panel
        panel = Panel(args.puerto)
        try:
            panel.arrancar()
        except OSError:
            sys.exit(f"El puerto {args.puerto} está ocupado. Prueba con: python -m cocina --web --puerto 8001")
    if args.texto:
        ejecutar_texto(config, RAIZ, panel)
        return

    faltan = [r for r in (config["asr"]["modelo"], config["tts"]["voz"]) if not (RAIZ / r).exists()]
    if faltan:
        sys.exit("Faltan los modelos de voz: " + ", ".join(faltan) +
                 "\nDescárgalos con: python scripts/descargar_modelos.py"
                 "\n(o prueba sin audio con: python -m cocina --texto)")
    try:
        ejecutar_voz(config, RAIZ, panel)
    except Exception as e:
        # sounddevice lanza PortAudioError si no hay micrófono o altavoz.
        if type(e).__name__ != "PortAudioError":
            raise
        sys.exit(f"No se pudo abrir el audio: {e}\n"
                 "Comprueba que hay micrófono y que Windows le da permiso "
                 "(Configuración > Privacidad > Micrófono), o usa --texto.")


if __name__ == "__main__":
    main()
