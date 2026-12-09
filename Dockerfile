FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
RUN groupadd --gid 10001 resolvedesk && useradd --uid 10001 --gid resolvedesk --create-home resolvedesk \
    && mkdir -p /var/lib/resolvedesk && chown resolvedesk:resolvedesk /var/lib/resolvedesk
COPY *.py ./
COPY static/ ./static/
COPY data/orders.json data/catalogue.json data/product_details.json ./data/
ENV RESOLVEDESK_DB_PATH=/var/lib/resolvedesk/resolvedesk.sqlite3
USER resolvedesk
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
