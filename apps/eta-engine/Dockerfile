FROM python:3.12-slim
WORKDIR /app
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PYTHONUNBUFFERED=1
COPY apps/eta-engine/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY shared/clm_shared clm_shared
COPY data data
COPY apps/eta-engine/ .
CMD ["python", "-u", "main.py"]
