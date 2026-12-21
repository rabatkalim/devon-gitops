"""Detect anomalies in container logs stored in Elasticsearch, on the free Basic license.

Model: for each (namespace, container), count log lines and error lines in fixed
buckets (5 minutes by default) over the last BASELINE_HOURS. The newest complete
bucket is scored against the earlier ones with a robust z-score, built on the median
and the median absolute deviation, so past incidents do not inflate the baseline.

A bucket is an anomaly when its score passes Z_THRESHOLD and the change is also large
in absolute terms:
  - error spike:  error lines jump (e.g. a crash loop, failing dependency)
  - log spike:    total volume jumps (e.g. retry storm, restart loop)
  - silence:      a normally chatty container stops logging (e.g. crashed, scaled to 0)

Each anomaly is written to the devon-anomalies index, one document per container,
bucket and kind, so reruns overwrite instead of duplicating. It carries sample log
lines, the failure signals found in them, and the runbooks and postmortems from
devon-knowledge that best match it.
"""

import datetime
import json
import os
import statistics
import urllib.error

from devon_es import KIBANA_URL, ensure_index, es, find_signals, kibana, wait_for_es

LOGS = os.environ.get("LOGS_INDEX", "filebeat-*")
ANOMALIES = os.environ.get("ANOMALIES_INDEX", "devon-anomalies")
KNOWLEDGE = os.environ.get("KNOWLEDGE_INDEX", "devon-knowledge")
BUCKET_MINUTES = int(os.environ.get("BUCKET_MINUTES", "5"))
LAG_MINUTES = int(os.environ.get("LAG_MINUTES", "1"))          # wait for late log lines
BASELINE_HOURS = int(os.environ.get("BASELINE_HOURS", "24"))
MIN_HISTORY_BUCKETS = int(os.environ.get("MIN_HISTORY_BUCKETS", "12"))
Z_THRESHOLD = float(os.environ.get("Z_THRESHOLD", "3.5"))
MIN_ERRORS = int(os.environ.get("MIN_ERRORS", "5"))
MIN_SPIKE_LINES = int(os.environ.get("MIN_SPIKE_LINES", "50"))
SILENCE_BASELINE_LINES = int(os.environ.get("SILENCE_BASELINE_LINES", "20"))
ERROR_TERMS = os.environ.get(
    "ERROR_TERMS", "error exception fatal panic traceback oomkilled refused failed"
)
EXCLUDE_NAMESPACES = [
    n.strip()
    for n in os.environ.get("EXCLUDE_NAMESPACES", "elastic,elastic-system").split(",")
    if n.strip()
]

MAPPING = {
    "mappings": {
        "properties": {
            "@timestamp": {"type": "date"},      # start of the anomalous bucket
            "detected_at": {"type": "date"},
            "namespace": {"type": "keyword"},
            "container": {"type": "keyword"},
            "kind": {"type": "keyword"},         # error_spike | log_spike | silence
            "severity": {"type": "keyword"},     # high | medium | low
            "value": {"type": "long"},
            "baseline_median": {"type": "float"},
            "score": {"type": "float"},
            "signals": {"type": "keyword"},
            "summary": {"type": "text"},
            "samples": {"type": "text"},
            "knowledge": {
                "properties": {
                    "title": {"type": "keyword"},
                    "doc_type": {"type": "keyword"},
                    "url": {"type": "keyword"},
                    "score": {"type": "float"},
                }
            },
        }
    }
}


def robust_z(history, value):
    """Robust z-score of value against history (Iglewicz and Hoaglin)."""
    med = statistics.median(history)
    mad = statistics.median(abs(x - med) for x in history)
    if mad > 0:
        return 0.6745 * (value - med) / mad, med
    # MAD is 0 when most buckets are equal, which is normal for error counts that are
    # usually 0. Fall back to the mean absolute deviation, then to the raw jump.
    meanad = statistics.fmean(abs(x - med) for x in history)
    if meanad > 0:
        return (value - med) / (1.253314 * meanad), med
    return float(value - med), med


def iso(ts):
    return ts.isoformat().replace("+00:00", "Z")


