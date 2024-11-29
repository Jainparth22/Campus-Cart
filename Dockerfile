FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home appuser && mkdir -p instance && chown -R appuser instance
USER appuser
EXPOSE 8080
# --preload so the tables and the admin are created once, before the workers start.
CMD ["gunicorn", "--preload", "--workers", "2", "--bind", "0.0.0.0:8080", "run:app"]
