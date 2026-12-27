FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DB=/data/cricket.db HOST=0.0.0.0 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY server.py provider.py alerts.py ./
COPY public/ public/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=10s --retries=3 CMD ["python","-c","import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/api/health',timeout=3).close()"]
CMD ["python","server.py"]
