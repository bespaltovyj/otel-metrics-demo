# OpenTelemetry instrumentation metrics demo

A demo application for verifying the metric work in the
`opentelemetry-python-contrib` instrumentation packages and for diagnosing
those metrics in a live system.

It exists to:

* **verify instrumentation changes before proposing them upstream** — every
  `feature/metrics-*` branch (grpc, aiohttp-client, redis, sqlalchemy,
  threading, asyncio, aio-pika, aiokafka) is exercised end to end, and the
  reported metric names, types, attribute names and value types can be
  checked against the semantic conventions;
* **diagnose metrics** — a ready-made Grafana dashboard shows all reported
  metrics grouped by their tags, while the app continuously produces both
  successful and failing calls, so `error.type` and status-code tags are
  always visible in the panels.

The application runs workloads through every instrumented library and
exposes the collected metrics at `http://localhost:9464/metrics`
(Prometheus format) while also pushing them over OTLP to a collector.

## Metric branches covered

| Branch | Metrics produced by this demo |
|---|---|
| `feature/metrics-grpc` | `rpc.server.call.duration`, `rpc.client.call.duration` |
| `feature/metrics-aiohttp-client` | `http.client.request.duration`, `http.client.request.body.size`, `http.client.response.body.size`, `http.client.active_requests`, `http.client.open_connections` |
| `feature/metrics-sqlalchemy` | `db.client.connection.count/max/idle.max`, `db.client.operation.duration` |
| `feature/metrics-redis` | `db.client.operation.duration`, `db.client.connection.count/max` (fakeredis is used when `REDIS_HOST` is not set) |
| `feature/metrics-threading` | `executor.pool.size/max`, `executor.queued/active/completed`, `executor.task.duration/queue_time` |
| `feature/metrics-asyncio` | `asyncio.eventloop.delay`, `asyncio.task.count` |
| `feature/metrics-aio-pika` | `messaging.client.operation.duration`, `messaging.client.sent.messages`, `messaging.process.duration`, `messaging.client.consumed.messages` |
| `feature/metrics-aiokafka` | `messaging.client.*` for send/receive |

## Screenshots

Panels rendered from the live demo (Grafana PNG rendering), one per
instrumented library:

| Library | Panel |
|---|---|
| gRPC | ![gRPC](screenshots/grpc.png) |
| aiohttp-client | ![aiohttp-client](screenshots/aiohttp-client.png) |
| aio-pika | ![aio-pika](screenshots/aio-pika.png) |
| aiokafka | ![aiokafka](screenshots/aiokafka.png) |
| sqlalchemy | ![sqlalchemy](screenshots/sqlalchemy.png) |
| redis | ![redis](screenshots/redis.png) |
| asyncio | ![asyncio](screenshots/asyncio.png) |
| threading | ![threading](screenshots/threading.png) |

## Run with Docker Compose

The fastest way: the compose stack starts the app, the brokers it talks to
(PostgreSQL, RabbitMQ, Kafka, Valkey), the OpenTelemetry collector,
VictoriaMetrics and Grafana with the dashboard provisioned automatically.

```sh
docker compose up -d --build
docker compose logs -f app
```

Then open:

* Grafana: http://127.0.0.1:3000 (admin/admin) — dashboard
  "OTel instrumentation metrics demo" is already imported;
* the app's Prometheus endpoint: http://127.0.0.1:9464/metrics.

Broker ports are also published on 127.0.0.1 for debugging: 5432 (postgres),
5672 and 15672 (rabbitmq, management UI), 29092 (kafka), 6379 (valkey).

`docker compose down` keeps the data in named volumes, `down -v` deletes them.

## Run locally (without containers)

Install the instrumentations from the `feature/metrics-all` branch of the
fork and the runtime dependencies:

