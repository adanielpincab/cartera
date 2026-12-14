# AGENT.md

RFC2119

## Ejecución

- NO DEBES arrancar la app ni servidores (`python app.py`, `uvicorn`, `docker`…). Lo ejecuta
  siempre el usuario.
- Se PUEDE hacer comprobaciones que no levantan nada (`node --check`, etc.)

## Estilo de código

- Python DEBE seguir PEP 8.
- HTML/CSS NO DEBERÍAS usar cards, pills, hr, border sin que te lo digan explícitamente.