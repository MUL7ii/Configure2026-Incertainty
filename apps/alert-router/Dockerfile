FROM python:3.12-slim
WORKDIR /app
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PYTHONUNBUFFERED=1
COPY apps/alert-router/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY shared/clm_shared clm_shared
COPY apps/alert-router/ .
CMD ["python", "-u", "main.py"]
