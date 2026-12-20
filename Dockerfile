# Containerfile compatible with both Docker and Finch (non-root, health-checked)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --system --gid 10001 frostlink \
    && useradd --system --uid 10001 --gid frostlink --create-home frostlink

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=frostlink:frostlink app.py ./
COPY --chown=frostlink:frostlink backend/ ./backend/
COPY --chown=frostlink:frostlink pages/ ./pages/
COPY --chown=frostlink:frostlink utils/ ./utils/
COPY --chown=frostlink:frostlink .streamlit/ ./.streamlit/
COPY --chown=frostlink:frostlink ml/models/cold_risk_model.joblib ./ml/models/cold_risk_model.joblib
COPY --chown=frostlink:frostlink ml/models/model_metadata.json ./ml/models/model_metadata.json

USER frostlink

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)" || exit 1

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
