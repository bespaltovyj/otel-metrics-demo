#!/usr/bin/env python3
"""Generate grafana-dashboard.json for the OTel metrics demo.

Metrics and labels arrive in VictoriaMetrics with underscores (the collector
pipeline sanitizes OTLP names to the Prometheus conventions), so all the
queries below use underscored names. Panels do not filter by tags: they group
by them and put the tag values into the legend instead.
"""

import json

UID = "otel-metrics-demo"
JOB = "metrics-demo"

LEGEND_CALCS = ["min", "max", "mean", "median", "lastNotNull"]
LEGEND_CALCS_SUM = ["sum"]

DS = {"type": "prometheus", "uid": "${datasource}"}


def selector(metric, labels=()):
    lines = [f"{metric}{{"]
    lines.append(f'  job="{JOB}",')
    for name, value in labels:
        lines.append(f'  {name}="{value}",')
    lines.append("}")
    return "\n".join(lines)


def rate_query(metric, by):
    return (
        f"sum by ({', '.join(by)}) (\n"
        f"  rate(\n"
        f"    {selector(metric)}[$timeWindow]\n"
        f"  )\n"
        f") > 0"
    )


def increase_query(metric, by):
    return (
        f"sum by ({', '.join(by)}) (\n"
        f"  increase(\n"
        f"    {selector(metric)}[$timeWindow]\n"
        f"  )\n"
        f") > 0"
    )


def hist_query(metric, by, quantile=0.95):
    grouping = ", ".join([*by, "le"])
    return (
        f"histogram_quantile(\n"
        f"  {quantile},\n"
        f"  sum by ({grouping}) (\n"
        f"    rate(\n"
        f"      {selector(metric)}[$timeWindow]\n"
        f"    )\n"
        f"  )\n"
        f") > 0"
    )


def gauge_query(metric, by, agg="avg"):
    grouping = f" by ({', '.join(by)})" if by else ""
    return f"{agg}{grouping} (\n  {selector(metric)}\n) > 0"


def target(expr, ref_id, legend, legend_calcs=LEGEND_CALCS):
    return {
        "datasource": DS,
        "editorMode": "code",
        "expr": expr,
        "interval": "$timeWindow",
        "legendFormat": legend,
        "range": True,
        "refId": ref_id,
        "_legendCalcs": legend_calcs,
    }


_id = 0


def next_id():
    global _id
    _id += 1
    return _id


def panel(title, description, targets, h=8, w=12):
    return {
        "id": next_id(),
        "type": "timeseries",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": 0, "y": 0},
        "interval": "$timeWindow",
        "fieldConfig": {
            "defaults": {
                "custom": {
                    "drawStyle": "line",
                    "showPoints": "never",
                    "spanNulls": False,
                },
                "color": {"mode": "palette-classic"},
            },
            "overrides": [],
        },
        "options": {
            "tooltip": {"mode": "multi", "sort": "desc"},
            "legend": {
                "displayMode": "table",
                "placement": "bottom",
                "showLegend": True,
                "calcs": targets[0].pop("_legendCalcs"),
            },
        },
        "targets": targets,
    }


def row(title):
    return {
        "id": next_id(),
        "type": "row",
        "title": title,
        "gridPos": {"h": 1, "w": 24, "x": 0, "y": 0},
        "collapsed": False,
        "panels": [],
    }