```sh
git clone https://github.com/bespaltovyj/opentelemetry-python-contrib.git
cd opentelemetry-python-contrib
git checkout feature/metrics-all
python -m venv .venv && source .venv/bin/activate
pip install \
  instrumentation/opentelemetry-instrumentation-grpc \
  instrumentation/opentelemetry-instrumentation-aiohttp-client \
  instrumentation/opentelemetry-instrumentation-redis \
  instrumentation/opentelemetry-instrumentation-sqlalchemy \
  instrumentation/opentelemetry-instrumentation-threading \
  instrumentation/opentelemetry-instrumentation-asyncio \
  instrumentation/opentelemetry-instrumentation-aio-pika \
  instrumentation/opentelemetry-instrumentation-aiokafka
pip install aiohttp sqlalchemy psycopg2-binary redis fakeredis aio-pika aiokafka \
  grpcio prometheus-client opentelemetry-exporter-prometheus \
  opentelemetry-exporter-otlp-proto-http
```

Then run the app:

```sh
cd otel-metrics-demo
python app.py
# then scrape
curl localhost:9464/metrics
```

The demo also pushes metrics to the agent-box OpenTelemetry collector over
OTLP/HTTP (`http://otel-collector:4318/v1/metrics`, override with
`OTEL_EXPORTER_OTLP_ENDPOINT`), from where they land in VictoriaMetrics under
`job="metrics-demo"`. After the initial workload iterations a background task
keeps generating gRPC/SQLAlchemy/redis/executor traffic so the dashboards stay
live.

A local Prometheus scrape of `http://localhost:9464/metrics` works too. Both
paths now store underscored names in VictoriaMetrics: the Prometheus exporter
rewrites the dotted semconv names (`rpc.server.call.duration` becomes
`rpc_server_call_duration_bucket`), and the collector pipeline sanitizes the
OTLP metrics the same way before writing them to VM. The instrumentation
libraries and the package documentation keep the dotted semconv names; only
the storage/queryside uses underscores. The Grafana dashboard queries the
underscored names.

Optional environment variables (the agent-box defaults point at the profile
brokers and cache):

* `POSTGRES_DSN` - SQLAlchemy workload target, defaults to the agent-box
  PostgreSQL service.
* `AMQP_URL` - RabbitMQ connection string, defaults to
  `amqp://rabbitmq:rabbitmq@rabbitmq:5672/` (override with `RABBITMQ_USER` /
  `RABBITMQ_PASSWORD`).
* `KAFKA_BOOTSTRAP_SERVERS` - Kafka bootstrap, defaults to `kafka:9092`.
* `REDIS_HOST`/`REDIS_PORT` - defaults to `valkey:6379`; falls back to
  fakeredis when `REDIS_HOST` is empty.
* `DEMO_ITERATIONS` - number of workload iterations, defaults to 3.

After the initial workload iterations background tasks keep generating gRPC,
SQLAlchemy, redis, aio-pika, aiokafka and executor traffic so the dashboards
stay live; a periodic task (`inject_errors`) triggers failing calls so the
`error.type` tag shows up in every instrumentation.

The semconv opt-in flags are set by the application itself:
`OTEL_SEMCONV_STABILITY_OPT_IN=http,database,messaging`,
`OTEL_PYTHON_ASYNCIO_EVENT_LOOP_METRICS_ENABLED=true` and
`OTEL_PYTHON_THREADING_EXECUTOR_METRICS_ENABLED=true`.

The demo keeps a PostgreSQL engine, a checked-out connection and an aiohttp
session alive, so the pool/connection gauges still have data between scrapes.

## Grafana dashboard

`grafana-dashboard.json` is generated by `gen_dashboard.py` and published to
the agent-box Grafana (uid `otel-metrics-demo`):

* from the container: http://grafana:3000/d/otel-metrics-demo
* from the host: http://127.0.0.1:3000/d/otel-metrics-demo

Regenerate and re-import after changing the script with:

```sh
python3 gen_dashboard.py && curl -u admin:admin -X POST http://grafana:3000/api/dashboards/db \
  -H "Content-Type: application/json" \
  -d @grafana-dashboard.json
```

The panels filter on `job="metrics-demo"`, which the OTLP pipeline attaches
from the `service.name` resource attribute of the demo application. They do
not filter on the metric tags: every panel groups its query by the relevant
attributes (`sum by (rpc_method, rpc_response_status_code) (...)`) and puts
the tag values into the legend instead.
