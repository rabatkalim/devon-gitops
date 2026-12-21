# devon-gitops

Desired state for the devon demo cluster. ArgoCD syncs `apps/` into the cluster.

- Humans and the chaos harness commit here.
- The devon agent **only opens pull requests**; a human approves them in Telegram.
- `runbooks/` holds runbooks and postmortems the agent searches during investigations.

## Layout

| Path | Argo CD app | What |
|---|---|---|
| `argocd/root.yaml` | `root` | App of apps: manages every Application in `argocd/apps/`. |
| `apps/` | `devon-apps` | Demo workloads, namespace `demo`. |
| Helm `kube-prometheus-stack` 96.9.1 | `monitoring` | Prometheus Operator, Prometheus, Alertmanager, Grafana, kube-state-metrics, node-exporter, namespace `monitoring`. |
| `platform/data/` | `data-platform` | Kafka 4.4.0, an event producer and Trino 484, namespace `data`. |
| `chaos/` | | Chaos scenarios for `platform/data/`. |

Bootstrap a new cluster once: install Argo CD, then `kubectl apply -n argocd -f argocd/root.yaml`.

## Prometheus

- Prometheus picks up every PodMonitor, ServiceMonitor and PrometheusRule in the cluster, including
  `apps/monitoring` (the demo app metrics and the `DemoHighErrorRate` / `DemoMemoryNearLimit` alerts).
  kube-state-metrics and kubelet/cAdvisor supply `container_memory_working_set_bytes`,
  `kube_pod_container_resource_limits` and `kubelet_volume_stats_used_bytes`, which the alerts and runbooks use.
- **Disk:** at most 1 GB or 2 days of data (`retentionSize` / `retention`).
- minikube's etcd, controller-manager, scheduler and kube-proxy aren't scraped: minikube doesn't expose them.
- **Access:** `kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090` for Prometheus,
  `svc/monitoring-grafana 3000:80` for Grafana. Grafana user `admin`, password:
  `kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d`

## Kafka and Trino

- **Kafka:** one broker in KRaft mode (no ZooKeeper), `kafka.data.svc.cluster.local:9092`. Retention: 256 MB
  per partition or 24 hours. `event-producer` writes one JSON event per second to the `events` topic.
- **Trino:** one node (coordinator and worker), `trino.data.svc.cluster.local:8080`, with two catalogs:
  `tpch` (built-in sample data) and `kafka` (the `events` topic). Try:
  `kubectl -n data exec deploy/trino -- trino --execute "SELECT json_extract_scalar(_message, '$.action'), count(*) FROM kafka.default.events GROUP BY 1"`
- **UI:** `kubectl -n data port-forward svc/trino 8081:8080`, then http://localhost:8081 (any user name).
- **Runbooks:** `runbooks/kafka-unavailable.md`, `runbooks/trino-query-failures.md`.

## Chaos

`chaos/data-chaos.sh` breaks Kafka and Trino the way the chaos harness breaks `apps/`: one routine-looking
commit to `main`, synced by Argo CD, to be found and fixed through git. `chaos/data-chaos.sh list` shows
each scenario and what it breaks. Every scenario is a dry run (shows the change and undoes it) unless
`--yes` is given. Two runtime scenarios delete a pod instead, for recovery without a fix.
