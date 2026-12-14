FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py portfolio.py accounts.py instruments.py settings.py finnhub.py history.py ./
COPY i18n ./i18n
COPY ui ./ui
RUN mkdir -p /app/data

ENV PORT=5099 PRICE_TTL=300 PYTHONUNBUFFERED=1
EXPOSE 5099

CMD ["python3", "app.py"]
