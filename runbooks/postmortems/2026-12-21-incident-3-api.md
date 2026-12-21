# Postmortem: incident #3 (api)

## Summary
api in `demo` was unhealthy for 271s. A recent commit (ad81d46) reduced the API container memory request to 64Mi and limit to 96Mi, which was below the observed peak usage (~120Mi). This caused OOMKilled crashes and subsequent readiness‑probe failures.

## Timeline (UTC)
- 2026-12-21 09:13:34 UTC  **DETECTED**: api: container api OOMKilled
- 2026-12-21 09:14:05 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 09:14:05 UTC  **INVESTIGATING**
- 2026-12-21 09:14:12 UTC  **FIX_PROPOSED**: api: increase memory request to prevent OOMKilled
- 2026-12-21 09:14:17 UTC  **AWAITING_APPROVAL**: PR #5 opened
- 2026-12-21 09:14:27 UTC  **APPLYING**: merging PR #5
- 2026-12-21 09:14:50 UTC  **VERIFYING**: ArgoCD synced 4c3867a4; watching for 180s
- 2026-12-21 09:18:06 UTC  **RESOLVED**: rollout complete and no symptoms for 180s. Time to resolve: 271s

## Root cause
A recent commit (ad81d46) reduced the API container memory request to 64Mi and limit to 96Mi, which was below the observed peak usage (~120Mi). This caused OOMKilled crashes and subsequent readiness‑probe failures.

Caused by commit `ad81d46`: Reduced API container memory request to 64Mi and limit to 96Mi

Evidence:
- Commit ad81d46 changed resources to requests 64Mi, limits 96Mi
- Peak memory usage in last hour: 119631872 bytes (~114Mi)
- Detector signals: OOMKilled, CrashLoopBackOff, readiness probe failures

## Fix
api: increase memory request to prevent OOMKilled (https://github.com/rabatkalim/devon-gitops/pull/5), approved by hilloha, merged as `4c3867a4`. Restore and increase the API container memory request to 256Mi (limit remains 512Mi) to stay above observed peak usage and avoid OOM kills.

## Detection
Detectors: sweep, watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.35:8080/healthz": dial tcp 10.244.0.35:8080: connect: connection refused; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-bt7vv_demo(4bfec6e0-5474-4fba-bf0a-6ea643a6c4b7)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
