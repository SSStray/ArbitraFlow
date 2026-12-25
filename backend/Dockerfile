FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
RUN useradd --create-home --uid 10001 appuser && mkdir /srv/.data && chown appuser /srv/.data
COPY pyproject.toml ./
COPY app ./app
RUN python -m pip install --no-cache-dir '.[infra]'
USER appuser
EXPOSE 8020
HEALTHCHECK --interval=10s --timeout=5s --start-period=45s --retries=8 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8020/api/health', timeout=4).close()"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8020"]
