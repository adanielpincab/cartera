#!/usr/bin/env python3
"""
Cartera — app personal de inversión.

El cálculo sale del ledger de operaciones (FIFO con FX histórico). Los precios
vienen de Yahoo y CoinGecko. Sin base de datos, sin nube.
"""
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import accounts as ACC
import finnhub as FH
import history as HIST
import instruments as INS
import portfolio as PF
import settings as SET

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
UI = os.path.join(BASE, "ui")

app = FastAPI(title="Cartera")
_cache = {"ts": 0, "payload": None, "price_ts": None}

COINGECKO = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana",
             "AVAX": "avalanche-2", "TAO": "bittensor", "ONDO": "ondo-finance",
             "BP": "backpack"}
CRYPTO = set(COINGECKO)


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 cartera/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def yahoo_quote(symbol):
    try:
        d = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=1d")
        meta = d["chart"]["result"][0]["meta"]
        return meta.get("regularMarketPrice"), meta.get("currency"), meta.get("regularMarketTime")
    except Exception:
        return None, None, None


def _ccy(ccy):
    """Divisa normalizada: los peniques (GBp/GBX) cuentan como GBP."""
    return "GBP" if ccy in ("GBp", "GBX") else (ccy or "EUR").upper()


def fx_rates(ccys, eur_usd):
    """Unidades de cada divisa por 1 EUR, desde Yahoo (EURXXX=X)."""
    rates = {"EUR": 1.0, "USD": eur_usd}
    for c in {_ccy(c) for c in ccys if c} - set(rates):
        px, _, _ = yahoo_quote(f"EUR{c}=X")
        if px:
            rates[c] = px
    return rates


def to_eur(amount, ccy, rates):
    """Convierte un importe en la divisa de cotización a EUR."""
    if ccy in ("GBp", "GBX"):
        amount /= 100
    return amount / rates.get(_ccy(ccy), 1.0)


def crypto_quotes(symbols):
    ids = [COINGECKO[s] for s in symbols if s in COINGECKO]
    if not ids:
        return {}
    try:
        d = _get("https://api.coingecko.com/api/v3/simple/price?ids=" + ",".join(ids) + "&vs_currencies=eur,usd")
    except Exception:
        return {}
    return {s: {"eur": d[COINGECKO[s]]["eur"], "usd": d[COINGECKO[s]]["usd"]}
            for s in symbols if s in COINGECKO and COINGECKO[s] in d}


def dividends(symbols):
    """Dividendos desde Yahoo: último pago y renta de los últimos 12 meses.

    symbols: {símbolo: ticker de Yahoo}; el resultado va por símbolo."""
    cache_path = os.path.join(DATA, "divs.json")
    cache = load_json("divs.json", {}) or {}
    if time.time() - cache.get("_ts", 0) > 86400:
        cache = {"_ts": time.time(), "data": {}}
    data = cache.get("data", {})
    faltan = [x for x in symbols if x not in data]
    for sym in faltan:
        try:
            d = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbols[sym]}?range=2y&interval=1d&events=div")
            res = d["chart"]["result"][0]
            ev = res.get("events", {}).get("dividends", {})
            items = sorted(ev.values(), key=lambda x: x["date"])
            if not items:
                data[sym] = None
                continue
            hoy = time.time()
            ult12 = [x for x in items if hoy - x["date"] <= 366 * 86400]
            data[sym] = {
                "last_amount": items[-1]["amount"],
                "last_date": time.strftime("%Y-%m-%d", time.gmtime(items[-1]["date"])),
                "per_year": len(ult12) or len(items[-4:]),
                "ttm": round(sum(x["amount"] for x in ult12), 4) if ult12 else round(items[-1]["amount"] * 4, 4),
                "ccy": res["meta"].get("currency"),
            }
        except Exception:
            data[sym] = None
    cache["data"] = data
    try:
        with open(cache_path, "w") as f:
            json.dump(cache, f)
    except Exception:
        pass
    return data


