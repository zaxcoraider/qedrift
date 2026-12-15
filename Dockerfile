# Qedrift: web game + engine API. Standard library only at runtime.
FROM python:3.12-slim
WORKDIR /app
COPY engine/qedrift ./engine/qedrift
COPY web ./web
COPY shared ./shared
ENV PYTHONUNBUFFERED=1 PORT=7860
# FIREWORKS_API_KEY must be set as a secret by the host (inference-only key).
CMD ["sh", "-c", "cd engine && python -m qedrift.server ${PORT}"]
