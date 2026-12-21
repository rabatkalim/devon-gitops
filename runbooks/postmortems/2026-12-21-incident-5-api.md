# Postmortem: incident #5 (api)

## Summary
api in `demo` was unhealthy for 327s. The recent commit ea802c7 reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~122Mi), causing OOMKilled and subsequent CrashLoopBackOff and readiness probe failures.

## Timeline (UTC)
- 2026-12-21 12:02:18 UTC  **DETECTED**: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.30:8080/healthz": dial tcp 10.244.0.30:8080: connect: connection refused
- 2026-12-21 12:02:48 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 12:02:48 UTC  **INVESTIGATING**
- 2026-12-21 12:05:27 UTC  **FIX_PROPOSED**: Increase API memory resources to prevent OOM
- 2026-12-21 12:05:31 UTC  **AWAITING_APPROVAL**: PR #10 opened
- 2026-12-21 12:05:58 UTC  **APPLYING**: merging PR #10
- 2026-12-21 12:06:18 UTC  **VERIFYING**: ArgoCD synced 8cb269cb; watching for 60s
- 2026-12-21 12:07:45 UTC  **RESOLVED**: rollout complete and no symptoms for 60s. Time to resolve: 327s

## Root cause
The recent commit ea802c7 reduced the API container memory request to 64Mi and limit to 96Mi, which is below the observed peak usage (~122Mi), causing OOMKilled and subsequent CrashLoopBackOff and readiness probe failures.

Caused by commit `ea802c7`: tighten memory to free node capacity – lowered requests to 64Mi and limits to 96Mi

Evidence:
- Pod api-7b5797cc4-t4njs status CrashLoopBackOff with OOMKilled (restartCount=1)
- Peak memory in last hour for container api: 122236928 bytes (~116Mi)
- Commit ea802c7 diff shows resources.requests memory changed from 128Mi to 64Mi and limits from 512Mi to 96Mi

## Fix
Increase API memory resources to prevent OOM (https://github.com/rabatkalim/devon-gitops/pull/10), approved by ranigiterman, merged as `8cb269cb`. Raise API container memory request to 128Mi and limit to 256Mi, restoring sufficient resources for peak usage and fixing CrashLoopBackOff.

**Complexity** · Moderate · A previous attempt needed correction.

**Model confidence** · Diagnosis 0.93 · Fix 0.85

## Detection
Detectors: sweep, watch. First signals: api: Unhealthy: Readiness probe failed: Get "http://10.244.0.30:8080/healthz": dial tcp 10.244.0.30:8080: connect: connection refused; api: container api was OOMKilled 0s ago; api: BackOff: Back-off restarting failed container api in pod api-7b5797cc4-t4njs_demo(1592afae-cef6-4f17-8c36-171eb042ba69)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