def load_json(name, default=None):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def build_payload():
    port = PF.build()
    vacio = not port["movs"]
    plan = load_json("plan.json") or {"total_goal": 0, "zones": []}
    meta = {(m["symbol"]): m for m in (load_json("positions.json", {}) or {}).get("positions", [])}
    manual = load_json("manual_prices.json", {}) or {}

    syms = set(port["positions"]) | {z["symbol"] for z in plan["zones"]}
    fx, _, _ = yahoo_quote("EURUSD=X")
    fx = fx or 1.08

    # símbolos o ISIN -> ticker de Yahoo, nombre y tipo (caché en data/instruments.json)
    sym_movs = {m["symbol"] for m in port["movs"] if m.get("symbol")}
    inst = INS.resolve(sorted(syms | sym_movs), saltar=CRYPTO | set(manual))
    ticker = {s: (inst.get(s) or {}).get("ticker") or s for s in syms}

    crypto = crypto_quotes({s for s in syms if s in COINGECKO})
    stocks = [s for s in syms if s not in CRYPTO and s not in manual]
    with ThreadPoolExecutor(max_workers=10) as ex:
        q = dict(zip(stocks, ex.map(lambda s: yahoo_quote(ticker[s]), stocks)))

    prices, price_ts, fuente = {}, None, {}
    for s in syms:
        if s in crypto:
            prices[s], fuente[s] = (crypto[s]["eur"], "EUR", None), "coingecko"
        elif s in manual:
            prices[s], fuente[s] = (manual[s], "EUR", None), "manual"
        elif s in q and q[s][0]:
            prices[s], fuente[s] = q[s], "yahoo"
            price_ts = max(price_ts or 0, q[s][2] or 0)

    # lo que Yahoo no cotiza, se intenta con Finnhub (si hay clave en Ajustes)
    sin_precio = [s for s in stocks if s not in prices]
    if sin_precio and FH.key():
        with ThreadPoolExecutor(max_workers=5) as ex:
            fq = dict(zip(sin_precio, ex.map(lambda s: FH.quote(ticker[s]), sin_precio)))
        for s, (px, t) in fq.items():
            # /quote no trae divisa: la del perfil, o USD si es un ticker de EE. UU.
            ccy = (inst.get(s) or {}).get("currency") or ("USD" if "." not in ticker[s] else None)
            if px and ccy:
                prices[s], fuente[s] = (px, ccy, t), "finnhub"
                price_ts = max(price_ts or 0, t or 0)

    rates = fx_rates({p[1] for p in prices.values()}, fx)

    rows = []
    for sym, p in port["positions"].items():
        m = meta.get(sym, {})
        i = inst.get(sym) or {}
        px, ccy, _ = prices.get(sym, (None, m.get("quote_ccy", "EUR"), None))
        value = to_eur(px * p["qty"], ccy, rates) if px else None
        cost = p["cost_eur"]
        pnl = value - cost if value is not None else None
        rows.append({
            "symbol": sym, "name": m.get("name") or i.get("name") or sym,
            "ticker": ticker.get(sym), "resolved": bool(px), "source": fuente.get(sym),
            "type": "crypto" if sym in CRYPTO else m.get("type") or i.get("type", "stock"),
            "qty": p["qty"], "price": px, "ccy": ccy,
            "value_eur": round(value, 2) if value is not None else None,
            "cost_eur": round(cost, 2),
            "pnl_eur": round(pnl, 2) if pnl is not None else None,
            "pnl_pct": round(pnl / cost * 100, 2) if pnl else None,
            "accounts": p["accounts"],
            "account": max(p["accounts"], key=p["accounts"].get) if p["accounts"] else "",
        })
    total = sum(r["value_eur"] or 0 for r in rows)
    total_cost = sum(r["cost_eur"] or 0 for r in rows)
    for r in rows:
        r["weight"] = round((r["value_eur"] or 0) / total * 100, 1) if total else 0
    rows.sort(key=lambda r: -(r["value_eur"] or 0))

    # liquidez calculada desde el propio ledger (todo se guarda en EUR)
    cash = [{"account": k, "ccy": "EUR", "amount": round(v, 2), "eur": round(v, 2)}
            for k, v in port.get("cash_derived", {}).items() if abs(v) > 0.01]
    cash.sort(key=lambda c: -c["eur"])
    cash_eur = sum(c["eur"] for c in cash)

    # patrimonio por cuenta
    by_acc = {}
    for c in cash:
        by_acc[c["account"]] = by_acc.get(c["account"], 0) + c["eur"]
    for r in rows:
        for acc, qy in r["accounts"].items():
            share = qy / r["qty"] if r["qty"] else 0
            by_acc[acc] = by_acc.get(acc, 0) + (r["value_eur"] or 0) * share
    by_account = sorted(({"name": k, "value_eur": round(v, 2)} for k, v in by_acc.items()),
                        key=lambda x: -x["value_eur"])

    # por clase
    cls = {}
    for r in rows:
        k = {"crypto": "Cripto", "etf": "ETF", "fund": "Fondos"}.get(r["type"], "Acciones")
        cls[k] = cls.get(k, 0) + (r["value_eur"] or 0)
    cls["Liquidez"] = cash_eur
    by_class = [{"name": k, "value_eur": round(v, 2)} for k, v in
                sorted(cls.items(), key=lambda x: -x[1])]

    # por divisa (en la que cotiza cada posición; la liquidez va en EUR)
    por_ccy = {"EUR": cash_eur}
    for r in rows:
        if r["value_eur"]:
            por_ccy[_ccy(r["ccy"])] = por_ccy.get(_ccy(r["ccy"]), 0) + r["value_eur"]
    net = total + cash_eur
    by_ccy = [{"name": k, "value_eur": round(v, 2)}
              for k, v in sorted(por_ccy.items(), key=lambda x: -x[1]) if abs(v) > 0.01]

    # plan
    sym_sector = {}
    for z in plan["zones"]:
        sym_sector[z["symbol"]] = z["sector"]
    sec = {}
    for z in plan["zones"]:
        s = sec.setdefault(z["sector"], {"sector": z["sector"], "goal": 0, "real": 0, "zones": []})
        s["goal"] += z["amount"]
    for r in rows:
        sname = sym_sector.get(r["symbol"])
        if sname and sname in sec:
            sec[sname]["real"] += r["value_eur"] or 0
    zones = []
    for z in plan["zones"]:
        px = prices.get(z["symbol"], (None,))[0]
        band, dist, inside = z.get("band"), None, False
        if band and px:
            lo, hi = band
            if px <= hi:
                inside, dist = True, 0.0
            else:
                dist = round((px / hi - 1) * 100, 1)
        zz = {**z, "price": px, "dist_pct": dist, "inside": inside}
        zones.append(zz)
        if z["sector"] in sec:
            sec[z["sector"]]["zones"].append(zz)
    sectors = []
    for s in sec.values():
        s["real"] = round(s["real"], 2)
        s["dev_pct"] = round((s["real"] - s["goal"]) / s["goal"] * 100, 1) if s["goal"] else None
        sectors.append(s)
    sectors.sort(key=lambda s: -s["goal"])

    # fiscal
    year = time.strftime("%Y")
    realized = port["realized_year"]
    rents = port["rentas_year"]

    # dividendos de las posiciones de acciones
    divs = dividends({r["symbol"]: r["ticker"] or r["symbol"] for r in rows if r["type"] != "crypto"})
    rates.update(fx_rates({(d or {}).get("ccy") for d in divs.values()} - set(rates), fx))
    div_rows, div_total = [], 0.0
    for r in rows:
        d = divs.get(r["symbol"])
        if not d:
            continue
        anual = to_eur(d["ttm"] * r["qty"], d["ccy"], rates)
        div_total += anual
        div_rows.append({"symbol": r["symbol"], "name": r["name"], "per_share": d["last_amount"],
                         "last_date": d["last_date"], "per_year": d["per_year"],
                         "annual_eur": round(anual, 2), "ccy": d["ccy"]})
    div_rows.sort(key=lambda x: -x["annual_eur"])

    movs = port["movs"]
    for m in movs:
        m["value_eur"] = m["amount_eur"]

    return {
        "ts": int(time.time()),
        "price_ts": price_ts,
        "fx_eur_usd": round(fx, 4),
        "totals": {
            "value_eur": round(total, 2), "cost_eur": round(total_cost, 2),
            "pnl_eur": round(total - total_cost, 2),
            "pnl_pct": round((total - total_cost) / total_cost * 100, 2) if total_cost else 0,
            "cash_eur": round(cash_eur, 2), "net_eur": round(net, 2),
            "invested_pct": round(total / net * 100, 1) if net else 0,
        },
        "positions": rows, "cash": cash,
        "by_account": by_account, "by_class": by_class, "by_ccy": by_ccy,
        "plan": {"goal": plan["total_goal"], "sectors": sectors,
                 "zones": zones,
                 "pending": round(sum(z["amount"] for z in zones if z["state"] == "pendiente"), 2)},
        "movs": movs,
        "accounts_list": sorted({r["account"] for r in rows} | {c["account"] for c in cash}),
        "symbols_list": sorted({r["symbol"] for r in rows} | {z["symbol"] for z in plan["zones"]}),
        "dividends": {"rows": div_rows, "annual_eur": round(div_total, 2)},
        "names": {s: i.get("name") for s, i in inst.items() if i.get("name") and i.get("name") != s},
        "empty": vacio,
        "refresh_min": SET.get("price_ttl_min"),
        "fiscal": {"year": year, "realized": round(realized.get(year, 0), 2),
                   "rents": round(rents.get(year, 0), 2),
                   "prev": {k: round(v, 2) for k, v in realized.items() if k != year},
                   "sin_coste": port["sin_coste"]},
    }


