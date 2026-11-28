"""Demo application exercising the OpenTelemetry instrumentation metric branches.

Runs workloads through every instrumented library and exposes the collected
metrics at http://localhost:9464/metrics (Prometheus exporter):

* gRPC (sync + aio, server and client) -> rpc.server.call.duration / rpc.client.call.duration
* aiohttp-client -> http.client.request.duration, body sizes, active_requests, open_connections
* redis (fakeredis when no broker is configured) -> db.client.operation.duration, pool metrics
* sqlalchemy (PostgreSQL) -> db.client.connection.*, db.client.operation.duration
* threading (ThreadPoolExecutor) -> executor.*
* asyncio -> asyncio.eventloop.delay, asyncio.task.count
* aio-pika (RabbitMQ, optional) -> messaging.* (publish/consume)
* aiokafka (Kafka, optional) -> messaging.* (send/receive)

Enable the optional brokers with the AMQP_URL and KAFKA_BOOTSTRAP_SERVERS
environment variables; the related workloads are skipped when they are
unreachable.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import threading
import time
from concurrent import futures

import aiohttp
import sqlalchemy

# semconv opt-in and feature flags must be set before the instrumentors run
os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "http,database,messaging")
os.environ.setdefault("OTEL_PYTHON_ASYNCIO_EVENT_LOOP_METRICS_ENABLED", "true")
os.environ.setdefault("OTEL_PYTHON_THREADING_EXECUTOR_METRICS_ENABLED", "true")

import grpc
import sqlalchemy
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.instrumentation.aiohttp_client import AioHttpClientInstrumentor
from opentelemetry.instrumentation.aio_pika import AioPikaInstrumentor
from opentelemetry.instrumentation.aiokafka import AIOKafkaInstrumentor
from opentelemetry.instrumentation.asyncio import AsyncioInstrumentor
from opentelemetry.instrumentation.grpc import (
    GrpcAioInstrumentorClient,
    GrpcAioInstrumentorServer,
    GrpcInstrumentorClient,
    GrpcInstrumentorServer,
)
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.threading import ThreadingInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace.status import Status, StatusCode
from prometheus_client import start_http_server

import demo_pb2
import demo_pb2_grpc

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("metrics-demo")

POSTGRES_DSN = os.environ.get(
    "POSTGRES_DSN",
    f"postgresql://{os.environ.get('POSTGRES_USER', 'postgres')}:"
    f"{os.environ.get('POSTGRES_PASSWORD', 'postgres')}@"
    f"{os.environ.get('POSTGRES_HOST', 'postgres')}:{os.environ.get('POSTGRES_PORT', '5432')}/"
    f"{os.environ.get('POSTGRES_DB', 'postgres')}",
)
_rabbitmq_user = os.environ.get("RABBITMQ_USER", "rabbitmq")
_rabbitmq_password = os.environ.get("RABBITMQ_PASSWORD", "rabbitmq")
AMQP_URL = os.environ.get(
    "AMQP_URL",
    f"amqp://{_rabbitmq_user}:{_rabbitmq_password}@rabbitmq:5672/" if os.environ.get("RABBITMQ_USER") else "amqp://rabbitmq:rabbitmq@rabbitmq:5672/",
)
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
REDIS_HOST = os.environ.get("REDIS_HOST", "valkey")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))

trace.set_tracer_provider(TracerProvider(resource=Resource.create({"service.name": "metrics-demo"})))
reader = PrometheusMetricReader()
otlp_exporter = OTLPMetricExporter(
    endpoint=os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318") + "/v1/metrics"
)
metrics.set_meter_provider(
    MeterProvider(
        resource=Resource.create({"service.name": "metrics-demo"}),
        metric_readers=[reader, PeriodicExportingMetricReader(otlp_exporter)],
    )
)
start_http_server(9464)
log.info("Prometheus metrics exposed at http://localhost:9464/metrics")
log.info("Metrics also pushed via OTLP to %s", otlp_exporter._endpoint)

GrpcInstrumentorServer().instrument()
GrpcInstrumentorClient().instrument()
GrpcAioInstrumentorServer().instrument()
GrpcAioInstrumentorClient().instrument()
AioHttpClientInstrumentor().instrument()
RedisInstrumentor().instrument()
SQLAlchemyInstrumentor().instrument()
ThreadingInstrumentor().instrument()
AsyncioInstrumentor().instrument()
AioPikaInstrumentor().instrument()
AIOKafkaInstrumentor().instrument()


class Greeter(demo_pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        if request.name == "error":
            context.abort(grpc.StatusCode.INTERNAL, "boom")
        return demo_pb2.HelloReply(message=f"Hello, {request.name}!")

    async def SayHelloAsync(self, request, context):
        await asyncio.sleep(0.001)
        return demo_pb2.HelloReply(message=f"Hello, {request.name}!")


def grpc_sync_workload() -> None:
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    demo_pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    port = server.add_insecure_port("localhost:0")
    server.start()
    try:
        channel = grpc.insecure_channel(f"localhost:{port}")
        stub = demo_pb2_grpc.GreeterStub(channel)
        for name in ("world", "metrics", "grpc"):
            stub.SayHello(demo_pb2.HelloRequest(name=name))
        try:
            stub.SayHello(demo_pb2.HelloRequest(name="error"))
        except grpc.RpcError:
            pass  # recorded as a failed call
        channel.close()
    finally:
        server.stop(None)


def sqlalchemy_workload() -> None:
    from sqlalchemy import text

    engine = sqlalchemy.create_engine(
        POSTGRES_DSN, pool_size=3, max_overflow=1, pool_timeout=2, pool_logging_name="demo.workload"
    )
    SQLAlchemyInstrumentor().instrument(engine=engine)
    # keep the engine alive for the application lifetime so the pool metrics
    # are still observed when the endpoint is scraped
    _ENGINES.append(engine)
    with engine.connect() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS demo (id serial primary key, value text)"))
        connection.commit()
    for value in ("a", "b", "c"):
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO demo (value) VALUES (:value)"), {"value": value})
        with engine.connect() as connection:
            connection.execute(text("SELECT * FROM demo WHERE value = :value"), {"value": value})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT * FROM missing_table"))
    except Exception:
        pass  # recorded as a failed operation
    # block a connection to make pool pressure visible
    with engine.connect() as connection:
        connection.execute(text("SELECT pg_sleep(0.2)"))


# engines kept alive for the application lifetime so that the pool metrics
# are still observed when the Prometheus endpoint is scraped
_ENGINES = []


def redis_workload() -> None:
    if REDIS_HOST:
        import redis

        client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT)
    else:
        import fakeredis

        client = fakeredis.FakeStrictRedis()
    client.set("demo:key", "value")
    client.get("demo:key")
    with client.pipeline() as pipeline:
        pipeline.set("demo:a", 1)
        pipeline.set("demo:b", 2)
        pipeline.execute()
    try:
        client.lpush("demo:key", "x")
    except Exception:
        pass  # recorded as a failed command


def threading_workload() -> None:
    def task(sleep: float) -> str:
        time.sleep(sleep)
        return "done"

    executor = futures.ThreadPoolExecutor(max_workers=3, thread_name_prefix="demo-worker")
    list(executor.map(task, [0.05, 0.05, 0.1, 0.01, 0.01]))
    executor.shutdown(wait=True)


async def aiohttp_workload() -> None:
    session = http_session()
    for _ in range(3):
        async with session.get("/") as response:
            await response.read()
    payload = b"x" * 128
    async with session.post("/submit", data=payload) as response:
        await response.read()


class _HttpServer:
    """A local aiohttp server kept alive for the whole demo run."""

    def __init__(self) -> None:
        self._runner: web.AppRunner | None = None
        self._session: ClientSession | None = None

    async def start(self) -> None:
        from aiohttp import ClientSession, web

        async def handler(request: web.Request) -> web.Response:
            await asyncio.sleep(0.005)
            return web.json_response({"ok": True})

        async def slow_handler(request: web.Request) -> web.Response:
            await asyncio.sleep(1.5)
            return web.json_response({"ok": True})

        app = web.Application()
        app.router.add_get("/", handler)
        app.router.add_post("/submit", handler)
        app.router.add_get("/slow", slow_handler)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "localhost", 8087)
        await site.start()
        connector = aiohttp.TCPConnector(keepalive_timeout=60)
        self._session = ClientSession(base_url="http://localhost:8087", connector=connector)

    def http_session(self) -> ClientSession:
        return self._session

    async def keep_alive(self) -> None:
        """Issues requests so the pool keeps idle connections, the request body
        size histogram and the active requests gauge stay visible. The ~2.4s
        period is chosen so the in-flight request overlaps the metric exports
        regardless of their phase."""
        while True:
            try:
                async with self._session.post("/submit", data=b"x" * 4096) as response:
                    await response.read()
            except Exception:
                log.exception("keep-alive POST failed")
            try:
                async with self._session.get("/slow") as response:
                    await response.read()
            except Exception:
                log.exception("keep-alive request failed")
            await asyncio.sleep(0.9)

    async def stop(self) -> None:
        if self._session is not None:
            await self._session.close()
        if self._runner is not None:
            await self._runner.cleanup()


HTTP_SERVER = _HttpServer()


def http_session() -> ClientSession:
    return HTTP_SERVER.http_session()


async def grpc_aio_workload() -> None:
    server = grpc.aio.server()
    demo_pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    port = server.add_insecure_port("localhost:0")
    await server.start()
    try:
        channel = grpc.aio.insecure_channel(f"localhost:{port}")
        stub = demo_pb2_grpc.GreeterStub(channel)
        for name in ("aio-world",):
            await stub.SayHelloAsync(demo_pb2.HelloRequest(name=name))
        await channel.close()
    finally:
        await server.stop(None)


async def aio_pika_workload() -> None:
    import aio_pika

    connection = await aio_pika.connect(AMQP_URL)
    try:
        channel = await connection.channel()
        exchange = await channel.declare_exchange("demo.exchange", aio_pika.ExchangeType.DIRECT)
        queue = await channel.declare_queue("demo.queue", durable=True)
        await queue.bind(exchange, "demo.key")
        done = asyncio.Event()

        async def consume(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            await message.ack()
            done.set()

        await queue.consume(consume)
        for index in range(3):
            await exchange.publish(
                aio_pika.Message(body=f"message {index}".encode()),
                routing_key="demo.key",
            )
        await asyncio.wait_for(done.wait(), timeout=5)
    finally:
        await connection.close()


async def aiokafka_workload() -> None:
    import aiokafka

    topic = "demo-topic"
    producer = aiokafka.AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP)
    await producer.start()
    try:
        for index in range(3):
            await producer.send_and_wait(topic, f"message {index}".encode())
    finally:
        await producer.stop()

    consumer = aiokafka.AIOKafkaConsumer(
        topic,
        bootstrap_servers=KAFKA_BOOTSTRAP,
        group_id="metrics-demo",
        auto_offset_reset="earliest",
        consumer_timeout_ms=5000,
    )
    await consumer.start()
    try:
        async for record in consumer:
            if record.offset >= 2:
                break
    finally:
        await consumer.stop()


async def messaging_keep_alive() -> None:
    """Steady publish/consume traffic so the messaging panels stay live.

    Retries until the broker is reachable, so the app also starts cleanly in
    docker compose before RabbitMQ finishes initializing.
    """
    import aio_pika

    while True:
        try:
            connection = await aio_pika.connect(AMQP_URL)
            try:
                channel = await connection.channel()
                exchange = await channel.declare_exchange("demo.exchange", aio_pika.ExchangeType.DIRECT)
                queue = await channel.declare_queue("demo.queue", durable=True)
                await queue.bind(exchange, "demo.key")

                async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
                    await message.ack()

                await queue.consume(on_message)
                while True:
                    await exchange.publish(aio_pika.Message(body=b"tick"), routing_key="demo.key")
                    await asyncio.sleep(10)
            finally:
                await connection.close()
        except Exception:
            log.exception("messaging keep-alive failed, retrying in 5s")
            await asyncio.sleep(5)


async def kafka_keep_alive() -> None:
    """Steady send/receive traffic, retrying until the broker is reachable."""
    import aiokafka

    topic = "demo-topic"
    while True:
        producer = aiokafka.AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP)
        try:
            await producer.start()
            consumer = aiokafka.AIOKafkaConsumer(
                topic,
                bootstrap_servers=KAFKA_BOOTSTRAP,
                group_id="metrics-demo",
                auto_offset_reset="earliest",
                consumer_timeout_ms=500,
            )
            await consumer.start()
            try:
                ticks = 0
                while True:
                    await producer.send_and_wait(topic, b"tick")
                    # poll regularly so the receive metrics keep flowing
                    if ticks % 2 == 0:
                        try:
                            await consumer.getone()
                        except Exception:
                            pass
                    ticks += 1
                    await asyncio.sleep(1)
            finally:
                await consumer.stop()
        except Exception:
            log.exception("kafka keep-alive failed, retrying in 5s")
            await asyncio.sleep(5)
        finally:
            await producer.stop()


async def inject_errors() -> None:
    """Periodically trigger failing operations so the error.type tag shows up
    in the executor, aiohttp, aio-pika and aiokafka metrics."""
    executor = futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="error-injection")

    def failing_task() -> None:
        raise ValueError("injected failure")

    import aio_pika

    while True:
        executor.submit(failing_task)
        try:
            await http_session().get("http://localhost:9/")
        except Exception:
            pass  # recorded as a failed aiohttp request
        try:
            connection = await aio_pika.connect(AMQP_URL)
            try:
                channel = await connection.channel()
                queue = await channel.declare_queue("demo.error.queue", durable=True)

                async def raising_callback(message: aio_pika.abc.AbstractIncomingMessage) -> None:
                    await message.ack()
                    raise RuntimeError("injected consume failure")

                await queue.consume(raising_callback)
                await channel.default_exchange.publish(
                    aio_pika.Message(body=b"boom"),
                    routing_key="demo.error.queue",
                )
                await asyncio.sleep(2)
            finally:
                await connection.close()
        except Exception:
            pass  # the failing callback is recorded with error.type, the rest is cleaned up
        try:
            import aiokafka

            producer = aiokafka.AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP, max_request_size=1024)
            await producer.start()
            try:
                await producer.send_and_wait("demo-topic", b"x" * 4096)
            finally:
                await producer.stop()
        except Exception:
            pass  # recorded as a failed send
        await asyncio.sleep(300)


async def asyncio_workload() -> None:
    # blocking the loop makes asyncio.eventloop.delay visible
    async def blocker() -> None:
        await asyncio.sleep(0.05)
        time.sleep(0.15)

    await asyncio.gather(*[blocker() for _ in range(2)], asyncio.sleep(0.1))


async def background_traffic(keep_alive_engine) -> None:
    """Keeps generating a small steady load so the dashboard stays live."""
    executor = futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="background")
    # a single-worker executor with two tasks per loop keeps executor.queued above zero
    queue_demo = futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="queue-demo")
    ticks = 0
    while True:
        ticks += 1
        try:
            await asyncio.to_thread(grpc_sync_workload)
        except Exception:
            log.exception("background grpc traffic failed")
        try:
            with keep_alive_engine.connect() as connection:
                connection.execute(sqlalchemy.text("SELECT 1 + 1")).fetchall()
        except Exception:
            log.exception("background sqlalchemy traffic failed")
        try:
            await asyncio.to_thread(redis_workload)
        except Exception:
            log.exception("background redis traffic failed")
        try:
            executor.submit(time.sleep, 4.0)  # 4s task every 7s: any export phase catches it
        except Exception:
            log.exception("background executor traffic failed")
        try:
            queue_demo.submit(time.sleep, 2.0)
            queue_demo.submit(time.sleep, 2.0)
        except Exception:
            log.exception("background executor queue traffic failed")
        # ~7.5s loop period: coprime with the 60s metric export, so the 4s
        # executor task overlaps the exports regardless of their phase
        await asyncio.sleep(7)


async def main() -> None:
    await HTTP_SERVER.start()

    # keep a checked-out connection and an idle one so the pool state is visible
    keep_alive_engine = sqlalchemy.create_engine(
        POSTGRES_DSN, pool_size=2, max_overflow=1, pool_timeout=2, pool_logging_name="demo.keep_alive"
    )
    SQLAlchemyInstrumentor().instrument(engine=keep_alive_engine)
    _ENGINES.append(keep_alive_engine)
    keep_alive_connection = keep_alive_engine.connect()
    keep_alive_connection.execute(sqlalchemy.text("SELECT 1"))

    http_keep_alive = asyncio.create_task(HTTP_SERVER.keep_alive())
    traffic = asyncio.create_task(background_traffic(keep_alive_engine))
    messaging_traffic = asyncio.create_task(messaging_keep_alive())
    kafka_traffic = asyncio.create_task(kafka_keep_alive())
    errors = asyncio.create_task(inject_errors())

    workloads = [
        ("grpc-sync", lambda: asyncio.to_thread(grpc_sync_workload)),
        ("sqlalchemy", lambda: asyncio.to_thread(sqlalchemy_workload)),
        ("redis", lambda: asyncio.to_thread(redis_workload)),
        ("threading", lambda: asyncio.to_thread(threading_workload)),
        ("aiohttp-client", aiohttp_workload),
        ("grpc-aio", grpc_aio_workload),
        ("asyncio", asyncio_workload),
    ]
    if AMQP_URL:
        workloads.append(("aio-pika", aio_pika_workload))
    else:
        log.warning("AMQP_URL is not set, skipping the aio-pika workload")
    if KAFKA_BOOTSTRAP:
        workloads.append(("aiokafka", aiokafka_workload))
    else:
        log.warning("KAFKA_BOOTSTRAP_SERVERS is not set, skipping the aiokafka workload")

    iterations = int(os.environ.get("DEMO_ITERATIONS", "3"))
    for iteration in range(iterations):
        log.info("=== iteration %d/%d", iteration + 1, iterations)
        for name, workload in workloads:
            log.info("workload: %s", name)
            try:
                await workload()
            except Exception:
                log.exception("workload %s failed", name)
        await asyncio.sleep(0.2)

    log.info("workloads finished, keeping the process alive for Prometheus scrapes")
    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    asyncio.run(main())
