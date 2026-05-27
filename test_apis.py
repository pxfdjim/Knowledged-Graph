#!/usr/bin/env python3
import json, urllib.request, sys

endpoints = [
    ("/graph/overview?dataset=power", "Overview Power"),
    ("/graph/overview?dataset=hillary", "Overview Hillary"),
    ("/graph/overview?dataset=ep", "Overview Epstein"),
    ("/entities/search?q=test&dataset=power", "Search Power"),
    ("/entities/search?q=hillary&dataset=hillary", "Search Hillary"),
    ("/graph/subgraph?entity=test&dataset=power&depth=1", "Subgraph Power"),
    ("/graph/path?source=a&target=b&dataset=power", "Path Power"),
    ("/communities?dataset=power&level=final&limit=5", "Communities Power"),
    ("/communities?dataset=hillary&level=final&limit=5", "Communities Hillary"),
    ("/qa/examples?dataset=power&limit=5", "QA Examples Power"),
    ("/qa/examples?dataset=hillary&limit=5", "QA Examples Hillary"),
    ("/qa/ask?question=test&dataset=power", "QA Ask Power"),
    ("/qa/history?dataset=power", "QA History"),
    ("/powertopology/overview", "PT Overview"),
    ("/powertopology/importance?limit=3", "PT Importance"),
    ("/powertopology/geo?limit=3", "PT Geo"),
    ("/powertopology/communities?limit=3", "PT Communities"),
    ("/powertopology/subgraph?entity=test&depth=1", "PT Subgraph"),
    ("/powertopology/communities/0?limit=3", "PT Community Detail"),
    ("/explicit-node-identification/datasets", "Explicit Datasets"),
    ("/explicit-node-identification/hillary/rankings?ranking=matrix_pgtspr_top&limit=3", "Explicit Rankings"),
]

BASE = "http://localhost:8082/api"

for path, label in endpoints:
    url = BASE + path
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode("utf-8")
            status = resp.status
            preview = data[:300]
            print(f"[OK {status}] {label}: {path}")
            print(f"  -> {preview}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")[:200] if e.fp else ""
        print(f"[ERR {e.code}] {label}: {path}")
        print(f"  -> {body}")
    except Exception as e:
        print(f"[FAIL] {label}: {path}")
        print(f"  -> {e}")
    print()
