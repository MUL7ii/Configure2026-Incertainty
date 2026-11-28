FROM python:3.12-slim
WORKDIR /app
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PYTHONUNBUFFERED=1
COPY runtime/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY shared/clm_shared clm_shared
COPY data data
COPY apps apps
COPY runtime/run_role.py run_role.py
ENV PORT=8080
EXPOSE 8080
CMD ["python", "-u", "run_role.py"]
