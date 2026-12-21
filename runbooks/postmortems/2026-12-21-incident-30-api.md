# Postmortem: incident #30 (api)

## Summary
api in `demo` was unhealthy for 1076s. A recent commit (3512483) reduced the API container’s memory request to 64Mi and limit to 96Mi, below the observed peak usage (~120Mi). The container was OOMKilled, causing a CrashLoopBackOff and readiness probe failures.

## Timeline (UTC)
- 2026-12-21 14:30:01 UTC  **DETECTED**: api: container api OOMKilled
- 2026-12-21 14:30:31 UTC  **TRIAGED**: still failing after 30s
- 2026-12-21 14:30:31 UTC  **INVESTIGATING**
- 2026-12-21 14:31:52 UTC  **FIX_PROPOSED**: api: restore memory resources to baseline
- 2026-12-21 14:31:55 UTC  **AWAITING_APPROVAL**: PR #17 opened
- 2026-12-21 14:46:32 UTC  **APPLYING**: merging PR #17
- 2026-12-21 14:46:41 UTC  **VERIFYING**: ArgoCD synced b7ce88f2; watching for 60s
- 2026-12-21 14:47:58 UTC  **RESOLVED**: rollout complete and no symptoms for 60s. Time to resolve: 1076s

## Root cause
A recent commit (3512483) reduced the API container’s memory request to 64Mi and limit to 96Mi, below the observed peak usage (~120Mi). The container was OOMKilled, causing a CrashLoopBackOff and readiness probe failures.

Caused by commit `3512483`: tightened memory to 64Mi request / 96Mi limit

Evidence:
- Peak memory usage 120Mi > limit 96Mi
- Commit 3512483 lowered requests/limits from 128Mi/512Mi to 64Mi/96Mi
- ArgoCD synced revision 3512483f and health Degraded
- Previous crash logs show OOMKilled

## Fix
api: restore memory resources to baseline (https://github.com/rabatkalim/devon-gitops/pull/17), approved by web, merged as `b7ce88f2`. Revert the memory requests and limits to the values that prevented OOM in the previous stable release.

**Complexity** · Simple · One Deployment. Kubernetes signals match the memory settings change. Git confirms an exact rollback.

**Model confidence** · Diagnosis 0.93 · Fix 0.9

## Detection
Detectors: alert, sweep, watch. First signals: api: container api OOMKilled; api: rollout stuck (ProgressDeadlineExceeded)

## Prevention
- Review changes of class `resources` carefully; this one passed review and broke api.
- Consider a policy or CI check that would have caught it before merge.
