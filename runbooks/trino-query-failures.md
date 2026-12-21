# Runbook: Trino down or queries failing

**Symptom:** the `trino` pod in `data` restarts (often OOMKilled), or Trino is up but queries on one catalog fail.

1. If the pod restarts, check `lastState.terminated.reason`. OOMKilled means the container limit in `platform/data/trino/deployment.yaml` is below what the JVM needs: the `-Xmx` heap in `platform/data/trino/etc/jvm.config` plus about 50% for code cache, metaspace and threads. Trino uses over 1Gi even idle.
2. If Trino is healthy, run a query per catalog: `SELECT count(*) FROM tpch.tiny.nation` (built in, no dependencies) and `SELECT count(*) FROM kafka.default.events`. If only `kafka` fails, the problem is the Kafka catalog or Kafka itself.
3. For the Kafka catalog, check that `kafka.nodes` in `platform/data/trino/catalog/kafka.properties` points at `kafka.data.svc.cluster.local:9092`. If it does, follow the Kafka runbook.
4. Check git history of `platform/data/trino/` for a recent change to memory, the JVM config or catalogs, and revert it. Config files are generated into ConfigMaps with a content hash, so a fix rolls out a new Trino pod by itself.
5. Verify: both queries return rows, and the pod has no new restarts for a few minutes.
