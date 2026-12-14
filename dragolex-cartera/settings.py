"""Ajustes de la app (claves de API y preferencias) en data/settings.json.

Las claves nunca se devuelven enteras a la interfaz: solo si hay una guardada
y sus últimos caracteres.
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
FICHERO = os.path.join(DATA, "settings.json")
DEFAULTS = {
    "finnhub_key": "",
    "price_ttl_min": int(os.environ.get("PRICE_TTL", "300")) // 60 or 5,
}
CLAVES = ("finnhub_key",)


def load():
    try:
        with open(FICHERO, encoding="utf-8") as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULTS)


def get(nombre):
    return load().get(nombre, DEFAULTS.get(nombre))


def public():
    """Ajustes para la interfaz, con las claves enmascaradas."""
    s = load()
    for k in CLAVES:
        v = s.get(k) or ""
        s[k] = {"set": bool(v), "hint": "····" + v[-4:] if v else ""}
    return s


def update(cambios):
    """Guarda los cambios. Clave vacía ("") la borra; None la deja igual."""
    s = load()
    for k in CLAVES:
        if k in cambios and cambios[k] is not None:
            s[k] = str(cambios[k]).strip()
    if "price_ttl_min" in cambios:
        try:
            ttl = int(cambios["price_ttl_min"])
        except (TypeError, ValueError):
            raise ValueError("los minutos deben ser un número")
        if not 1 <= ttl <= 1440:
            raise ValueError("los minutos de actualización van de 1 a 1440")
        s["price_ttl_min"] = ttl
    with open(FICHERO, "w", encoding="utf-8") as f:
        json.dump({k: s[k] for k in DEFAULTS}, f, indent=1)
    return public()
