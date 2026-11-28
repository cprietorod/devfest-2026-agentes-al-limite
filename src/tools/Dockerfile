FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# Solo dependencias del servidor MCP (sin google-adk).
RUN pip install --no-cache-dir \
    "mcp>=1.6.0,<2.0" \
    "uvicorn>=0.34.0,<1.0" \
    "opentelemetry-api>=1.30.0,<2.0"

COPY . /app/tools/

EXPOSE 8080

CMD ["python", "-m", "tools.server"]
