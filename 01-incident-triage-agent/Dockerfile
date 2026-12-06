FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python -m triage.data --n 200 --out data/tickets.jsonl
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "triage.app:app", "--host", "0.0.0.0", "--port", "8000"]
