"""Shared helpers for the devon Elasticsearch jobs: an HTTP client and signal patterns.

Standard library only, so the jobs run on a stock python image.
"""

import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ES_URL = os.environ["ES_URL"].rstrip("/")
KIBANA_URL = os.environ.get("KIBANA_URL", "").rstrip("/")
_AUTH = "Basic " + base64.b64encode(
    f"{os.environ['ES_USER']}:{os.environ['ES_PASSWORD']}".encode()
).decode()

# Kubernetes failure signal -> case-insensitive pattern that indicates it in text.
# Runbooks are tagged with these, and anomalies are tagged from their log lines, so
# the two can be matched on the exact signal rather than only by full-text search.
SIGNALS = {
    "OOMKilled": r"oomkilled|out of memory",
    "CrashLoopBackOff": r"crashloopbackoff",
    "ImagePullBackOff": r"imagepullbackoff",
    "ErrImagePull": r"errimagepull",
    "CreateContainerConfigError": r"createcontainerconfigerror",
    "Evicted": r"\bevicted\b",
    "FailedScheduling": r"failedscheduling|insufficient (cpu|memory)",
    "FailedMount": r"failedmount",
    "Unhealthy": r"\bunhealthy\b",
    "ReadinessProbeFailed": r"readiness probe failed",
    "LivenessProbeFailed": r"liveness probe failed",
    "NetworkPolicy": r"networkpolic(y|ies)",
    "NoEndpoints": r"no (ready )?endpoints|endpointslice",
    "VolumeFull": r"\bpvc\b|persistentvolume|volume.*filling|no space left on device",
    "ConnectionRefused": r"connection refused|econnrefused",
    "Timeout": r"timed? ?out|deadline exceeded",
    "MissingConfig": r"missing (env|environment|config)|is not set|not defined",
}


def find_signals(text):
    return sorted(s for s, pat in SIGNALS.items() if re.search(pat, text, re.I))


def _request(url, method, body, headers, ndjson=False):
    data = None
    headers = {"Authorization": _AUTH, **headers}
    if body is not None:
        data = body.encode() if ndjson else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-ndjson" if ndjson else "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def es(method, path, body=None, ndjson=False):
    return _request(ES_URL + path, method, body, {}, ndjson)


def kibana(method, path, body=None):
    return _request(KIBANA_URL + path, method, body, {"kbn-xsrf": "true"})


def wait_for_es():
    for _ in range(30):
        try:
            if es("GET", "/_cluster/health")["status"] in ("green", "yellow"):
                return
        except (urllib.error.URLError, OSError) as exc:
            print(f"waiting for elasticsearch: {exc}")
        time.sleep(10)
    sys.exit("elasticsearch did not become ready")


def ensure_index(name, mapping):
    try:
        es("GET", f"/{name}")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        es("PUT", f"/{name}", mapping)
        print(f"created index {name}")
