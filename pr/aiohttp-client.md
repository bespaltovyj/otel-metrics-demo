[aiohttp-client-Instrumentation]: added common metrics #5395

# Description

Implements the metrics from the issue: `http.client.request.body.size`, `http.client.response.body.size`, `http.client.active_requests` and `http.client.open_connections`, reported with the `http` semconv opt-in.

I would be grateful for any answers and hints if I have missed or misunderstood anything.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/aiohttp-client.png

Fixes #5395

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
