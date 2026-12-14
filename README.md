# umbrel-cartera

Community app store para umbrelOS. Contiene una sola app: **Cartera**, un panel
personal de inversión que calcula todo desde tu propio histórico de operaciones.

## Instalar en Umbrel

1. App Store → menú (⋯) → **Community App Stores** → añadir
   `https://github.com/Dragolex01/umbrel-cartera`
2. Instalar **Cartera** (puerto 5099).
3. Arranca vacía. Primero se crea al menos una **cuenta** (botón **▣**: nombre,
   tipo y divisa); sin cuentas no se pueden añadir datos. Después, con el botón
   **＋** (en cualquier momento) se elige cómo añadir datos: **manual** (una
   operación) o **importar en bulk** desde un CSV. Desde ahí calcula sola.
   Una vez con datos, en **Cartera → Plan** se puede subir un `plan.json` con
   las zonas de compra.
4. Se abre en `http://umbrel.local:5099` y, desde fuera, por Tailscale.

## Qué calcula

- **Posiciones** por activo y cuenta, coste en EUR por **FIFO con el tipo de
  cambio del día de cada compra**, P&L latente.
- **Patrimonio**: por cuenta, por clase de activo y por divisa.
- **Evolución del patrimonio**: se reconstruye día a día desde la primera operación con
  los cierres históricos de Yahoo de cada activo (cripto con su par en EUR) y el tipo de
  cambio de cada día, más la liquidez. El porcentaje junto a la cifra sigue el método
  de Trade Republic: ganancia del periodo (sin depósitos ni retiradas) dividida por el
  tamaño medio de la cartera en el periodo. Los cierres se guardan en `data/prices/` y
  solo se descargan los días nuevos.
- **Plan**: objetivos por sector y zonas de compra, con distancia al techo.
- **Movimientos**: histórico completo con filtros por cuenta, tipo y texto.
- **Fiscal**: plusvalías y minusvalías realizadas del año y dividendos cobrados.
- Precios de Yahoo (acciones/ETF) y CoinGecko (cripto), caché de 5 minutos.
- **Símbolos e ISIN**: cada símbolo del ledger (ticker o ISIN, p. ej. `LU1681048804`) se
  resuelve una vez con la búsqueda de Yahoo a su ticker cotizable, nombre y tipo, y se
  guarda en `data/instruments.json`. Si no se encuentra, en **Cartera → Posiciones** se
  le puede asignar el ticker a mano. Cada posición se convierte a EUR desde su divisa de
  cotización (USD, GBP/peniques, CHF…).
- **Finnhub (opcional)**: con una clave gratuita de [finnhub.io](https://finnhub.io) en
  **Ajustes**, completa lo que Yahoo no tenga (símbolos/ISIN que no encuentre y precios).

## Ajustes

Pestaña **Ajustes**: clave de API de Finnhub (se comprueba al guardarla, se guarda en
`data/settings.json` y nunca se devuelve entera a la interfaz) y cada cuántos minutos se
refrescan los precios (por defecto 5; la variable de entorno `PRICE_TTL`, en segundos, solo
fija el valor inicial).
- **Liquidez** calculada desde las operaciones (aportaciones, retiradas, compras,
  ventas, dividendos, intereses y comisiones), en EUR. Solo cuadra si se registra todo.

## Importar CSV

Cabecera obligatoria con al menos `date` y `type`; el resto opcional:
`account, symbol, quantity, unitPrice, amount, fee, currency, notes`
(también vale en español: `fecha, tipo, cuenta, simbolo, cantidad, precio,
importe, comision, divisa, notas`). Separador `,`, `;` o tabulador; decimales con
punto o coma; fechas `YYYY-MM-DD` o `DD/MM/YYYY`.

Tipos: `BUY, SELL, DIVIDEND, DEPOSIT, WITHDRAWAL, FEE, INTEREST, CREDIT, TAX,
TRANSFER_IN, TRANSFER_OUT, BONUS_BUY` (o `compra, venta, dividendo, aportación, retirada,
comisión, interés, ingreso, impuesto, traspaso entrada, traspaso salida, compra regalada,
saveback`). `BONUS_BUY` es para acciones que paga el broker (saveback, bonos de
bienvenida…): se guarda como un `CREDIT` por el importe más un `BUY` del activo, así la
liquidez no cambia y el lote conserva su coste real. Los alias
viven en `dragolex-cartera/i18n/` (`en.json`, `es.json`); se pueden añadir más idiomas con otro `.json` en esa
carpeta. Se ignoran mayúsculas y acentos. Cada cuenta del CSV (o todas, si no hay
columna `account`) se asigna a una cuenta de la app en la vista previa. Cada importación
sustituye lo importado antes **en las cuentas a las que afecta**; las
demás cuentas y los apuntes a mano se conservan.

## Cuentas

Viven en `data/accounts.json`. Renombrar una cuenta renombra sus operaciones; borrarla
borra también todas sus operaciones (pide confirmación). Si ya había operaciones sin
`accounts.json`, las cuentas se crean solas a partir de ellas.

Antes de importar se muestra una vista previa: se puede elegir qué columna del CSV
corresponde a cada campo, asignar las cuentas y los tipos propios del CSV (p. ej.
`CUSTOMER_INPAYMENT`) a los de la app o ignorarlos, y corregir o descartar filas con error. Los mapeos se
guardan en `data/import_map.json` y se reutilizan en la siguiente importación.

```csv
date,account,type,symbol,quantity,unitPrice,amount,fee,currency
2024-01-02,Broker,DEPOSIT,,,,1000,,EUR
2024-01-03,Broker,BUY,AAPL,2,180.5,,1,USD
```

Los datos personales **no van en el repositorio**: se guardan en el volumen de la
app (`${APP_DATA_DIR}/data`).

## Publicar una versión nueva

```bash
# subir el número de versión en dragolex-cartera/umbrel-app.yml y en dragolex-cartera/docker-compose.yml
git commit -am "v1.0.1"
git push
git tag v1.0.1 && git push --tags     # esto dispara el build en GHCR
```

## Estructura

```
umbrel-app-store.yml        # id del store
dragolex-cartera/
  umbrel-app.yml            # metadatos de la app
  docker-compose.yml        # imagen + proxy de Umbrel
  Dockerfile
  requirements.txt
  app.py                    # FastAPI: precios, payload, importación CSV
  portfolio.py              # motor FIFO + FX histórico sobre el ledger
  accounts.py               # gestor de cuentas
  instruments.py            # símbolo/ISIN -> ticker de Yahoo, nombre y tipo
  finnhub.py                # cliente de Finnhub (complemento de Yahoo)
  settings.py               # ajustes y claves de API (data/settings.json)
  history.py                # evolución diaria del patrimonio con precios históricos
  i18n/                     # alias (en, es) para tipos y columnas del CSV
  ui/                       # interfaz (Patrimonio · Cartera): index.html, styles.css, app.js
    imports/hugeicons/      # Hugeicons (icons.css + fuentes woff2/woff), copia local sin CDN
  data/                     # volumen (vacío en el repo)
.github/workflows/build.yml # build y push a ghcr.io
```

## Aviso

Es una app de uso personal, no un producto. No da asesoramiento fiscal: el
resultado que muestra es informativo y hay que contrastarlo al declarar.
