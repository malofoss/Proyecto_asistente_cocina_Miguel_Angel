"""Descarga los modelos de voz en la carpeta modelos/ (no se suben a Git)."""

import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MODELOS = RAIZ / "modelos"

VOSK = "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx"


def descargar(url: str, destino: Path):
    if destino.exists():
        print(f"ya existe {destino.relative_to(RAIZ)}")
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    print(f"descargando {url}")
    urllib.request.urlretrieve(url, destino)


def main():
    zip_vosk = MODELOS / "vosk-model-small-es-0.42.zip"
    if not (MODELOS / "vosk-model-small-es-0.42").exists():
        descargar(VOSK, zip_vosk)
        with zipfile.ZipFile(zip_vosk) as z:
            z.extractall(MODELOS)
        zip_vosk.unlink()

    voz = MODELOS / "piper" / "es_ES-davefx-medium.onnx"
    descargar(PIPER, voz)
    descargar(PIPER + ".json", voz.with_name(voz.name + ".json"))
    print("modelos listos")


if __name__ == "__main__":
    main()
