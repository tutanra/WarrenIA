"""Plantillas de prompt para analizar la exportación."""

from __future__ import annotations

DEFAULT_PROMPT_NAME = "Plantilla por defecto"

DEFAULT_PROMPT_TEXT = """Actúa como un analista cuantitativo de swing trading. Analiza EXCLUSIVAMENTE los datos del archivo adjunto (no inventes ni estimes cotizaciones externas).

1. OBJETIVO: Seleccionar exactamente las 5 mejores candidatas para una operativa alcista de swing trading a 1 semana (5 sesiones), priorizando probabilidad técnica y control de riesgo.
2. UNIVERSO Y EXCLUSIONES:
   - Mantén solo acciones con volumen medio diario > 1.000.000 y precio > $10.
   - Excluye cualquier empresa con publicación de resultados (earnings) en los próximos 7 días si el dato figura en la tabla, y descarta activos con baja liquidez.
3. CRITERIOS TÉCNICOS DE SELECCIÓN (Asigna puntuación de 0 a 100):
   - Estructura de tendencia (30%): Precio > SMA 200 (tendencia primaria intacta).
   - Punto de entrada / Pullback (30%): Retroceso hacia SMA 20 o SMA 50 con RSI(14) entre 35 y 50, o giro alcista en RSI(2) < 15.
   - Confirmación de impulso y volumen (25%): Histograma MACD girando al alza o volumen relativo reciente > 1.2x en días verdes.
   - Volatilidad manejable (15%): ATR(14) porcentual moderado que permita colocar un stop-loss técnico ajustado.
4. FORMATO DE SALIDA:
   - Tabla comparativa con las 5 finalistas: Ticker, Sector, Precio actual, RSI(14), Distancia a SMA 20/50, ATR(14), Puntuación y Tipo de patrón (Pullback o Ruptura).
   - Para cada una de las 5: tesis técnica en 3 líneas, nivel de invalidación (stop-loss basado en soporte o 1.5x ATR) y objetivo razonable a 5 sesiones.
5. REGLAS DE PRUDENCIA:
   - Si una métrica no está en el archivo, indícalo como "Dato no disponible en el export".
   - No des recomendaciones absolutas; señala explícitamente qué invalidaría cada escenario técnico."""


def prompt_rows(user: list[tuple[str, str]], default_text: str | None) -> list[tuple[str, str, bool]]:
    """Plantillas del usuario y, siempre al final, la plantilla por defecto."""
    rows: list[tuple[str, str, bool]] = []
    seen: set[str] = set()
    for name, text in user:
        title = name.strip()
        if not title or title == DEFAULT_PROMPT_NAME or title in seen:
            continue
        seen.add(title)
        rows.append((title, text, False))
    body = DEFAULT_PROMPT_TEXT if default_text is None else default_text
    rows.append((DEFAULT_PROMPT_NAME, body, True))
    return rows
