FROM python:3.12-slim
WORKDIR /app
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PYTHONUNBUFFERED=1
COPY pyproject.toml /build/pyproject.toml
COPY shared /build/shared
RUN pip install --no-cache-dir /build
COPY apps/simulator/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY data/tnagar_drive.json.gz data/NOTICE data/
COPY apps/simulator/ .
CMD ["python", "-u", "main.py"]
