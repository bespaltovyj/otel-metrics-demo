[aiokafka-Instrumentation]: added common metrics #5346

# Description

Implements the metrics from the issue: `messaging.client.operation.duration`, `messaging.client.sent.messages` and `messaging.client.consumed.messages` for the producer and the consumer, reported with the `messaging` semconv opt-in.

I would be grateful for any answers and hints if I have missed or misunderstood anything.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/aiokafka.png

Fixes #5346

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
