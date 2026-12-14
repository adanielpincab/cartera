"""Resolución de instrumentos: símbolo o ISIN -> ticker de Yahoo y nombre.

Los resultados se guardan en data/instruments.json para no preguntar a Yahoo
cada vez. Las entradas puestas a mano ("source": "manual") nunca se pisan.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

import finnhub as FH

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
FICHERO = os.path.join(DATA, "instruments.json")
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
REINTENTO = 86400  # si Yahoo no encontró nada, se vuelve a probar al día
TIPOS = {"ETF": "etf", "EQUITY": "stock", "MUTUALFUND": "fund",
         "CRYPTOCURRENCY": "crypto", "INDEX": "index"}


def load():
    try:
        with open(FICHERO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data):
    with open(FICHERO, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _con_historico(ticker):
    """True si Yahoo tiene cierres diarios recientes para ese ticker.

    Hay cotizaciones (p. ej. fondos en Stuttgart) que salen en la búsqueda
    pero sin serie de gráfico: sin esta comprobación se cachea un ticker
    muerto y el histórico queda vacío para siempre.
    """
    if not ticker:
        return False
    p2 = int(time.time())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(ticker)}?period1={p2 - 400 * 86400}"
           f"&period2={p2}&interval=1d")
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 cartera/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            resultado = (json.load(r).get("chart") or {}).get("result") or []
    except Exception:
        return False
    if not resultado:
        return False
    cierres = ((resultado[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    return sum(1 for c in cierres if c is not None) >= 20


def _buscar(simbolo):
    """Primer resultado de la búsqueda de Yahoo que encaje con el símbolo."""
    def buscar(q, n=5):
        url = ("https://query1.finance.yahoo.com/v1/finance/search?q="
               + urllib.parse.quote(q) + f"&quotesCount={n}&newsCount=0")
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 cartera/1.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.load(r).get("quotes", [])

    quotes = buscar(simbolo, 10)
    if ISIN.match(simbolo):
        # buscando un ISIN, Yahoo solo devuelve ese instrumento, pero su
        # cotización puede no tener histórico: se valida y, si falla, se
        # busca por el nombre una cotización ETF que sí lo tenga
        q = next((x for x in quotes if _con_historico(x.get("symbol"))), None)
        if not q and quotes:
            nombre = quotes[0].get("longname") or quotes[0].get("shortname") or ""
            # sin la palabra UCITS: con ella Yahoo solo devuelve el fondo mutuo
            nombre = re.sub(r"\s*UCITS\s*$", "", nombre, flags=re.I).strip()
            if nombre:
                q = next((x for x in buscar(nombre, 10)
                          if _con_historico(x.get("symbol"))), None)
    else:
        q = next((x for x in quotes
                  if (x.get("symbol") or "").upper() == simbolo), None)
    if not q:
        return None
    return {"ticker": q.get("symbol"),
            "name": q.get("longname") or q.get("shortname") or simbolo,
            "type": TIPOS.get(q.get("quoteType"), "stock")}


def resolve(simbolos, saltar=()):
    """Devuelve {símbolo: {ticker, name, type, provider}} y completa la caché.

    Primero Yahoo; si no encuentra nada y hay clave de Finnhub, Finnhub.
    saltar: símbolos que no se buscan (p. ej. cripto, que va por CoinGecko).
    """
    data = load()
    cambios = False
    ahora = time.time()
    for s in simbolos:
        if not s or s in saltar:
            continue
        e = data.get(s)
        if e and (e.get("ticker") or ahora - e.get("ts", 0) < REINTENTO):
            continue
        nuevo, proveedor, fallo_red = None, "yahoo", False
        try:
            nuevo = _buscar(s)
        except Exception:
            fallo_red = True
        if not nuevo and FH.key():
            try:
                nuevo, proveedor = FH.lookup(s), "finnhub"
            except FH.FinnhubError:
                pass
        # sin resultado por un fallo de red no se apunta como "no encontrado"
        if not nuevo and (e or fallo_red):
            continue
        data[s] = {**(nuevo or {"ticker": None, "name": s, "type": "stock"}),
                   "provider": proveedor, "source": "auto", "ts": ahora}
        cambios = True
    if cambios:
        _save(data)
    return {s: data[s] for s in simbolos if s in data}


def forget_unresolved():
    """Olvida los símbolos no encontrados para reintentarlos ya."""
    data = load()
    limpio = {k: v for k, v in data.items() if v.get("ticker")}
    if len(limpio) != len(data):
        _save(limpio)


def set_manual(simbolo, ticker, name=None):
    """Fija a mano el ticker (y opcionalmente el nombre) de un símbolo."""
    data = load()
    previo = data.get(simbolo) or {}
    ticker = (ticker or "").strip().upper() or None
    data[simbolo] = {
        "ticker": ticker,
        "name": (name or "").strip() or previo.get("name") or simbolo,
        "type": previo.get("type", "stock"),
        "source": "manual", "ts": time.time(),
    }
    _save(data)
    return data[simbolo]
