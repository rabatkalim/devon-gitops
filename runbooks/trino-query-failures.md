# Runbook: Trino down or queries failing

**Symptom:** the `trino` pod in `data` restarts (often OOMKilled), or Trino is up but queries on one catalog fail.

1. If the pod restarts, check `lastState.terminated.reason`. OOMKilled means the container limit in `platform/data/trino/deployment.yaml` is below what the JVM needs: the `-Xmx` heap in `platform/data/trino/config.yaml` (`jvm.config`) plus about 50% for code cache, metaspace and threads.
2. If Trino is healthy, run a query per catalog: `SELECT count(*) FROM tpch.tiny.nation` (built in, no dependencies) and `SELECT count(*) FROM kafka.default.events`. If only `kafka` fails, the problem is the Kafka catalog or Kafka itself.
3. For the Kafka catalog, check `kafka.nodes` in `trino-catalog` (`platform/data/trino/config.yaml`) resolves and points at `kafka.data.svc.cluster.local:9092`. If it does, follow the Kafka runbook.
4. Check git history of `platform/data/trino/` for a recent change to memory, the JVM config or catalogs, and revert it.
5. Verify: both queries return rows, and the pod has no new restarts for a few minutes.
