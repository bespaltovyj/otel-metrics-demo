[threading-Instrumentation]: added common metrics #5396

# Description

Implements the metrics from the issue: `executor.pool.size`, `executor.pool.max`, `executor.queued`, `executor.active`, `executor.completed`, `executor.task.duration` and `executor.task.queue_time` for `futures.ThreadPoolExecutor`, enabled with `OTEL_PYTHON_THREADING_EXECUTOR_METRICS_ENABLED=true`.

I would be grateful for any answers and hints if I have missed or misunderstood anything.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/threading.png

Fixes #5396

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
