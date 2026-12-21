# Postmortem: incident #32 (api)

## Summary
api in `demo` was unhealthy for 891s. The API deployment was OOMKilled because a recent commit lowered the container memory request to 64Mi and limit to 96Mi, below the observed peak usage (~120Mi).

## Timeline (UTC)
- 2026-12-21 14:56:45 UTC  **DETECTED**: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.144:8080/healthz": dial tcp 10.244.0.144:8080: connect: connection refused
- 2026-12-21 14:57:15 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 14:57:15 UTC  **INVESTIGATING**
- 2026-12-21 14:58:32 UTC  **FIX_PROPOSED**: api: restore memory resources to baseline
- 2026-12-21 14:58:35 UTC  **AWAITING_APPROVAL**: PR #18 opened
- 2026-12-21 15:10:06 UTC  **APPLYING**: merging PR #18
- 2026-12-21 15:10:20 UTC  **VERIFYING**: ArgoCD synced f2fb766d; watching for 60s
- 2026-12-21 15:11:36 UTC  **RESOLVED**: rollout complete and no symptoms for 60s. Time to resolve: 891s

## Root cause
The API deployment was OOMKilled because a recent commit lowered the container memory request to 64Mi and limit to 96Mi, below the observed peak usage (~120Mi).

Caused by commit `ae93b30`: tighten memory to free node capacity (set request 64Mi, limit 96Mi)

Evidence:
- OOMKilled container api
- peak memory 120Mi > limit 96Mi
- commit ae93b30 changed requests to 64Mi, limits to 96Mi

## Fix
api: restore memory resources to baseline (https://github.com/rabatkalim/devon-gitops/pull/18), approved by web, merged as `f2fb766d`. Increase the API container memory request to 128Mi and limit to 512Mi to match baseline and prevent OOMKilled.

**Complexity** · Simple · One Deployment. Kubernetes signals match the memory settings change. Git confirms an exact rollback.

**Model confidence** · Diagnosis 0.95 · Fix 0.93

## Detection
Detectors: sweep, watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.144:8080/healthz": dial tcp 10.244.0.144:8080: connect: connection refused; api: container api was OOMKilled 0s ago; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-ds8lb_demo(0ad58c35-73f5-4155-bb88-c8bcbbb0309e)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