_hist_cache = {"key": None, "data": None}


@app.get("/api/history")
def api_history():
    """Patrimonio día a día desde la primera operación (precios históricos)."""
    port = PF.build()
    manual = load_json("manual_prices.json", {}) or {}
    simbolos = sorted({e["symbol"] for e in port["events"] if e["symbol"]})
    inst = INS.resolve(simbolos, saltar=CRYPTO | set(manual))
    # cripto: Yahoo tiene el par en EUR (BTC-EUR); los de precio manual no tienen histórico
    tickers = {s: f"{s}-EUR" if s in CRYPTO else (inst.get(s) or {}).get("ticker") or s
               for s in simbolos if s not in manual}
    clave = hash((json.dumps(port["events"], sort_keys=True, default=str),
                  json.dumps(tickers, sort_keys=True), time.strftime("%Y-%m-%d")))
    if _hist_cache["key"] != clave:
        puntos, faltan = HIST.series(port["events"], tickers)
        _hist_cache.update(key=clave, data={"points": puntos, "missing": faltan})
    return _hist_cache["data"]


@app.get("/api/data")
def api_data(force: int = 0):
    now = time.time()
    if not force and _cache["payload"] and now - _cache["ts"] < SET.get("price_ttl_min") * 60:
        return JSONResponse(_cache["payload"])
    payload = build_payload()
    _cache.update(ts=now, payload=payload)
    return JSONResponse(payload)


