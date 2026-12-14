# WarrenIA

Utilidad de escritorio para exportar una hoja del cierre de la última sesión de **Dow Jones** y **Nasdaq**.

Filtra capitalización grande o media (desde 2.000 millones USD) y volumen medio diario de 20 sesiones desde 1.000.000 USD. Calcula SMA 20/50/200, RSI(14), RSI(2), MACD(12, 26, 9), ATR(14), rango diario y relative volume. Marca las empresas con resultados trimestrales entre hoy y los siete días naturales siguientes.

## Origen de los datos

- Universo y calendario de resultados: API pública de [Nasdaq](https://www.nasdaq.com/market-activity/stocks/screener).
- Componentes del Dow Jones: tabla pública de Slickcharts, con Wikipedia y una lista de reserva si esa página cambia.
- Histórico diario para los indicadores: Yahoo Finance.

El cierre es la última vela diaria ya cerrada en Nueva York. Si el mercado sigue abierto, la sesión en curso no entra en la hoja.

## Uso

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m warrenia
```

La ventana muestra cada fase del proceso. Al terminar, la hoja queda en `exports/` en CSV y Excel, con la fecha de sesión en el nombre. La segunda ejecución reutiliza el histórico guardado en `cache/`.

Los umbrales y la elección de mercado se pueden cambiar en la propia ventana.
