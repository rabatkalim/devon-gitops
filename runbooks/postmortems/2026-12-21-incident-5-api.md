# Postmortem: incident #5 (api)

## Summary
api in `demo` was unhealthy for 428s. The recent commit ad81d46 reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~114Mi). This caused OOMKilled, leading to CrashLoopBackOff and readiness probe failures.

## Timeline (UTC)
- 2026-12-21 09:03:47 UTC  **DETECTED**: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.25:8080/healthz": dial tcp 10.244.0.25:8080: connect: connection refused
- 2026-12-21 09:04:17 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 09:04:17 UTC  **INVESTIGATING**
- 2026-12-21 09:04:28 UTC  **FIX_PROPOSED**: api: restore memory resources to prevent OOMKilled
- 2026-12-21 09:04:32 UTC  **AWAITING_APPROVAL**: PR #2 opened
- 2026-12-21 09:07:11 UTC  **APPLYING**: merging PR #2
- 2026-12-21 09:07:40 UTC  **VERIFYING**: ArgoCD synced 591d661d; watching for 180s
- 2026-12-21 09:10:56 UTC  **RESOLVED**: rollout complete and no symptoms for 180s. Time to resolve: 428s

## Root cause
The recent commit ad81d46 reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~114Mi). This caused OOMKilled, leading to CrashLoopBackOff and readiness probe failures.

Caused by commit `ad81d46`: tightened memory requests to 64Mi and limits to 96Mi in apps/api/deployment.yaml

Evidence:
- OOMKilled event on pod api-7b5797cc4-286gn (container api)
- Readiness probe failed: connection refused
- Peak memory usage in last hour: 119148544 bytes (~114Mi)
- Commit ad81d46 changed resources.requests.memory from 128Mi to 64Mi and limits.memory from 512Mi to 96Mi

## Fix
api: restore memory resources to prevent OOMKilled (https://github.com/rabatkalim/devon-gitops/pull/2), approved by ranigiterman, merged as `591d661d`. Revert the memory request and limit changes introduced in commit ad81d46. Set requests to 128Mi and limits to 512Mi, which matches the previous safe configuration and provides enough headroom for observed usage.

## Detection
Detectors: sweep, watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.25:8080/healthz": dial tcp 10.244.0.25:8080: connect: connection refused; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-286gn_demo(b955895a-21a8-432d-8600-f2b5355c49ab); api: container api was OOMKilled 1s ago

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
