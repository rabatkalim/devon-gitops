# Postmortem: incident #15 (api)

## Summary
api in `demo` was unhealthy for 280s. A recent commit reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~119Mi). This caused OOMKilled restarts and readiness‑probe failures.

## Timeline (UTC)
- 2026-12-21 15:31:13 UTC  **DETECTED**: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.27:8080/healthz": dial tcp 10.244.0.27:8080: connect: connection refused
- 2026-12-21 15:31:44 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 15:31:44 UTC  **INVESTIGATING**
- 2026-12-21 15:31:52 UTC  **FIX_PROPOSED**: api: restore memory resources to baseline
- 2026-12-21 15:31:57 UTC  **AWAITING_APPROVAL**: PR #20 opened
- 2026-12-21 15:31:59 UTC  **APPLYING**: merging PR #20
- 2026-12-21 15:32:37 UTC  **VERIFYING**: ArgoCD synced 0d829530; watching for 180s
- 2026-12-21 15:35:53 UTC  **RESOLVED**: rollout complete and no symptoms for 180s. Time to resolve: 280s

## Root cause
A recent commit reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~119Mi). This caused OOMKilled restarts and readiness‑probe failures.

Caused by commit `ac583d6`: tighten memory to free node capacity – reduced requests to 64Mi and limits to 96Mi

Evidence:
- OOMKilled on pod api-7b5797cc4-7dxwc (restartCount=1)
- Readiness probe failed: connection refused (port 8080)
- Peak memory usage in last hour: 124866560 bytes (~119Mi)
- Commit ac583d6 changed resources.requests.memory from 128Mi to 64Mi and limits.memory from 512Mi to 96Mi
- Past incident #3 had identical cause (memory reduction) and was fixed by restoring memory

## Fix
api: restore memory resources to baseline (https://github.com/rabatkalim/devon-gitops/pull/20), approved by scenario-test, merged as `0d829530`. Increase the API container memory request to 128Mi and limit to 512Mi, matching the previously working configuration.

**Complexity** · Simple · One Deployment. Kubernetes signals match the memory settings change. Git confirms an exact rollback.

**Model confidence** · Diagnosis 0.92 · Fix 0.9

## Detection
Detectors: watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.27:8080/healthz": dial tcp 10.244.0.27:8080: connect: connection refused; api: container api was OOMKilled 1s ago; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-7dxwc_demo(67278ab6-189a-4533-bf60-fce3ea0b635c)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
