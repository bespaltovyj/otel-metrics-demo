FROM python:3.13-slim

# the instrumentation packages with the new metrics live on the feature/metrics-all branch
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git clone --depth 1 --branch feature/metrics-all \
       https://github.com/bespaltovyj/opentelemetry-python-contrib.git /opt/contrib

WORKDIR /opt/contrib
RUN pip install --no-cache-dir \
    opentelemetry-instrumentation \
    instrumentation/opentelemetry-instrumentation-grpc \
    instrumentation/opentelemetry-instrumentation-aiohttp-client \
    instrumentation/opentelemetry-instrumentation-redis \
    instrumentation/opentelemetry-instrumentation-sqlalchemy \
    instrumentation/opentelemetry-instrumentation-threading \
    instrumentation/opentelemetry-instrumentation-asyncio \
    instrumentation/opentelemetry-instrumentation-aio-pika \
    instrumentation/opentelemetry-instrumentation-aiokafka

WORKDIR /app
COPY app.py demo_pb2.py demo_pb2_grpc.py ./

RUN pip install --no-cache-dir \
    aiohttp \
    sqlalchemy \
    psycopg2-binary \
    redis \
    aio-pika \
    aiokafka \
    grpcio \
    prometheus-client \
    opentelemetry-exporter-prometheus \
    opentelemetry-exporter-otlp-proto-http

EXPOSE 9464
CMD ["python", "app.py"]
