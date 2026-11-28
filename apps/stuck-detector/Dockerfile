FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY apps/stuck-detector/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY shared/clm_shared clm_shared
COPY apps/stuck-detector/ .
CMD ["python", "-u", "main.py"]