def _import_args(req):
    return dict(text=req.get("csv") or "",
                accounts=req.get("accounts") or None,
                columns=req.get("columns") or None, types=req.get("types") or None,
                overrides=req.get("overrides") or None)


@app.post("/api/import/preview")
async def api_import_preview(req: dict):
    """Analiza el CSV sin guardar: columnas detectadas, tipos, filas con error."""
    if not (req.get("csv") or "").strip():
        return JSONResponse({"ok": False, "error": "CSV vacío"}, status_code=400)
    res = PF.parse_csv(**_import_args(req))
    res.pop("activities")
    return {"ok": True, **res}


@app.post("/api/import")
async def api_import(req: dict):
    """Importa el CSV con los mapeos de la vista previa.

    {"csv", "accounts", "columns", "types", "overrides", "only_valid"}"""
    if not (req.get("csv") or "").strip():
        return JSONResponse({"ok": False, "error": "CSV vacío"}, status_code=400)
    try:
        res = PF.import_csv(**_import_args(req), only_valid=bool(req.get("only_valid")))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)[:500]}, status_code=400)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "activities": res["counts"]["valid"], "discarded": res["counts"]["errors"],
            "replaced_accounts": res["replaced_accounts"]}


# ---------------------------------------------------------------- cuentas
@app.get("/api/accounts")
def api_accounts():
    return {"accounts": ACC.with_counts(), "types": list(ACC.TIPOS_CUENTA)}


@app.post("/api/accounts")
async def api_account_create(req: dict):
    try:
        c = ACC.create(req.get("name"), req.get("currency"), req.get("type"))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    return {"ok": True, "account": c}


@app.put("/api/accounts/{name}")
async def api_account_update(name: str, req: dict):
    try:
        c = ACC.update(name, req.get("name"), req.get("currency"), req.get("type"))
    except KeyError:
        return JSONResponse({"ok": False, "error": "no existe la cuenta"}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "account": c}


@app.delete("/api/accounts/{name}")
def api_account_delete(name: str):
    try:
        n = ACC.delete(name)
    except KeyError:
        return JSONResponse({"ok": False, "error": "no existe la cuenta"}, status_code=404)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "deleted_activities": n}


# ---------------------------------------------------------------- ajustes
@app.get("/api/settings")
def api_settings():
    return SET.public()


