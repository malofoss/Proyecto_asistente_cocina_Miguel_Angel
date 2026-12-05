"""Resume logs/latencia.csv: latencia, confianza e intenciones no entendidas.

Uso:
    python scripts/analizar_log.py                      # todo el log
    python scripts/analizar_log.py --desde 2026-12-03T10:00 --hasta 2026-12-03T10:20

Sirve para sacar los números de cada prueba con usuarios para la memoria.
"""

import argparse
import csv
import statistics
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def percentil(valores, p):
    valores = sorted(valores)
    return valores[min(len(valores) - 1, int(round(p / 100 * (len(valores) - 1))))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default=str(RAIZ / "logs" / "latencia.csv"))
    parser.add_argument("--desde", default="")
    parser.add_argument("--hasta", default="9999")
    args = parser.parse_args()

    with open(args.log, encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if args.desde <= r["fecha"] <= args.hasta]
    if not filas:
        print("No hay filas en ese intervalo.")
        return

    ms = [float(r["ms_hasta_voz"]) for r in filas]
    intenciones = Counter(r["intencion"] for r in filas)
    n = len(filas)
    print(f"Turnos: {n}")
    print(f"Latencia hasta voz (ms): mediana {statistics.median(ms):.0f}, "
          f"p90 {percentil(ms, 90):.0f}, máx {max(ms):.0f}")
    if "cache" in filas[0]:
        con_cache = [float(r["ms_hasta_voz"]) for r in filas if r.get("cache") == "1"]
        if con_cache:
            print(f"  con frase en caché: mediana {statistics.median(con_cache):.0f} ms ({len(con_cache)} turnos)")
    print(f"Baja confianza (se pidió repetir): {intenciones['baja_confianza']} ({intenciones['baja_confianza'] / n:.0%})")
    print(f"No entendidas: {intenciones['desconocida']} ({intenciones['desconocida'] / n:.0%})")
    print("\nIntenciones:")
    for nombre, cuenta in intenciones.most_common():
        print(f"  {nombre:24} {cuenta}")
    print("\nFrases no entendidas (candidatas a nuevas reglas):")
    for r in filas:
        if r["intencion"] in ("desconocida", "baja_confianza"):
            print(f"  [{r['intencion']}] {r['texto']}  (conf {r['confianza']})")


if __name__ == "__main__":
    main()
