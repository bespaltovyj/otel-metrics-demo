#!/usr/bin/env python3
"""Validate every query of grafana-dashboard.json against VictoriaMetrics.

Each expression is evaluated as a range query over the last 10 minutes (with
$timeWindow substituted); a query counts as alive when at least one returned
point is non-null and non-zero (panels end with `> 0`, which filters zero
points out at the storage side too).
"""

import json
import sys
import time
import urllib.parse
import urllib.request

VM = "http://victoria-metrics:8428"


def main() -> int:
    doc = json.load(open("grafana-dashboard.json"))
    panels = doc["dashboard"]["panels"]
    exprs = [
        (p["title"], t["refId"], t["expr"])
        for p in panels
        if p.get("type") == "timeseries"
        for t in p["targets"]
    ]
    now = int(time.time())
    empty, ok = [], 0
    for title, ref, expr in exprs:
        query = expr.replace("$timeWindow", "5m")
        body = urllib.parse.urlencode(
            {"query": query, "start": now - 600, "end": now, "step": "30"}
        ).encode()
        request = urllib.request.Request(f"{VM}/api/v1/query_range", data=body)
        try:
            result = json.load(urllib.request.urlopen(request))
            series = result["data"]["result"]
            alive = any(
                any(value not in (None, "0") for _, value in s["values"])
                for s in series
            )
            if alive:
                ok += 1
            else:
                empty.append((title, ref))
        except Exception as exc:  # noqa: BLE001 - report and continue
            empty.append((title, ref, str(exc)[:80]))
    print(f"with data: {ok}/{len(exprs)}")
    for item in empty:
        print("EMPTY:", item)
    return 0 if ok == len(exprs) else 1


if __name__ == "__main__":
    sys.exit(main())
