FROM python:3.12-slim
WORKDIR /opt/discutox
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY config config
COPY prompts prompts
COPY frontend/out frontend/out
COPY scripts scripts
ENV PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["python", "scripts/run.py"]
