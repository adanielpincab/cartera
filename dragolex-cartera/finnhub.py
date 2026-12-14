"""Cliente de Finnhub (https://finnhub.io): completa lo que falte en Yahoo.

Solo se usa si hay clave en Ajustes. Plan gratuito: búsqueda de símbolos
(también por ISIN), cotización (sobre todo EE. UU.) y perfil de empresa.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

import settings as SET

API = "https://finnhub.io/api/v1/"
TIPOS = {"Common Stock": "stock", "ETP": "etf", "ETF": "etf",
         "Mutual Fund": "fund", "ADR": "stock", "REIT": "stock"}


class FinnhubError(Exception):
    pass


def key():
    return SET.get("finnhub_key") or ""


def _get(ruta, clave=None, **params):
    clave = clave or key()
    if not clave:
        raise FinnhubError("falta la clave de Finnhub")
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "X-Finnhub-Token": clave, "User-Agent": "cartera/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise FinnhubError("clave de Finnhub no válida o sin acceso")
        if exc.code == 429:
            raise FinnhubError("límite de peticiones de Finnhub alcanzado")
        raise FinnhubError(f"Finnhub respondió {exc.code}")


def test(clave):
    """Comprueba una clave pidiendo la cotización de AAPL."""
    d = _get("quote", clave, symbol="AAPL")
    if not d.get("c"):
        raise FinnhubError("Finnhub no devolvió datos")
    return d["c"]


def lookup(simbolo):
    """Símbolo o ISIN -> {ticker, name, type, currency} o None."""
    d = _get("search", q=simbolo)
    res = d.get("result") or []
    q = next((x for x in res if x.get("symbol", "").upper() == simbolo),
             res[0] if res else None)
    if not q:
        return None
    perfil = {}
    try:
        perfil = _get("stock/profile2", symbol=q["symbol"])
    except FinnhubError:
        pass
    return {"ticker": q["symbol"],
            "name": perfil.get("name") or q.get("description") or simbolo,
            "type": TIPOS.get(q.get("type"), "stock"),
            "currency": perfil.get("currency")}


def quote(ticker):
    """(precio, hora unix) de Finnhub o (None, None)."""
    try:
        d = _get("quote", symbol=ticker)
    except FinnhubError:
        return None, None
    return (d.get("c") or None), (d.get("t") or None)
