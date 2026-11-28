[sqlalchemy-Instrumentation]: added common metrics #5344

# Description

Implements the metrics from the issue: `db.client.connection.max` and `db.client.connection.idle.max` pool limit metrics and the `db.client.operation.duration` histogram, reported with the `database` semconv opt-in.

I would be grateful for any answers and hints if I have missed or misunderstood anything.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/sqlalchemy.png

Fixes #5344

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
