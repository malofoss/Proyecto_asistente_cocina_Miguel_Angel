# Cambios del diseño tras las pruebas

- **Versión inicial (02/12/2026):** `v1/Mockups_v1.pdf`.
- **Versión final:** `Mockups.pdf` y los diagramas de `img/`.

Cada cambio sale de algo que se vio al probar el sistema con voz real.

| # | Qué se vio en la prueba | Cambio en el diseño | Dónde |
|---|---|---|---|
| 1 | Al preguntar "¿qué ingredientes necesito?" solo se oían los del paso actual y parecía que faltaban cosas | Por defecto se dice la lista completa. Los del paso, solo si se pide "para este paso" | Mockup M3 |
| 2 | "Siguiente" bien dicho salía con confianza 0,55 y se rechazaba con el umbral único de 0,6 | Dos umbrales: por debajo de 0,35 se pide repetir; entre 0,35 y 0,6 se actúa solo si la frase es una orden conocida | Mockup M5, diagrama de flujo, CU2 |
| 3 | "Ensalada césar" o "césar" dicho solo no se entendía, porque faltaba "quiero hacer" | Se elige la receta con su nombre o con una palabra de él | Mockup M1 |
| 4 | Vosk oyó "uno el temporizador" en vez de "pon el temporizador" y puso 1 minuto en vez de los 20 del paso | Un número sin "minutos" o sin "de" no cuenta: se usa el tiempo del paso | Mockup M4 |
| 5 | En la terminal costaba ver en qué paso se estaba y qué había entendido el sistema | Página web local opcional, que es espejo del diálogo y vía de reserva con botones | Mockup M8, casos de uso (CU8), arquitectura |

Después de las pruebas con usuarios añadí una cosa más, que no sale de un fallo sino de una idea mía: elegir para cuántas personas se cocina ("tortilla para dos", "ahora somos tres"). Las recetas vienen para 4 personas y las cantidades se recalculan y se redondean. Está en los mockups M1 y M3 y en el caso de uso CU1.

Lo que **no** cambió: los estados del diálogo y el diagrama de secuencia de un turno. La web entra por el mismo camino que la voz, así que el gestor de diálogo no tuvo que cambiar.
