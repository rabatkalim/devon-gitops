# devon-gitops

Desired state for the devon demo cluster. ArgoCD syncs `apps/` into the cluster.

## Layout

| Path | Argo CD app | What |
|---|---|---|
| `argocd/root.yaml` | `root` | App of apps: manages every Application in `argocd/apps/`. |
| `apps/` | `devon-apps` | Demo workloads, namespace `demo`. |
| Helm `eck-operator` 3.6.0 | `eck-operator` | Elastic operator, namespace `elastic-system`. |
| `platform/elastic/` | `elastic` | Elasticsearch, Kibana, Filebeat, knowledge indexer, anomaly detector, namespace `elastic`. |

Bootstrap a new cluster once: install Argo CD, then `kubectl apply -n argocd -f argocd/root.yaml`.
Argo CD's `argocd-cm` excludes the `monitoring.coreos.com` group (PodMonitor, PrometheusRule)
until the Prometheus Operator is installed; that setting lives in the cluster, not here.

## Elasticsearch

Everything here runs on Elastic's free Basic license.

- **Logs:** Filebeat ships every container's logs into `filebeat-*`.
- **Knowledge base:** the `knowledge-indexer` CronJob indexes `runbooks/` and `runbooks/postmortems/`
  from GitHub `main` into the `devon-knowledge` index every 10 minutes. Fields: `doc_type`, `title`,
  `app`, `signals` (e.g. `OOMKilled`), `symptom`, `root_cause`, `resolution`, `url`.
- **Anomaly detection:** our own detector, not Elastic ML (which needs a paid license). The
  `anomaly-detector` CronJob runs every 5 minutes: per container, it counts log lines and error lines
  in 5-minute buckets over 24h and scores the newest bucket with a robust z-score (median and median
  absolute deviation). It flags `error_spike`, `log_spike` and `silence`, and writes each anomaly to
  `devon-anomalies` with sample log lines, failure `signals`, and the best-matching runbooks and
  postmortems from `devon-knowledge` in `knowledge`. A container needs 1h of history before it is judged.
  Thresholds are env vars in `platform/elastic/jobs.yaml`; the model is documented in
  `platform/elastic/jobs/detect_anomalies.py`.
- **Disk budget: 1 GB in total.** minikube's hostPath volume doesn't enforce the PVC size, so the
  `storage-guard` CronJob does: every 5 minutes it deletes the oldest container-log indices until
  everything Elasticsearch stores fits in `DISK_BUDGET_MB`. Its ILM policy rolls logs over every 100 MB
  and deletes them after 2 days regardless. Filebeat skips the Elastic stack's own logs.
- **Run a job now:** `kubectl -n elastic create job --from=cronjob/<knowledge-indexer|anomaly-detector|storage-guard> manual-run`
- **Kibana:** the detector creates data views `devon anomalies`, `devon knowledge base` and
  `container logs`, so all three are in Discover.
- **Access:** `kubectl -n elastic port-forward svc/devon-kb-http 5601` for Kibana,
  `svc/devon-es-http 9200` for the API. User `elastic`, password:
  `kubectl -n elastic get secret devon-es-elastic-user -o jsonpath='{.data.elastic}' | base64 -d`

- Humans and the chaos harness commit here.
- The devon agent **only opens pull requests**; a human approves them in Telegram.
- `runbooks/` holds runbooks and postmortems the agent searches during investigations.
