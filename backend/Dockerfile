FROM python:3.11-slim

RUN addgroup --system kvstore && adduser --system --ingroup kvstore kvstore

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" httpx

COPY src/ ./src/

RUN mkdir -p /data && chown -R kvstore:kvstore /data /app

USER kvstore

ENV PYTHONPATH=/app/src

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/admin/status')"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
