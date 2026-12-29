FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 warehouse && mkdir /data && chown warehouse:warehouse /data
COPY store.py server.py ./
COPY static ./static/
ENV PYTHONUNBUFFERED=1 WAREHOUSE_HOST=0.0.0.0 WAREHOUSE_DB=/data/warehouse.db WAREHOUSE_PORT=8080
USER warehouse
EXPOSE 8080
CMD ["python", "server.py"]
