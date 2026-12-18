# WarrenIA

Utilidad de escritorio para seguir **Dow Jones** y **Nasdaq** y preparar el cierre de la última sesión.

La ventana abre en el panel y tiene cuatro apartados: Dashboard, Exportación, Simulación y Configuración. La versión aparece junto al título.

## Dashboard

Muestra la hora de Nueva York y la local, y el estado de la sesión de contado (9:30 a 16:00, hora de Nueva York): antes de abrir, abierto, cerrado o fin de semana.

Cada mercado tiene su mapa. El tamaño de cada cuadro es la capitalización y el color, la variación del día. El Dow muestra sus componentes y el Nasdaq, los del Nasdaq 100, con el balance de subidas y bajadas. Arriba a la derecha, el nivel del índice queda a la izquierda de su variación del día.

Al arrancar, y cada cinco minutos, descarga las cotizaciones. El botón de actualizar de Exportación pide la misma descarga para el panel y para los precios de la simulación. Si ya hay datos en caché, el panel se pinta con ellos antes de que llegue la descarga nueva.

## Exportación

Filtra capitalización grande o media (desde 2.000 millones USD) y volumen medio diario de 20 sesiones desde 1.000.000 USD. Esos umbrales y la elección de mercado se cambian en la propia ventana.

Calcula SMA 20/50/200, RSI(14), RSI(2), MACD(12, 26, 9), ATR(14), rango diario y relative volume. Marca las empresas con resultados trimestrales entre hoy y los siete días naturales siguientes.

El cierre es la última vela diaria ya cerrada en Nueva York. Si el mercado sigue abierto, la sesión en curso no entra en la hoja.

La ventana muestra cada fase: universo, capitalización, histórico, indicadores, resultados y exportación. Al terminar, la hoja queda en `exports/` en CSV y Excel, con la fecha de sesión en el nombre. El botón **Exportar** deja otra copia en la carpeta que elijas. La segunda ejecución reutiliza el histórico guardado en `cache/`.

A la derecha hay una columna de prompts para analizar esa hoja con una IA. Se pueden añadir, renombrar y borrar plantillas. La plantilla por defecto queda siempre al final y se puede editar. El icono de copiar lleva el texto al portapapeles.

## Simulación

Registra compras de papel. En el campo de tickers vale un símbolo (`AAPL`), varios separados por coma (`AAPL, MSFT`), un importe propio por símbolo (`AAPL:1500, MSFT:800`) o un ISIN de ETC o fondo (`IE00B4ND3602`). La divisa (USD, EUR o GBP) elige la cotización y se guarda con la compra. La aportación, 1.000 si no se cambia, se usa en cada ticker que no lleve cifra. La casilla **Importe de la compra** pide títulos y precio en esa divisa. Cada tarjeta se puede modificar o borrar.

El día y la hora fijan el precio: el de esa hora, o el último cierre anterior si el mercado estaba cerrado. Cada compra muestra su recorrido. Al pulsarla se abre el detalle, con cuatro miniaturas (1 hora / 1 mes, 1 día / 6 meses, 1 día / 1 año y 1 semana / 5 años). Pulsar una miniatura la pasa al gráfico grande. Ahí se elige la duración de la vela (5 min, 1 hora, 1 día, 1 sem) y el rango visible.

Las posiciones quedan en `portfolio/posiciones.json`.

## Configuración

Elige el tema y la escala de la interfaz. Hay cuatro temas oscuros (Grafito, Medianoche, Nord, Drácula) y cuatro claros (Papel, Nieve, Solar, Lino). La escala va del 80 % al 150 %, en saltos del 10 %. El cambio se aplica al momento y se recuerda al volver a abrir el programa. Desde aquí también se exporta e importa la simulación en JSON.

## Origen de los datos

- Universo, cotizaciones del panel y calendario de resultados: API pública de [Nasdaq](https://www.nasdaq.com/market-activity/stocks/screener).
- Componentes del Dow Jones: tabla pública de Slickcharts, con Wikipedia y una lista de reserva si esa página cambia.
- Histórico diario del screener, velas de la simulación y nivel de Dow Jones y Nasdaq 100: Yahoo Finance.

## Uso

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m warrenia
```

Los tests:

```powershell
python -m pytest -q
```

En desarrollo, la caché, la configuración, la simulación y las exportaciones se guardan en la carpeta del proyecto. En la aplicación instalada van al perfil del usuario: `%LOCALAPPDATA%\WarrenIA` en Windows y `~/.local/share/warrenia` en Linux (o `$XDG_DATA_HOME/warrenia`).

## Actualizaciones

Al abrir la aplicación instalada, si hay una versión más nueva en la release del repositorio, propone instalarla y vuelve a abrirse sola. En Windows elige el instalador x64 o arm64; en Linux, el AppImage de la arquitectura de la máquina.

El repositorio es público. Si hace falta un token (por ejemplo un fork privado), la búsqueda usa, por este orden, la variable `WARRENIA_GITHUB_TOKEN`, el archivo `github_token` de la carpeta de trabajo o la sesión de `gh`.