ROWS = [
    (
        "gRPC",
        "opentelemetry-instrumentation-grpc: rpc.server.call.duration / rpc.client.call.duration (opt-in free, new semconv)",
        [
            panel(
                "Server calls per second",
                "rpc.server.call.duration count, grouped by rpc.method and rpc.response.status_code",
                [target(rate_query("rpc_server_call_duration_count", ["rpc_method", "rpc_response_status_code"]), "server_calls", "{{rpc_method}} {{rpc_response_status_code}}")],
            ),
            panel(
                "Server call duration p95 (s)",
                "rpc.server.call.duration, grouped by rpc.method",
                [target(hist_query("rpc_server_call_duration_bucket", ["rpc_method"]), "server_p95", "p95 {{rpc_method}}")],
            ),
            panel(
                "Client calls per second",
                "rpc.client.call.duration count, grouped by rpc.method and rpc.response.status_code",
                [target(rate_query("rpc_client_call_duration_count", ["rpc_method", "rpc_response_status_code"]), "client_calls", "{{rpc_method}} {{rpc_response_status_code}}")],
            ),
            panel(
                "Client call duration p95 (s)",
                "rpc.client.call.duration, grouped by rpc.method",
                [target(hist_query("rpc_client_call_duration_bucket", ["rpc_method"]), "client_p95", "p95 {{rpc_method}}")],
            ),
            panel(
                "RPC errors per second by type",
                "failed calls grouped by error.type (empty type = successful calls)",
                [
                    target(rate_query("rpc_server_call_duration_count", ["error_type"]), "server_errors", "server {{error_type}}"),
                    target(rate_query("rpc_client_call_duration_count", ["error_type"]), "client_errors", "client {{error_type}}"),
                ],
                w=24,
            ),
        ],
    ),
    (
        "aiohttp-client",
        "opentelemetry-instrumentation-aiohttp-client: body sizes, active requests, open connections (http opt-in)",
        [
            panel(
                "HTTP requests per second",
                "http.client.request.duration count, grouped by http.request.method and http.response.status_code",
                [target(rate_query("http_client_request_duration_count", ["http_request_method", "http_response_status_code"]), "requests", "{{http_request_method}} {{http_response_status_code}}")],
            ),
            panel(
                "Request duration p95 (s)",
                "http.client.request.duration, grouped by http.request.method",
                [target(hist_query("http_client_request_duration_bucket", ["http_request_method"]), "p95", "p95 {{http_request_method}}")],
            ),
            panel(
                "Active requests",
                "http.client.active_requests, grouped by http.request.method",
                [target(gauge_query("http_client_active_requests", ["http_request_method"], agg="sum"), "active", "{{http_request_method}}")],
            ),
            panel(
                "Open connections",
                "http.client.open_connections, grouped by http.connection.state",
                [target(gauge_query("http_client_open_connections", ["http_connection_state"], agg="sum"), "connections", "{{http_connection_state}}")],
            ),
            panel(
                "Body size p95 (By)",
                "http.client.request/response.body.size, grouped by direction and http.request.method",
                [
                    target(hist_query("http_client_request_body_size_bucket", ["http_request_method"]), "request_size", "request {{http_request_method}}"),
                    target(hist_query("http_client_response_body_size_bucket", ["http_request_method"]), "response_size", "response {{http_request_method}}"),
                ],
            ),
            panel(
                "HTTP errors per second by type",
                "failed requests grouped by error.type (empty type = successful requests)",
                [target(rate_query("http_client_request_duration_count", ["error_type"]), "errors", "{{error_type}}")],
            ),
        ],
    ),
    (
        "aio-pika",
        "opentelemetry-instrumentation-aio-pika: publish and consume metrics (messaging opt-in)",
        [
            panel(
                "Published messages per second",
                "messaging.client.sent.messages, grouped by messaging.destination.name",
                [target(rate_query("messaging_client_sent_messages", ["messaging_destination_name"]), "published", "{{messaging_destination_name}}")],
            ),
            panel(
                "Publish duration p95 (s)",
                "messaging.client.operation.duration (publish), grouped by messaging.destination.name",
                [target(hist_query("messaging_client_operation_duration_bucket", ["messaging_destination_name"]), "publish_p95", "p95 {{messaging_destination_name}}")],
            ),
            panel(
                "Consumed messages per second",
                "messaging.client.consumed.messages, grouped by messaging.destination.name",
                [target(rate_query("messaging_client_consumed_messages", ["messaging_destination_name"]), "consumed", "{{messaging_destination_name}}")],
            ),
            panel(
                "Process duration p95 (s)",
                "messaging.process.duration of the consume callbacks, grouped by messaging.destination.name",
                [target(hist_query("messaging_process_duration_bucket", ["messaging_destination_name"]), "process_p95", "p95 {{messaging_destination_name}}")],
            ),
            panel(
                "Messaging errors per second by type",
                "failed operations grouped by error.type (empty type = successful operations)",
                [
                    target(rate_query("messaging_client_sent_messages", ["error_type"]), "publish_errors", "publish {{error_type}}"),
                    target(rate_query("messaging_client_consumed_messages", ["error_type"]), "consume_errors", "consume {{error_type}}"),
                ],
                w=24,
            ),
        ],
    ),
    (
        "aiokafka",
        "opentelemetry-instrumentation-aiokafka: send/receive metrics (messaging opt-in)",
        [
            panel(
                "Sent messages per second",
                "messaging.client.sent.messages, grouped by messaging.destination.name",
                [target(rate_query("messaging_client_sent_messages", ["messaging_destination_name"]), "sent", "{{messaging_destination_name}}")],
            ),
            panel(
                "Client operation duration p95 (s)",
                "messaging.client.operation.duration, grouped by messaging.operation.name and messaging.destination.name",
                [target(hist_query("messaging_client_operation_duration_bucket", ["messaging_operation_name", "messaging_destination_name"]), "operation_p95", "p95 {{messaging_operation_name}} {{messaging_destination_name}}")],
            ),
            panel(
                "Consumed messages per second",
                "messaging.client.consumed.messages, grouped by messaging.destination.name and messaging.consumer.group.name",
                [target(rate_query("messaging_client_consumed_messages", ["messaging_destination_name", "messaging_consumer_group_name"]), "consumed", "{{messaging_destination_name}} {{messaging_consumer_group_name}}")],
            ),
            panel(
                "Kafka errors per second by type",
                "failed operations grouped by error.type and messaging.operation.name (empty type = successful operations)",
                [target(rate_query("messaging_client_operation_duration_count", ["messaging_operation_name", "error_type"]), "errors", "{{messaging_operation_name}} {{error_type}}")],
                w=24,
            ),
        ],
    ),
    (
        "sqlalchemy",
        "opentelemetry-instrumentation-sqlalchemy: connection pool metrics (db.client.connection.count always on, the rest need the database opt-in)",
        [
            panel(
                "Pool connections",
                "db.client.connection.count, grouped by db.client.connection.pool.name and db.client.connection.state",
                [target(gauge_query("db_client_connection_count", ["db_client_connection_pool_name", "db_client_connection_state"], agg="avg"), "connections", "{{db_client_connection_state}} {{db_client_connection_pool_name}}")],
            ),
            panel(
                "Pool limits",
                "db.client.connection.max and db.client.connection.idle.max, grouped by db.client.connection.pool.name",
                [
                    target(gauge_query("db_client_connection_max", ["db_client_connection_pool_name"], agg="max"), "pool_max", "max {{db_client_connection_pool_name}}"),
                    target(gauge_query("db_client_connection_idle_max", ["db_client_connection_pool_name"], agg="max"), "idle_max", "idle max {{db_client_connection_pool_name}}"),
                ],
            ),
            panel(
                "Operation duration p95 (s)",
                "db.client.operation.duration, grouped by db.operation.name",
                [target(hist_query("db_client_operation_duration_bucket", ["db_operation_name"]), "operation_p95", "p95 {{db_operation_name}}")],
            ),
            panel(
                "DB errors per second by type",
                "failed operations grouped by db.operation.name and error.type (empty type = successful operations)",
                [target(rate_query("db_client_operation_duration_count", ["db_operation_name", "error_type"]), "errors", "{{db_operation_name}} {{error_type}}")],
                w=24,
            ),
        ],
    ),
    (
        "redis",
        "opentelemetry-instrumentation-redis: command durations and connection pool metrics (database opt-in)",
        [
            panel(
                "Redis operations per second",
                "db.client.operation.duration count, grouped by db.operation.name",
                [target(rate_query("db_client_operation_duration_count", ["db_operation_name"]), "operations", "{{db_operation_name}}")],
            ),
            panel(
                "Operation duration p95 (s)",
                "db.client.operation.duration, grouped by db.operation.name",
                [target(hist_query("db_client_operation_duration_bucket", ["db_operation_name"]), "operation_p95", "p95 {{db_operation_name}}")],
            ),
            panel(
                "Pool connections",
                "db.client.connection.count, grouped by db.client.connection.pool.name and db.client.connection.state",
                [target(gauge_query("db_client_connection_count", ["db_client_connection_pool_name", "db_client_connection_state"], agg="avg"), "connections", "{{db_client_connection_state}} {{db_client_connection_pool_name}}")],
            ),
            panel(
                "Pool max",
                "db.client.connection.max, grouped by db.client.connection.pool.name",
                [target(gauge_query("db_client_connection_max", ["db_client_connection_pool_name"], agg="max"), "pool_max", "{{db_client_connection_pool_name}}")],
            ),
            panel(
                "Redis errors per second by type",
                "failed operations grouped by error.type (empty type = successful operations)",
                [target(rate_query("db_client_operation_duration_count", ["error_type"]), "errors", "{{error_type}}")],
                w=24,
            ),
        ],
    ),
    (
        "asyncio",
        "opentelemetry-instrumentation-asyncio: process metrics (always on) and event loop metrics (OTEL_PYTHON_ASYNCIO_EVENT_LOOP_METRICS_ENABLED=true)",
        [
            panel(
                "Tasks not done yet",
                "asyncio.task.count (no attributes)",
                [target(gauge_query("asyncio_task_count", [], agg="avg"), "tasks", "tasks")],
            ),
            panel(
                "Event loop delay (s)",
                "asyncio.eventloop.delay quantiles of the 100ms callback",
                [
                    target(hist_query("asyncio_eventloop_delay_bucket", [], quantile=0.5), "p50", "p50"),
                    target(hist_query("asyncio_eventloop_delay_bucket", [], quantile=0.95), "p95", "p95"),
                    target(hist_query("asyncio_eventloop_delay_bucket", [], quantile=0.99), "p99", "p99"),
                ],
            ),
            panel(
                "Process duration p95 (s)",
                "asyncio.process.duration, grouped by type and state",
                [target(hist_query("asyncio_process_duration_bucket", ["type", "state"]), "process_p95", "p95 {{type}} {{state}}")],
            ),
            panel(
                "Processes created per second",
                "asyncio.process.created, grouped by type and state",
                [target(rate_query("asyncio_process_created", ["type", "state"]), "created", "{{type}} {{state}}")],
            ),
        ],
    ),
    (
        "threading",
        "opentelemetry-instrumentation-threading: ThreadPoolExecutor metrics (OTEL_PYTHON_THREADING_EXECUTOR_METRICS_ENABLED=true)",
        [
            panel(
                "Executor pool and queue",
                "executor.pool.size, executor.pool.max and executor.queued, grouped by executor.name",
                [
                    target(gauge_query("executor_pool_size", ["executor_name"], agg="avg"), "pool_size", "size {{executor_name}}"),
                    target(gauge_query("executor_pool_max", ["executor_name"], agg="max"), "pool_max", "max {{executor_name}}"),
                    target(gauge_query("executor_queued", ["executor_name"], agg="avg"), "queued", "queued {{executor_name}}"),
                ],
            ),
            panel(
                "Active tasks",
                "executor.active, grouped by executor.name",
                [target(gauge_query("executor_active", ["executor_name"], agg="sum"), "active", "{{executor_name}}")],
            ),
            panel(
                "Task duration p95 (s)",
                "executor.task.duration, grouped by executor.name",
                [target(hist_query("executor_task_duration_bucket", ["executor_name"]), "task_p95", "p95 {{executor_name}}")],
            ),
            panel(
                "Queue time p95 (s)",
                "executor.task.queue_time, grouped by executor.name",
                [target(hist_query("executor_task_queue_time_bucket", ["executor_name"]), "queue_p95", "p95 {{executor_name}}")],
            ),
            panel(
                "Completed tasks per second",
                "executor.completed, grouped by executor.name and error.type (empty type = successful tasks)",
                [target(rate_query("executor_completed", ["executor_name", "error_type"]), "completed", "{{executor_name}} {{error_type}}")],
                w=24,
            ),
        ],
    ),
]