def window():
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=LAG_MINUTES)
    step = BUCKET_MINUTES * 60
    end = datetime.datetime.fromtimestamp(int(now.timestamp()) // step * step, datetime.timezone.utc)
    return end - datetime.timedelta(hours=BASELINE_HOURS), end


def fetch_series(start, end):
    """{(namespace, container): [(bucket_ms, lines, errors), ...]} with empty buckets as 0."""
    series, after = {}, None
    start_ms, end_ms = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    while True:
        composite = {
            "size": 200,
            "sources": [
                {"namespace": {"terms": {"field": "kubernetes.namespace"}}},
                {"container": {"terms": {"field": "kubernetes.container.name"}}},
            ],
        }
        if after:
            composite["after"] = after
        body = {
            "size": 0,
            "query": {
                "bool": {
                    "filter": [{"range": {"@timestamp": {"gte": iso(start), "lt": iso(end)}}}],
                    "must_not": [{"terms": {"kubernetes.namespace": EXCLUDE_NAMESPACES}}],
                }
            },
            "aggs": {
                "entity": {
                    "composite": composite,
                    "aggs": {
                        "t": {
                            "date_histogram": {
                                "field": "@timestamp",
                                "fixed_interval": f"{BUCKET_MINUTES}m",
                                "min_doc_count": 0,
                                "extended_bounds": {"min": start_ms, "max": end_ms - 1},
                            },
                            "aggs": {"errors": {"filter": {"match": {"message": ERROR_TERMS}}}},
                        }
                    },
                }
            },
        }
        result = es("POST", f"/{LOGS}/_search?allow_no_indices=true", body)
        agg = result.get("aggregations", {}).get("entity", {"buckets": []})
        for b in agg["buckets"]:
            key = (b["key"]["namespace"], b["key"]["container"])
            series[key] = [
                (t["key"], t["doc_count"], t["errors"]["doc_count"]) for t in b["t"]["buckets"]
            ]
        after = agg.get("after_key")
        if not agg["buckets"] or not after:
            return series


def evaluate(points, last_bucket_ms):
    """Score the last bucket of one container's series. Returns a list of findings."""
    if not points or points[-1][0] != last_bucket_ms:
        return []
    # Drop the leading empty buckets from before the container existed, so a newly
    # deployed container is not judged against hours of zeros.
    first = next((i for i, p in enumerate(points) if p[1] > 0), len(points))
    history, (_, lines, errors) = points[first:-1], points[-1]
    if len(history) < MIN_HISTORY_BUCKETS:
        return []
    findings = []

    z, med = robust_z([p[2] for p in history], errors)
    if z >= Z_THRESHOLD and errors >= MIN_ERRORS:
        findings.append(("error_spike", errors, med, z, "high" if z >= 2 * Z_THRESHOLD else "medium"))

    z, med = robust_z([p[1] for p in history], lines)
    if z >= Z_THRESHOLD and lines - med >= MIN_SPIKE_LINES:
        findings.append(("log_spike", lines, med, z, "medium"))
    elif lines == 0 and med >= SILENCE_BASELINE_LINES:
        findings.append(("silence", lines, med, z, "medium"))
    return findings


def sample_lines(namespace, container, start, end, errors_only, size=5):
    must = [{"match": {"message": ERROR_TERMS}}] if errors_only else []
    body = {
        "size": size,
        "sort": [{"@timestamp": "desc"}],
        "_source": ["message"],
        "query": {
            "bool": {
                "filter": [
                    {"term": {"kubernetes.namespace": namespace}},
                    {"term": {"kubernetes.container.name": container}},
                    {"range": {"@timestamp": {"gte": iso(start), "lt": iso(end)}}},
                ],
                "must": must,
            }
        },
    }
    hits = es("POST", f"/{LOGS}/_search?allow_no_indices=true", body)["hits"]["hits"]
    return [h["_source"].get("message", "")[:500] for h in hits]


def match_knowledge(container, text, signals):
    """Top runbooks and postmortems for this anomaly; [] if the index does not exist yet."""
    relevant = [{"multi_match": {
        "query": text[:4000],
        "fields": ["title^2", "symptom^2", "root_cause", "resolution", "body"],
    }}]
    if signals:
        relevant.append({"terms": {"signals": signals, "boost": 3}})
    # A postmortem about another app is only evidence if it shares a failure signal.
    other_app_postmortem = {"bool": {
        "filter": [{"term": {"doc_type": "postmortem"}}],
        "must_not": [{"term": {"app": container}}]
        + ([{"terms": {"signals": signals}}] if signals else []),
    }}
    body = {
        "size": 3,
        "_source": ["title", "doc_type", "url"],
        "query": {
            "bool": {
                # Must be relevant to the symptoms; a past incident of the same app ranks higher.
                "must": [{"bool": {"should": relevant, "minimum_should_match": 1}}],
                "must_not": [other_app_postmortem],
                "should": [{"term": {"app": container}}],
            }
        },
    }
    try:
        hits = es("POST", f"/{KNOWLEDGE}/_search", body)["hits"]["hits"]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise
    return [{**h["_source"], "score": round(h["_score"], 2)} for h in hits]


def ensure_data_views():
    """Create Kibana data views so the indexes show up in Discover. Best effort."""
    if not KIBANA_URL:
        return
    wanted = {
        ANOMALIES: {"name": "devon anomalies", "timeFieldName": "@timestamp"},
        KNOWLEDGE: {"name": "devon knowledge base", "timeFieldName": "indexed_at"},
        LOGS: {"name": "container logs", "timeFieldName": "@timestamp"},
    }
    try:
        existing = {v["title"] for v in kibana("GET", "/api/data_views")["data_view"]}
        for title, spec in wanted.items():
            if title not in existing:
                kibana("POST", "/api/data_views/data_view", {"data_view": {"title": title, **spec}})
                print(f"created kibana data view {title}")
    except (urllib.error.URLError, OSError, KeyError) as exc:
        print(f"skipping kibana data views: {exc}")


def main():
    wait_for_es()
    ensure_index(ANOMALIES, MAPPING)
    ensure_data_views()
    start, end = window()
    bucket = datetime.timedelta(minutes=BUCKET_MINUTES)
    last_start = end - bucket
    last_ms = int(last_start.timestamp() * 1000)
    now = iso(datetime.datetime.now(datetime.timezone.utc))

    series = fetch_series(start, end)
    lines = []
    for (namespace, container), points in sorted(series.items()):
        for kind, value, med, z, severity in evaluate(points, last_ms):
            if kind == "silence":
                # Nothing was logged in the bucket: show what it said before going quiet.
                samples = sample_lines(namespace, container, start, last_start, errors_only=False)
            else:
                samples = sample_lines(namespace, container, last_start, end, kind == "error_spike")
            signals = find_signals("\n".join(samples))
            what = {"error_spike": "error lines", "log_spike": "log lines", "silence": "log lines"}[kind]
            summary = (
                f"{namespace}/{container}: {kind.replace('_', ' ')}, {value} {what} in "
                f"{BUCKET_MINUTES}m vs usual {med:g} (score {z:.1f})"
            )
            query_text = " ".join([summary, *signals, *samples])
            if kind == "silence":
                query_text += " container stopped logging crashed not running"
            doc = {
                "@timestamp": iso(last_start),
                "detected_at": now,
                "namespace": namespace,
                "container": container,
                "kind": kind,
                "severity": severity,
                "value": value,
                "baseline_median": med,
                "score": round(z, 2),
                "signals": signals,
                "summary": summary,
                "samples": samples,
                "knowledge": match_knowledge(container, query_text, signals),
            }
            lines.append(json.dumps({"index": {"_index": ANOMALIES, "_id": f"{namespace}/{container}/{kind}/{last_ms}"}}))
            lines.append(json.dumps(doc))
            print(summary, "| knowledge:", [k["title"] for k in doc["knowledge"]])

    if lines:
        result = es("POST", "/_bulk?refresh=true", "\n".join(lines) + "\n", ndjson=True)
        if result.get("errors"):
            raise SystemExit(f"bulk indexing failed: {result['items'][:3]}")
    print(f"checked {len(series)} containers for bucket {iso(last_start)}: {len(lines) // 2} anomalies")


if __name__ == "__main__":
    main()
