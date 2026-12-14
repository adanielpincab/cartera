"""Evolución histórica del patrimonio.

Reconstruye día a día el valor de la cartera desde la primera operación:
títulos de cada día × cierre histórico (Yahoo) convertido a EUR con el tipo
de cambio de ese día, más la liquidez. Los cierres se guardan en
data/prices/ y solo se descargan los días que falten.
"""
import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "data", "prices")
SOLAPE = 7  # días que se vuelven a pedir al actualizar (cierres corregidos)


def _fichero(ticker):
    return os.path.join(CARPETA, re.sub(r"[^A-Za-z0-9._-]", "_", ticker)
                        + ".json")


def _yahoo(ticker, desde):
    """{fecha: cierre} y divisa de Yahoo desde la fecha `desde`."""
    p1 = int(time.mktime(desde.timetuple()))
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(ticker)}?period1={p1}"
           f"&period2={int(time.time()) + 86400}&interval=1d")
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 cartera/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)["chart"]["result"][0]
    cierres = res["indicators"]["quote"][0].get("close") or []
    datos = {time.strftime("%Y-%m-%d", time.gmtime(t)): c
             for t, c in zip(res.get("timestamp") or [], cierres) if c}
    return datos, res["meta"].get("currency")


def closes(ticker, desde):
    """Cierres diarios del ticker desde `desde` (con caché en disco)."""
    os.makedirs(CARPETA, exist_ok=True)
    ruta = _fichero(ticker)
    hoy = dt.date.today().isoformat()
    try:
        with open(ruta, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, json.JSONDecodeError):
        cache = {"closes": {}, "currency": None, "updated": None}
    fechas = sorted(cache["closes"])
    falta_inicio = not fechas or fechas[0] > desde.isoformat()
    if cache["updated"] == hoy and not falta_inicio:
        return cache["closes"], cache["currency"]
    inicio = desde if falta_inicio else (
        dt.date.fromisoformat(fechas[-1]) - dt.timedelta(days=SOLAPE))
    try:
        nuevos, ccy = _yahoo(ticker, inicio)
    except Exception:
        return cache["closes"], cache["currency"]
    cache["closes"].update(nuevos)
    cache["currency"] = ccy or cache["currency"]
    cache["updated"] = hoy
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(cache, f)
    return cache["closes"], cache["currency"]


def _ccy(ccy):
    return "GBP" if ccy in ("GBp", "GBX") else (ccy or "EUR").upper()


def series(eventos, tickers):
    """Serie diaria [{date, net, value, cash, contributed}] y símbolos sin
    histórico de precios.

    eventos: los de portfolio.build(); tickers: {símbolo: ticker de Yahoo}.
    """
    eventos = [e for e in eventos if e["date"]]
    if not eventos:
        return [], []
    inicio = dt.date.fromisoformat(min(e["date"] for e in eventos))
    hoy = dt.date.today()
    simbolos = sorted({e["symbol"] for e in eventos if e["symbol"]})

    def bajar(s):
        t = tickers.get(s)
        return closes(t, inicio) if t else ({}, None)

    with ThreadPoolExecutor(max_workers=8) as ex:
        precios = dict(zip(simbolos, ex.map(bajar, simbolos)))

    # tipos de cambio (unidades por 1 EUR) de cada divisa que aparezca
    divisas = {_ccy(c) for _, c in precios.values() if c}
    divisas |= {_ccy(e["ccy"]) for e in eventos if e["symbol"] and e["ccy"]}
    divisas.discard("EUR")
    with ThreadPoolExecutor(max_workers=4) as ex:
        fx = dict(zip(divisas, ex.map(
            lambda c: closes(f"EUR{c}=X", inicio)[0], divisas)))

    por_dia = {}
    for e in eventos:
        por_dia.setdefault(e["date"], []).append(e)

    qty, ult_px, ult_fx, operado = {}, {}, {}, {}
    caja = aportado = 0.0
    puntos = []
    dia = inicio
    while dia <= hoy:
        d = dia.isoformat()
        for e in por_dia.get(d, []):
            caja += e["dcash"]
            aportado += e["contrib"]
            if e["symbol"]:
                s = e["symbol"]
                qty[s] = qty.get(s, 0.0) + e["dq"]
                if e["price"]:
                    operado[s] = (float(e["price"]), e["ccy"] or "EUR")
        for c, serie in fx.items():
            ult_fx[c] = serie.get(d, ult_fx.get(c))
        for s, (serie, ccy) in precios.items():
            if d in serie:
                ult_px[s] = (serie[d], ccy)
        valor = 0.0
        for s, q in qty.items():
            if abs(q) < 1e-9:
                continue
            # sin cierres aún: el precio de la última operación
            px, c = ult_px.get(s) or operado.get(s) or (0.0, "EUR")
            if c in ("GBp", "GBX"):
                px /= 100
            tasa = 1.0 if _ccy(c) == "EUR" else ult_fx.get(_ccy(c))
            valor += q * px / tasa if tasa else 0.0
        puntos.append({"date": d, "net": round(valor + caja, 2),
                       "value": round(valor, 2), "cash": round(caja, 2),
                       "contributed": round(aportado, 2)})
        dia += dt.timedelta(days=1)
    sin_historico = [s for s in simbolos if not precios[s][0]]
    return puntos, sin_historico
