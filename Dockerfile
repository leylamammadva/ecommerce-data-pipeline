FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pipeline ./pipeline

# Data and results live in volumes, not in the image.
VOLUME ["/app/data", "/app/warehouse", "/app/reports"]

# Default: run the pipeline on whatever is in /app/data/raw.
ENTRYPOINT ["python", "-m", "pipeline"]
CMD ["run"]
