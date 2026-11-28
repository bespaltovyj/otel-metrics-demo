[grpc-Instrumentation]: added common metrics #5190

# Description

Implements the metrics from the issue: `rpc.server.call.duration` and `rpc.client.call.duration` histograms for the sync and aio client and server interceptors.

I would be grateful for any answers and hints if I have missed or misunderstood anything — this is my first contribution to this project.

I have also prepared a demo project that exercises the new metrics end to end: https://github.com/bespaltovyj/otel-metrics-demo
Would it be appropriate to include a screenshot of the metrics in this PR description? The screenshot: https://github.com/bespaltovyj/otel-metrics-demo/blob/main/screenshots/grpc.png

Fixes #5190

The code in this PR was generated with AI; I reviewed it myself before opening this PR.