@app.put("/api/settings")
async def api_settings_update(req: dict):
    """Guarda ajustes. finnhub_key: texto nuevo, "" para borrarla u omitida para no tocarla."""
    clave = req.get("finnhub_key")
    if clave:
        try:
            FH.test(clave.strip())
        except FH.FinnhubError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    try:
        res = SET.update(req)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    if clave is not None:
        # con una clave nueva se reintentan los símbolos que no se encontraron
        INS.forget_unresolved()
    _cache.update(ts=0, payload=None)
    return {"ok": True, "settings": res}


@app.post("/api/settings/finnhub/test")
def api_settings_finnhub_test():
    try:
        px = FH.test(FH.key())
    except FH.FinnhubError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    return {"ok": True, "message": f"Finnhub responde (AAPL {px} USD)"}


# ---------------------------------------------------------------- instrumentos
@app.put("/api/instruments/{symbol}")
async def api_instrument(symbol: str, req: dict):
    """Fija a mano el ticker de Yahoo (y el nombre) de un símbolo o ISIN."""
    ticker = (req.get("ticker") or "").strip().upper()
    if ticker:
        px, _, _ = yahoo_quote(ticker)
        if not px:
            return JSONResponse({"ok": False, "error": f"Yahoo no tiene precio para '{ticker}'"},
                                status_code=400)
    inst = INS.set_manual(symbol, ticker, req.get("name"))
    # el dividendo cacheado era del ticker anterior
    divs = load_json("divs.json", {}) or {}
    if symbol in divs.get("data", {}):
        del divs["data"][symbol]
        with open(os.path.join(DATA, "divs.json"), "w") as f:
            json.dump(divs, f)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "instrument": inst}


@app.post("/api/plan")
async def api_plan(req: dict):
    if not isinstance(req, dict) or "zones" not in req:
        return JSONResponse({"ok": False, "error": "plan.json sin 'zones'"}, status_code=400)
    with open(os.path.join(DATA, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(req, f, ensure_ascii=False, indent=1)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "zones": len(req["zones"])}


TIPOS_OK = {"BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "FEE", "INTEREST", "CREDIT"}


@app.post("/api/activity")
async def api_activity(req: dict):
    t = (req.get("type") or "").upper()
    if t not in TIPOS_OK:
        return JSONResponse({"ok": False, "error": "tipo no válido"}, status_code=400)
    try:
        fecha = (req.get("date") or "").strip()
        time.strptime(fecha, "%Y-%m-%d")
    except Exception:
        return JSONResponse({"ok": False, "error": "fecha no válida (YYYY-MM-DD)"}, status_code=400)
    cuenta = ACC.find(req.get("account"))
    if not cuenta:
        return JSONResponse({"ok": False, "error": "elige una cuenta existente"}, status_code=400)
    cuenta = cuenta["name"]
    ccy = (req.get("currency") or "EUR").upper()
    q = req.get("qty")
    px = req.get("price")
    amount = req.get("amount")
    fee = float(req.get("fee") or 0)
    if t in ("BUY", "SELL"):
        try:
            q = float(q); px = float(px)
        except Exception:
            return JSONResponse({"ok": False, "error": "cantidad y precio son obligatorios"}, status_code=400)
        if q <= 0 or px < 0:
            return JSONResponse({"ok": False, "error": "cantidad o precio fuera de rango"}, status_code=400)
        amount = round(q * px, 6)
    else:
        try:
            amount = float(amount)
        except Exception:
            return JSONResponse({"ok": False, "error": "importe obligatorio"}, status_code=400)
        q = px = None
    act = {"date": fecha, "type": t, "symbol": (req.get("symbol") or "").upper().strip() or None,
           "qty": q, "unitPrice": px, "amount": amount, "fee": fee or None,
           "currency": ccy, "account": cuenta, "notes": (req.get("notes") or "").strip() or None}
    saved = PF.add_manual(act)
    _cache.update(ts=0, payload=None)
    return {"ok": True, "activity": saved}


@app.delete("/api/activity/{act_id}")
def api_activity_del(act_id: str):
    ok = PF.del_manual(act_id)
    _cache.update(ts=0, payload=None)
    return {"ok": ok}


@app.post("/api/config")
async def api_config(req: dict):
    with open(os.path.join(DATA, "config.json"), "w", encoding="utf-8") as f:
        json.dump(req, f, ensure_ascii=False, indent=1)
    _cache.update(ts=0, payload=None)
    return {"ok": True}


@app.get("/api/health")
def health():
    return {"ok": True, "ts": int(time.time())}


@app.get("/")
def index():
    return FileResponse(os.path.join(UI, "index.html"))


app.mount("/ui", StaticFiles(directory=UI), name="ui")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "5099")))
