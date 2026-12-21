"""Keep Elasticsearch's disk use under a budget (1 GB by default).

The data volume is minikube hostPath storage, which does not enforce the PVC size,
so the cap is enforced here. Container logs are the only data that grows quickly,
so they absorb the budget:

  - An ILM policy (named like Filebeat's own, "filebeat", so the Filebeat data stream
    uses it) rolls logs over to a new backing index every ROLLOVER_SIZE_MB or
    ROLLOVER_AGE, and deletes backing indices older than MAX_AGE as a backstop.
  - Each run, if everything Elasticsearch stores adds up to more than DISK_BUDGET_MB,
    the oldest log backing indices are deleted until it fits. The index being written
    is never deleted, so it is rolled over early if it grew past ROLLOVER_SIZE_MB
    before ILM's next check.
"""

import os
import urllib.error

from devon_es import es, wait_for_es

BUDGET = int(os.environ.get("DISK_BUDGET_MB", "1024")) * 1024 * 1024
ROLLOVER_MB = int(os.environ.get("ROLLOVER_SIZE_MB", "100"))
ROLLOVER_AGE = os.environ.get("ROLLOVER_AGE", "6h")
MAX_AGE = os.environ.get("MAX_AGE", "2d")
LOG_STREAMS = os.environ.get("LOG_STREAMS", "filebeat-*")
POLICY = os.environ.get("ILM_POLICY", "filebeat")


def mb(n):
    return f"{n / 1024 / 1024:.0f}MB"


def ensure_policy():
    es("PUT", f"/_ilm/policy/{POLICY}", {"policy": {"phases": {
        "hot": {"actions": {"rollover": {
            "max_primary_shard_size": f"{ROLLOVER_MB}mb", "max_age": ROLLOVER_AGE}}},
        "delete": {"min_age": MAX_AGE, "actions": {"delete": {}}},
    }}})


def index_sizes():
    """{index name: (bytes on disk, creation ms)} for every index, hidden ones included."""
    rows = es("GET", "/_cat/indices?format=json&bytes=b&h=index,store.size,creation.date"
                     "&expand_wildcards=all")
    return {r["index"]: (int(r["store.size"] or 0), int(r["creation.date"])) for r in rows}


def log_backing_indices():
    """(deletable backing indices, write indices) across the log data streams."""
    try:
        streams = es("GET", f"/_data_stream/{LOG_STREAMS}")["data_streams"]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return [], []
        raise
    deletable, writing = [], []
    for stream in streams:
        names = [i["index_name"] for i in stream["indices"]]
        deletable += names[:-1]
        writing.append((stream["name"], names[-1]))
    return deletable, writing


def main():
    wait_for_es()
    ensure_policy()
    sizes = index_sizes()
    total = sum(size for size, _ in sizes.values())
    deletable, writing = log_backing_indices()

    for stream, index in writing:
        if sizes.get(index, (0, 0))[0] > ROLLOVER_MB * 1024 * 1024:
            es("POST", f"/{stream}/_rollover")
            print(f"rolled over {stream}: {index} is {mb(sizes[index][0])}")

    deleted = 0
    for index in sorted(deletable, key=lambda i: sizes.get(i, (0, 0))[1]):
        if total <= BUDGET:
            break
        size = sizes.get(index, (0, 0))[0]
        es("DELETE", f"/{index}")
        total -= size
        deleted += 1
        print(f"deleted {index} ({mb(size)}) to stay under {mb(BUDGET)}")

    print(f"disk use {mb(total)} of {mb(BUDGET)} budget; {deleted} log indices deleted")
    if total > BUDGET:
        print("still over budget: only the indices being written remain; "
              "they roll over at the next run")


if __name__ == "__main__":
    main()
