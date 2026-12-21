# Runbook: Kafka unavailable to clients

**Symptom:** `event-producer` in `data` logs connection errors or `TimeoutException`; Trino queries on the `kafka` catalog fail. `kafka-0` may be crash-looping, stuck in `ImagePullBackOff`, or Running and Ready but unreachable.

1. Check `kafka-0`: `lastState.terminated.reason` (OOMKilled points at the heap in `KAFKA_HEAP_OPTS` vs the memory limit), or a waiting reason such as `ImagePullBackOff` (a bad tag in `platform/data/kafka/statefulset.yaml`).
2. If the pod is Ready but clients still fail, compare `KAFKA_ADVERTISED_LISTENERS` with the listener the broker actually serves (`KAFKA_LISTENERS`, port 9092). Clients bootstrap fine, then reconnect to the advertised address: a wrong port or host there breaks every client.
3. Check git history of `platform/data/kafka/` for a recent change to the image, heap, listeners or resources, and revert it.
4. After the fix syncs, a StatefulSet does not replace a pod that never became ready: delete `kafka-0` so it is recreated from the fixed template.
5. Verify: `kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic events` keeps growing, and the producer logs no errors.
