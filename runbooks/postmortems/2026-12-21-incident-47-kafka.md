# Postmortem: incident #47 (kafka)

## Summary
kafka in `data` was unhealthy for 1942s. Commit f937efd ('kafka: pre-size the heap to avoid GC pauses') broke kafka: Kafka OOMKilled at startup (heap pre-touched past the 1Gi limit); producer and Trino kafka queries fail.

## Timeline (UTC)
- 2026-12-21 15:53:26 UTC  **DETECTED**: kafka: container kafka was OOMKilled 1s ago
- 2026-12-21 15:53:57 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 15:53:57 UTC  **INVESTIGATING**
- 2026-12-21 15:55:11 UTC  **FIX_PROPOSED**: revert: kafka: pre-size the heap to avoid GC pauses
- 2026-12-21 15:55:14 UTC  **AWAITING_APPROVAL**: PR #22 opened
- 2026-12-21 16:21:53 UTC  **APPLYING**: merging PR #22
- 2026-12-21 16:22:31 UTC  **VERIFYING**: ArgoCD synced 28e39171; watching for 180s
- 2026-12-21 16:25:49 UTC  **RESOLVED**: rollout complete and no symptoms for 180s. Time to resolve: 1942s

## Root cause
Commit f937efd ('kafka: pre-size the heap to avoid GC pauses') broke kafka: Kafka OOMKilled at startup (heap pre-touched past the 1Gi limit); producer and Trino kafka queries fail.

Caused by commit `f937efd`: kafka: pre-size the heap to avoid GC pauses

Evidence:
- git: f937efd kafka: pre-size the heap to avoid GC pauses
- detector signals started right after this commit was synced

## Fix
revert: kafka: pre-size the heap to avoid GC pauses (https://github.com/rabatkalim/devon-gitops/pull/22), approved by web. Extra review: two more agents checked this and agree, merged as `28e39171`. Restore the value from before the faulty commit.

Cluster actions run by Devon (as devon-actor):
- 2026-12-21 16:22:31 UTC  delete Pod/kafka-0: deleted. not Ready on an old revision of StatefulSet/kafka; a StatefulSet does not replace it by itself after a fix

**Complexity** · Complex · A change to StatefulSet requires review.

**Model confidence** · Diagnosis 0.9 · Fix 0.9

## Detection
Detectors: logs, sweep, watch. First signals: kafka: container kafka was OOMKilled 1s ago; kafka: container kafka was OOMKilled 52s ago; kafka: container kafka was OOMKilled 81s ago

## Prevention
- Review changes of class `config` carefully; this one passed review and broke kafka.
- Consider a policy or CI check that would have caught it before merge.
