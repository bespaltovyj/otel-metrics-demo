[asyncio-Instrumentation]: added common metrics #5397

# Description

Implements the metrics from the issue: `asyncio.eventloop.delay` and `asyncio.task.count` metrics for the instrumented event loops, enabled with `OTEL_PYTHON_ASYNCIO_EVENT_LOOP_METRICS_ENABLED=true`.

I would be grateful for any answers and hints if I have missed or misunderstood anything.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/asyncio.png

Fixes #5397

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
