FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY Rest.py db.py storage.py diff_engine.py merge_engine.py metrics.py demo.py load_demo.py collect_data.py train_model.py twin.py twin.html verify_lab5.py ./
COPY ml_artifacts ./ml_artifacts
ENV VCS_DATA=/data
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"
CMD ["uvicorn", "Rest:app", "--host", "0.0.0.0", "--port", "8000"]
