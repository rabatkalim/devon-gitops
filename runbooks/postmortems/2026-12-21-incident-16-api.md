# Postmortem: incident #16 (api)

## Summary
api in `demo` was unhealthy for 451s. A recent commit reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~119Mi), causing OOMKilled restarts and readiness‑probe failures.

## Timeline (UTC)
- 2026-12-21 15:54:08 UTC  **DETECTED**: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.32:8080/healthz": dial tcp 10.244.0.32:8080: connect: connection refused
- 2026-12-21 15:54:39 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 15:54:39 UTC  **INVESTIGATING**
- 2026-12-21 15:54:46 UTC  **FIX_PROPOSED**: api: restore memory resources to baseline
- 2026-12-21 15:54:50 UTC  **AWAITING_APPROVAL**: PR #21 opened
- 2026-12-21 15:57:09 UTC  **APPLYING**: merging PR #21
- 2026-12-21 15:58:24 UTC  **VERIFYING**: ArgoCD synced f65f14e6; watching for 180s
- 2026-12-21 16:01:40 UTC  **RESOLVED**: rollout complete and no symptoms for 180s. Time to resolve: 451s

## Root cause
A recent commit reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~119Mi), causing OOMKilled restarts and readiness‑probe failures.

Caused by commit `b9ccdfd`: api: tighten memory to free node capacity – lowered resources.requests.memory to 64Mi and resources.limits.memory to 96Mi

Evidence:
- OOMKilled event on pod api-7b5797cc4-7ww96
- Readiness probe failed with connection refused
- Peak memory usage 124874752 bytes (~119Mi) exceeds current limit 96Mi
- Commit b9ccdfd tightened memory (requests 64Mi, limits 96Mi)

## Fix
api: restore memory resources to baseline (https://github.com/rabatkalim/devon-gitops/pull/21), approved by web, merged as `f65f14e6`. Revert the API deployment memory requests and limits to the previous safe values (128Mi request, 512Mi limit) to prevent OOMKilled restarts.

**Complexity** · Simple · One Deployment. Kubernetes signals match the memory settings change. Git confirms an exact rollback.

**Model confidence** · Diagnosis 0.92 · Fix 0.95

## Detection
Detectors: sweep, watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.32:8080/healthz": dial tcp 10.244.0.32:8080: connect: connection refused; api: container api was OOMKilled 0s ago; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-7ww96_demo(1e264765-b309-4791-b0f7-aad44613cfe4)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
