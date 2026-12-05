FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir .
ENTRYPOINT ["python", "-m", "nbrain_uae_hie.mcp_server"]