def build():
    panels = []
    y = 0
    for title, _desc, row_panels in ROWS:
        r = row(title)
        r["gridPos"]["y"] = y
        panels.append(r)
        y += 1
        x = 0
        for p in row_panels:
            panels.append(p)
            p["gridPos"]["y"] = y
            if p["gridPos"]["w"] == 24:
                y += p["gridPos"]["h"]
                x = 0
            else:
                p["gridPos"]["x"] = x
                x += p["gridPos"]["w"]
                if x >= 24:
                    y += p["gridPos"]["h"]
                    x = 0
        if x != 0:
            y += 8

    dashboard = {
        "uid": UID,
        "title": "OTel instrumentation metrics demo",
        "description": "Metrics of the opentelemetry-python-contrib instrumentations, grouped by their attributes. Data arrives via the OTLP pipeline with Prometheus-sanitized (underscored) names.",
        "tags": ["opentelemetry", "metrics-demo"],
        "timezone": "browser",
        "editable": True,
        "graphTooltip": 1,
        "time": {"from": "now-1h", "to": "now"},
        "refresh": "",
        "schemaVersion": 39,
        "version": 1,
        "panels": panels,
        "templating": {
            "list": [
                {
                    "name": "datasource",
                    "label": "Datasource",
                    "type": "datasource",
                    "query": "prometheus",
                    "current": {"selected": False, "text": "VictoriaMetrics", "value": "victoria-metrics"},
                    "hide": 0,
                    "includeAll": False,
                    "multi": False,
                    "options": [],
                    "refresh": 1,
                    "regex": "",
                },
                {
                    "name": "timeWindow",
                    "label": "Window",
                    "type": "custom",
                    "query": "1m,5m,30m,1h,1d",
                    "current": {"selected": False, "text": "5m", "value": "5m"},
                    "options": [
                        {"selected": False, "text": "1m", "value": "1m"},
                        {"selected": True, "text": "5m", "value": "5m"},
                        {"selected": False, "text": "30m", "value": "30m"},
                        {"selected": False, "text": "1h", "value": "1h"},
                        {"selected": False, "text": "1d", "value": "1d"},
                    ],
                    "hide": 0,
                    "includeAll": False,
                    "multi": False,
                    "allowCustomValue": True,
                },
            ]
        },
    }
    return dashboard


if __name__ == "__main__":
    model = build()
    with open("grafana-dashboard.json", "w") as f:
        json.dump({"dashboard": model, "folderUid": None, "message": "regenerate: underscored names, group by tags", "overwrite": True}, f, indent=2)
    # raw model for the Grafana provisioning of the docker compose stack
    with open("grafana/provisioning/dashboards/otel-metrics-demo.json", "w") as f:
        json.dump(model, f, indent=2)
    n_queries = sum(len(p["targets"]) for _t, _d, ps in ROWS for p in ps)
    n_panels = sum(len(ps) for _t, _d, ps in ROWS)
    print(f"panels={n_panels} queries={n_queries}")
