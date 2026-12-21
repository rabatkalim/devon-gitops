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
