FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY app.py /app/app.py
EXPOSE 5933
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5933/healthz', timeout=2)"
CMD ["python", "/app/app.py"]
