#!/usr/bin/env python3
"""Motor de la cartera: FIFO con FX histórico sobre el ledger de operaciones."""
import bisect
import collections
import json
import os
import time
import urllib.request

import accounts as ACC
BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
FX_FILE = os.path.join(DATA, "fx_eurusd.json")

# Ajustes locales (no se publican): data/config.json
# {"coste_entrada": {"SIMBOLO|YYYY-MM-DD": importe_eur}, "alias_cuenta": {"NombreOriginal": "NombreVisible"}}
def _config():
    try:
        with open(os.path.join(DATA, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_CFG = _config()
COSTE_ENTRADA = {tuple(k.split("|")): v for k, v in (_CFG.get("coste_entrada") or {}).items()}
ALIAS_CUENTA = _CFG.get("alias_cuenta") or {}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 cartera/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def fx_map(target_days=2000):
    """EUR/USD diario. Yahoo da USD por 1 EUR."""
    try:
        if os.path.exists(FX_FILE):
            d = json.load(open(FX_FILE))
            if time.time() - d.get("_ts", 0) < 86400 and len(d.get("rates", {})) > 100:
                return d["rates"]
    except Exception:
        pass
    rates = {}
    try:
        raw = _get("https://query1.finance.yahoo.com/v8/finance/chart/EURUSD=X?range=5y&interval=1d")
        res = raw["chart"]["result"][0]
        for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
            if c:
                rates[time.strftime("%Y-%m-%d", time.gmtime(t))] = c
        json.dump({"_ts": time.time(), "rates": rates}, open(FX_FILE, "w"))
    except Exception:
        if os.path.exists(FX_FILE):
            return json.load(open(FX_FILE)).get("rates", {})
    return rates


def load_ledger():
    p = os.path.join(DATA, "ledger.json")
    L = {"activities": []}
    if os.path.exists(p):
        L = json.load(open(p, encoding="utf-8"))
    # apuntes metidos a mano: viven aparte para que reimportar no los borre
    p = os.path.join(DATA, "manual.json")
    if os.path.exists(p):
        try:
            extra = json.load(open(p, encoding="utf-8")).get("activities", [])
            L = {**L, "activities": list(L.get("activities", [])) + extra}
        except Exception:
            pass
    return L


def add_manual(act):
    """Añade (o sustituye por id) un apunte manual y devuelve la lista."""
    import uuid
    p = os.path.join(DATA, "manual.json")
    data = {"activities": []}
    if os.path.exists(p):
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            pass
    acts = [a for a in data.get("activities", []) if a.get("id") != act.get("id")]
    act = {**act, "id": act.get("id") or "m-" + uuid.uuid4().hex[:12], "manual": True}
    acts.append(act)
    acts.sort(key=lambda x: x.get("date") or "")
    json.dump({"activities": acts}, open(p, "w"), ensure_ascii=False, indent=1)
    return act


def del_manual(act_id):
    p = os.path.join(DATA, "manual.json")
    if not os.path.exists(p):
        return False
    data = json.load(open(p, encoding="utf-8"))
    antes = len(data.get("activities", []))
    data["activities"] = [a for a in data["activities"] if a.get("id") != act_id]
    json.dump(data, open(p, "w"), ensure_ascii=False, indent=1)
    return len(data["activities"]) < antes


# ---------------------------------------------------------------- import CSV
TIPOS = {"BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "FEE", "INTEREST",
         "CREDIT", "TAX", "TRANSFER_IN", "TRANSFER_OUT", "BONUS_BUY"}
# tipos que solo existen al importar: se convierten en varios movimientos del ledger
#   BONUS_BUY (saveback, acciones regaladas): CREDIT por el importe + BUY del activo,
#   así la liquidez no cambia y el lote queda con su coste real
TIPOS_IMPORT = {"BONUS_BUY"}
CAMPOS = ("date", "account", "type", "symbol", "qty", "unitPrice", "amount", "fee", "currency", "notes")


def _expandir(act):
    """Convierte una actividad importada en los movimientos que guarda el ledger."""
    if act["type"] not in TIPOS_IMPORT:
        return [act]
    compra = {**act, "type": "BUY"}
    regalo = {**act, "type": "CREDIT", "symbol": None, "qty": None, "unitPrice": None, "fee": None,
              "amount": round((act["amount"] or 0) + (act["fee"] or 0), 6),
              "notes": " · ".join(x for x in ("compra regalada " + (act["symbol"] or ""), act["notes"]) if x)}
    return [regalo, compra]


def _norm(s):
    """minúsculas, sin acentos ni espacios extremos: 'Comisión ' -> 'comision'"""
    import unicodedata
    s = unicodedata.normalize("NFKD", (s or "").strip().lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _cargar_i18n():
    """Alias de tipos y columnas del CSV, sacados de i18n/*.json (types y columns)."""
    # el nombre interno siempre vale, aunque no haya i18n
    alias_tipos = {_norm(t): t for t in TIPOS}
    columnas = {c: [_norm(c)] for c in CAMPOS}
    carpeta = os.path.join(BASE, "i18n")
    for nombre in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
        if not nombre.endswith(".json"):
            continue
        with open(os.path.join(carpeta, nombre), encoding="utf-8") as f:
            tr = json.load(f)
        for tipo, alias in tr.get("types", {}).items():
            for a in alias:
                alias_tipos[_norm(a)] = tipo
        for campo, alias in tr.get("columns", {}).items():
            columnas.setdefault(campo, []).extend(_norm(a) for a in alias)
    return alias_tipos, columnas


ALIAS_TIPOS, COLUMNAS = _cargar_i18n()


def _num(s):
    orig = s
    s = (s or "").strip().replace(" ", "").replace("€", "").replace("$", "")
    if not s:
        return None
    if "," in s and "." in s:
        # el separador que va último es el decimal
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"número no válido '{orig}'") from None


def _fecha(s):
    s = (s or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return time.strftime("%Y-%m-%d", time.strptime(s, fmt))
        except ValueError:
            pass
    raise ValueError(f"fecha no válida '{s}'")


IMPORT_MAP = os.path.join(DATA, "import_map.json")


def _leer_csv(text):
    import csv
    import io
    text = (text or "").lstrip("\ufeff")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [h for h in (reader.fieldnames or []) if h is not None], list(reader)


def _actividad(v, cuenta):
    """Convierte los valores de una fila (ya con el tipo interno) en una actividad; ValueError si no cuadra."""
    t = v["type"]
    qty, px, amount = _num(v["qty"]), _num(v["unitPrice"]), _num(v["amount"])
    sym = v["symbol"].upper() or None
    if t in ("BUY", "SELL", "BONUS_BUY"):
        if not sym:
            raise ValueError("compra/venta sin activo")
        if not qty:
            raise ValueError("compra/venta sin cantidad")
        if amount is None:
            if px is None:
                raise ValueError("compra/venta sin precio ni importe")
            amount = abs(qty) * px
    elif amount is None and not (t.startswith("TRANSFER") and qty) and t != "FEE":
        raise ValueError("falta el importe")
    return {"account": cuenta, "date": _fecha(v["date"]), "type": t, "rawType": v.get("rawType") or None, "symbol": sym,
            "qty": abs(qty) if qty else None, "unitPrice": px,
            "amount": abs(amount) if amount is not None else None, "fee": _num(v["fee"]),
            "currency": (v["currency"] or "EUR").upper(), "notes": v["notes"] or None}


def parse_csv(text, accounts=None, columns=None, types=None, overrides=None):
    """Analiza el CSV sin guardar nada.

    accounts: {cuenta del CSV ("" = sin cuenta): cuenta de la app o "SKIP"},
    columns: {campo: cabecera del CSV o ""}, types: {valor del CSV: TIPO o "SKIP"},
    overrides: {línea: {campo: valor}} para corregir filas sueltas.
    Si no se pasan, se usan los últimos mapeos guardados y la detección automática.
    """
    guardado = load_json("import_map.json", {}) or {}
    accounts = {**(guardado.get("accounts") or {}), **(accounts or {})}
    columns = {**(guardado.get("columns") or {}), **(columns or {})}
    types = {**(guardado.get("types") or {}), **(types or {})}
    overrides = overrides or {}
    headers, filas = _leer_csv(text)
    existentes = ACC.names()

    cab = {_norm(h): h for h in headers}
    col = {}
    for campo in CAMPOS:
        elegido = columns.get(campo)
        if elegido is not None and (elegido == "" or elegido in headers):
            col[campo] = elegido or None
        else:
            col[campo] = next((cab[a] for a in COLUMNAS.get(campo, []) if a in cab), None)

    def tipo_de(raw):
        if raw in types and (types[raw] in TIPOS or types[raw] == "SKIP"):
            return types[raw], False
        t = ALIAS_TIPOS.get(_norm(raw)) or raw.strip().upper().replace(" ", "_")
        return (t, True) if t in TIPOS else (None, True)

    def cuenta_de(raw):
        if raw in accounts and (accounts[raw] in existentes or accounts[raw] == "SKIP"):
            return accounts[raw], False
        c = ACC.find(raw) if raw else None
        return (c["name"] if c else None), True

    res_tipos, res_cuentas, filas_out, acts, validas = {}, {}, [], [], 0
    for n, row in enumerate(filas, start=2):
        raw = {h: (row.get(h) or "").strip() for h in headers}
        v = {c: (raw.get(col[c]) or "") if col[c] else "" for c in CAMPOS}
        v.update({k: str(x) for k, x in (overrides.get(str(n)) or {}).items() if k in CAMPOS})
        if not any(raw.values()) and str(n) not in overrides:
            continue
        info = res_tipos.setdefault(v["type"], {"value": v["type"], "count": 0})
        info["count"] += 1
        t, auto = tipo_de(v["type"])
        info["type"], info["auto"] = t, auto
        cinfo = res_cuentas.setdefault(v["account"], {"value": v["account"], "count": 0})
        cinfo["count"] += 1
        cuenta, cauto = cuenta_de(v["account"])
        cinfo["account"], cinfo["auto"] = cuenta, cauto
        if (overrides.get(str(n)) or {}).get("_skip") or cuenta == "SKIP":
            t = "SKIP"
        fila = {"line": n, "raw": raw, "values": v, "type": t, "account": cuenta,
                "error": None, "skipped": t == "SKIP"}
        if t != "SKIP":
            try:
                if not col["date"] and not v["date"]:
                    raise ValueError("falta la fecha")
                if t is None:
                    raise ValueError(f"tipo desconocido '{v['type']}'")
                # sin cuenta asignada no es error de la fila: se resuelve una vez en el mapeo
                acts += _expandir(_actividad({**v, "type": t, "rawType": v["type"]}, cuenta))
                validas += 1
            except ValueError as exc:
                fila["error"] = str(exc)
        filas_out.append(fila)

    errores = [f for f in filas_out if f["error"]]
    pendientes = [c for c in res_cuentas.values() if not c["account"]]
    return {
        "headers": headers, "columns": col,
        "types": sorted(res_tipos.values(), key=lambda x: (x["type"] is not None, -x["count"])),
        "accounts": sorted(res_cuentas.values(), key=lambda x: (x["account"] is not None, -x["count"])),
        "known_types": sorted(TIPOS), "known_accounts": sorted(existentes), "fields": list(CAMPOS),
        "rows": errores[:300] + [f for f in filas_out if not f["error"]][:5],
        "counts": {"total": len(filas_out), "valid": validas, "errors": len(errores),
                   "skipped": sum(f["skipped"] for f in filas_out),
                   "unassigned": sum(c["count"] for c in pendientes)},
        "activities": acts,
    }


def replace_imported(acts, source, dest=None):
    """Sustituye en ledger.json lo importado antes en las cuentas de `acts`.

    Las operaciones de otras cuentas y los apuntes manuales no se tocan."""
    dest = dest or os.path.join(DATA, "ledger.json")
    previo = {"activities": []}
    if os.path.exists(dest):
        with open(dest, encoding="utf-8") as f:
            previo = json.load(f)
    afectadas = {a["account"] for a in acts}
    resto = [a for a in previo.get("activities", []) if a.get("account") not in afectadas]
    todas = sorted(resto + acts, key=lambda x: ((x.get("date") or ""), x.get("account") or ""))
    with open(dest, "w", encoding="utf-8") as f:
        json.dump({"imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": source,
                   "activities": todas}, f, ensure_ascii=False, indent=1)
    return sorted(afectadas)


def import_csv(text, accounts=None, columns=None, types=None, overrides=None,
               only_valid=False, dest=None):
    """Importa el CSV. Sustituye lo importado antes en las cuentas afectadas.

    Con only_valid se importan las filas correctas y se descartan las que tienen error.
    Devuelve el análisis (sin la lista de actividades)."""
    import uuid
    res = parse_csv(text, accounts, columns, types, overrides)
    acts = res.pop("activities")
    c = res["counts"]
    if c["unassigned"]:
        raise ValueError(f"asigna una cuenta a las {c['unassigned']} filas que no la tienen")
    if c["errors"] and not only_valid:
        raise ValueError(f"{c['errors']} filas con error")
    if not acts:
        raise ValueError("no hay operaciones válidas que importar")
    for a in acts:
        a["id"] = "c-" + uuid.uuid4().hex[:12]
    res["replaced_accounts"] = replace_imported(acts, "csv", dest)
    # recordar los mapeos para la próxima importación
    guardado = load_json("import_map.json", {}) or {}
    tipos = {**(guardado.get("types") or {}),
             **{t["value"]: t["type"] for t in res["types"] if t["type"] and not t["auto"]}}
    cuentas = {**(guardado.get("accounts") or {}),
               **{x["value"]: x["account"] for x in res["accounts"] if x["account"] and not x["auto"]}}
    with open(IMPORT_MAP, "w", encoding="utf-8") as f:
        json.dump({"columns": {k: v or "" for k, v in res["columns"].items()},
                   "types": tipos, "accounts": cuentas}, f, ensure_ascii=False, indent=1)
    return res


def load_json(name, default=None):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return default
    return json.load(open(p, encoding="utf-8"))


def build(fx_now=None):
    """Devuelve posiciones, realizado y movimientos calculados desde el ledger."""
    L = load_ledger()
    acts = sorted(L["activities"], key=lambda x: (x["date"] or "", x["type"] or ""))
    # nombre original del CSV por tipo interno, para movimientos antiguos sin
    # rawType: solo si el mapeo de importación tiene un único valor para ese tipo
    raw_map = {}
    for raw, interno in ((load_json("import_map.json", {}) or {}).get("types", {}) or {}).items():
        if interno in TIPOS:
            raw_map.setdefault(interno, []).append(raw)
    rates = fx_map()
    days = sorted(rates)

    def rate_on(date):
        d = (date or "")[:10]
        i = bisect.bisect_right(days, d) - 1
        return rates[days[max(i, 0)]] if days else 1.08

    def to_eur(amount, ccy, date):
        if amount is None:
            return None
        amount = float(amount)
        if (ccy or "EUR").upper() == "EUR":
            return amount
        return amount / rate_on(date)

    # transferencias internas: OUT e IN del mismo símbolo, cantidad y fecha (±1 día)
    outs = [a for a in acts if a["type"] == "TRANSFER_OUT" and a["qty"]]
    ins = [a for a in acts if a["type"] == "TRANSFER_IN" and a["qty"]]
    internos = set()
    for o in outs:
        for i in ins:
            if (o["symbol"] == i["symbol"] and o["id"] != i["id"]
                    and abs(float(o["qty"]) - float(i["qty"])) / float(o["qty"]) < 0.005
                    and (o["date"] or "")[:10] == (i["date"] or "")[:10]):
                internos.add(o["id"]); internos.add(i["id"])
                break

    lotes = collections.defaultdict(list)   # sym -> [[qty, coste_eur], ...]
    cuentas = collections.defaultdict(lambda: collections.defaultdict(float))  # sym -> {cuenta: qty}
    realizado = collections.defaultdict(float)
    realizado_year = collections.defaultdict(float)
    sin_coste = []
    rentas_year = collections.defaultdict(float)
    cash_acc = collections.defaultdict(float)
    SIGNO = {"BUY": -1, "SELL": 1, "DEPOSIT": 1, "WITHDRAWAL": -1, "FEE": -1,
             "DIVIDEND": 1, "INTEREST": 1, "CREDIT": 1, "TAX": -1,
             "TRANSFER_IN": 1, "TRANSFER_OUT": -1}
    movs = []
    eventos = []

    for a in acts:
        t, sym = a["type"], a["symbol"]
        q = abs(float(a["qty"])) if a["qty"] else None
        amt_eur = to_eur(a["amount"], a["currency"], a["date"])
        fee_eur = to_eur(a["fee"], a["currency"], a["date"]) or 0.0
        acc = ALIAS_CUENTA.get(a["account"], a["account"])
        year = (a["date"] or "")[:4]

        if sym and q:
            if t == "BUY":
                coste = (amt_eur or 0.0) + fee_eur
                lotes[sym].append([q, coste])
                cuentas[sym][acc] += q
            elif t == "SELL":
                neto = (amt_eur or 0.0) - fee_eur
                resta, coste_vendido = q, 0.0
                while resta > 1e-12 and lotes[sym]:
                    lote = lotes[sym][0]
                    take = min(resta, lote[0])
                    parte = lote[1] * (take / lote[0])
                    coste_vendido += parte
                    lote[0] -= take
                    lote[1] -= parte
                    resta -= take
                    if lote[0] <= 1e-12:
                        lotes[sym].pop(0)
                if resta > 1e-6:
                    # venta sin lotes suficientes: no hay coste fiable, no se inventa
                    sin_coste.append({"date": a["date"], "symbol": sym, "qty": q,
                                      "neto_eur": round(neto, 2), "faltan": round(resta, 8),
                                      "account": acc})
                else:
                    realizado[sym] += neto - coste_vendido
                    realizado_year[year] += neto - coste_vendido
                cuentas[sym][acc] -= q
            elif t == "TRANSFER_IN":
                if a["id"] not in internos:
                    coste = COSTE_ENTRADA.get((sym, (a["date"] or "")[:10]))
                    lotes[sym].append([q, coste or 0.0])
                cuentas[sym][acc] += q
            elif t == "TRANSFER_OUT":
                resta = 0 if a["id"] in internos else q
                while resta > 1e-12 and lotes[sym]:
                    lote = lotes[sym][0]
                    take = min(resta, lote[0])
                    parte = lote[1] * (take / lote[0])
                    lote[0] -= take
                    lote[1] -= parte
                    resta -= take
                    if lote[0] <= 1e-12:
                        lotes[sym].pop(0)
                cuentas[sym][acc] -= q

        dcash = 0.0
        if t in SIGNO and not (t.startswith("TRANSFER") and sym and q):
            # los traspasos de valores mueven títulos, no dinero
            if t == "FEE":
                dcash = -(abs(amt_eur or 0.0) or fee_eur)
            else:
                dcash = SIGNO[t] * (amt_eur or 0.0) - fee_eur
            cash_acc[acc] += dcash

        # evolución diaria (history.py): cambio de títulos, de caja y de lo aportado.
        # efectivo externo: DEPOSIT/CREDIT entran, WITHDRAWAL sale; el CREDIT de una
        # compra regalada es interno (financia la BUY pareja en _expandir), no cuenta
        contrib = {"DEPOSIT": 1, "CREDIT": 1, "WITHDRAWAL": -1}.get(t, 0) * (amt_eur or 0.0)
        if t == "CREDIT" and (a["notes"] or "").startswith("compra regalada"):
            contrib = 0.0
        dq = {"BUY": q, "SELL": -(q or 0), "TRANSFER_IN": q,
              "TRANSFER_OUT": -(q or 0)}.get(t) if sym and q else None
        eventos.append({
            "date": (a["date"] or "")[:10], "symbol": sym if dq else None, "dq": dq or 0.0,
            "dcash": dcash,
            "contrib": contrib,
            "price": a["unitPrice"], "ccy": a["currency"],
        })

        if t == "DIVIDEND":
            # rentas: van aparte del resultado de ventas, no se mezclan
            rentas_year[year] += amt_eur or 0.0

        movs.append({
            "date": a["date"], "type": t, "raw_type": a.get("rawType") or (raw_map.get(t, [None])[0] if len(raw_map.get(t, [])) == 1 else None), "symbol": sym, "account": acc,
            "qty": q, "price": a["unitPrice"], "amount_eur": round(amt_eur, 2) if amt_eur is not None else None,
            "ccy": a["currency"], "fee_eur": round(fee_eur, 2) if fee_eur else None,
            "notes": a["notes"],
        })

    pos = {}
    for sym, ls in lotes.items():
        qty = sum(l[0] for l in ls)
        if abs(qty) > 1e-6:
            pos[sym] = {"qty": qty, "cost_eur": sum(l[1] for l in ls),
                        "accounts": {k: v for k, v in cuentas[sym].items() if abs(v) > 1e-6}}

    movs.sort(key=lambda m: m["date"] or "", reverse=True)
    return {"positions": pos, "realized": dict(realizado), "realized_year": dict(realizado_year),
            "movs": movs, "fx_now": fx_now, "accounts": L.get("accounts", {}),
            "sin_coste": sin_coste, "rentas_year": dict(rentas_year),
            "cash_derived": dict(cash_acc), "events": eventos}


if __name__ == "__main__":
    b = build()
    tot = sum(p["cost_eur"] for p in b["positions"].values())
    print(f"posiciones {len(b['positions'])} · coste {tot:,.2f} €")
    for s, p in sorted(b["positions"].items(), key=lambda x: -x[1]["cost_eur"]):
        print(f"  {s:8} {p['qty']:>14.6f}  {p['cost_eur']:>10.2f} €  {p['accounts']}")
    print("\nrealizado por año:", {k: round(v, 2) for k, v in sorted(b["realized_year"].items())})
    print("movimientos:", len(b["movs"]))
    print("rentas por año:", {k: round(v,2) for k,v in sorted(b["rentas_year"].items())})
    print("ventas sin coste:", len(b["sin_coste"]))
    for v in b["sin_coste"][:10]:
        print("   ", v)
