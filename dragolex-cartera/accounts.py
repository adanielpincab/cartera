"""Gestor de cuentas.

Las cuentas viven en data/accounts.json. Las operaciones apuntan a su cuenta
por nombre, así que renombrar o borrar una cuenta también toca ledger.json y
manual.json.
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
TIPOS_CUENTA = ("broker", "banco", "exchange", "otro")


def _ruta(nombre):
    return os.path.join(DATA, nombre)


def _leer(nombre, default):
    try:
        with open(_ruta(nombre), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def _escribir(nombre, data):
    with open(_ruta(nombre), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _actividades():
    """(fichero, datos) de cada origen de operaciones que existe."""
    for nombre in ("ledger.json", "manual.json"):
        if os.path.exists(_ruta(nombre)):
            yield nombre, _leer(nombre, {"activities": []})


def _guardar(cuentas):
    cuentas.sort(key=lambda c: c["name"].lower())
    _escribir("accounts.json", {"accounts": cuentas})


def _migrar():
    """Primera vez: crea las cuentas que ya aparecen en las operaciones."""
    nombres = set()
    for _, data in _actividades():
        nombres |= {a.get("account") for a in data.get("activities", [])}
    cuentas = [{"name": n, "currency": "EUR", "type": "otro"}
               for n in nombres if n]
    _guardar(cuentas)
    return cuentas


def load():
    data = _leer("accounts.json", None)
    if data is None:
        return _migrar()
    return data.get("accounts", [])


def names():
    return {c["name"] for c in load()}


def find(nombre):
    """Cuenta existente con ese nombre, sin distinguir mayúsculas."""
    clave = (nombre or "").strip().lower()
    return next((c for c in load() if c["name"].lower() == clave), None)


def with_counts():
    cuenta = {}
    for _, data in _actividades():
        for a in data.get("activities", []):
            cuenta[a.get("account")] = cuenta.get(a.get("account"), 0) + 1
    return [{**c, "activities": cuenta.get(c["name"], 0)} for c in load()]


def _validar(name, currency, tipo):
    name = (name or "").strip()
    if not name:
        raise ValueError("el nombre es obligatorio")
    currency = (currency or "EUR").strip().upper()
    if len(currency) != 3 or not currency.isalpha():
        raise ValueError("divisa no válida (p. ej. EUR, USD)")
    tipo = tipo if tipo in TIPOS_CUENTA else "otro"
    return {"name": name, "currency": currency, "type": tipo}


def create(name, currency="EUR", tipo="otro"):
    nueva = _validar(name, currency, tipo)
    if find(nueva["name"]):
        raise ValueError(f"ya existe la cuenta '{nueva['name']}'")
    cuentas = load()
    cuentas.append(nueva)
    _guardar(cuentas)
    return nueva


def update(actual, name, currency="EUR", tipo="otro"):
    """Edita una cuenta; si cambia el nombre, renombra sus operaciones."""
    cuentas = load()
    vieja = next((c for c in cuentas if c["name"] == actual), None)
    if not vieja:
        raise KeyError(actual)
    nueva = _validar(name, currency, tipo)
    otra = find(nueva["name"])
    if otra and otra["name"] != actual:
        raise ValueError(f"ya existe la cuenta '{nueva['name']}'")
    vieja.update(nueva)
    _guardar(cuentas)
    if nueva["name"] != actual:
        _renombrar(actual, nueva["name"])
    return vieja


def _renombrar(viejo, nuevo):
    for fichero, data in _actividades():
        for a in data.get("activities", []):
            if a.get("account") == viejo:
                a["account"] = nuevo
        _escribir(fichero, data)
    # los mapeos guardados de importación apuntan a la cuenta por nombre
    data = _leer("import_map.json", None)
    if data and isinstance(data.get("accounts"), dict):
        data["accounts"] = {k: (nuevo if v == viejo else v)
                            for k, v in data["accounts"].items()}
        _escribir("import_map.json", data)


def delete(nombre):
    """Borra la cuenta y sus operaciones. Devuelve cuántas se borraron."""
    cuentas = load()
    if not any(c["name"] == nombre for c in cuentas):
        raise KeyError(nombre)
    _guardar([c for c in cuentas if c["name"] != nombre])
    borradas = 0
    for fichero, data in _actividades():
        antes = len(data.get("activities", []))
        data["activities"] = [a for a in data.get("activities", [])
                              if a.get("account") != nombre]
        borradas += antes - len(data["activities"])
        _escribir(fichero, data)
    return borradas
