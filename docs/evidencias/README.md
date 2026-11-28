# Checklist de evidencias (capturas con fecha visible)

- [ ] `git log --oneline --graph` con commits pequeños y frecuentes
- [ ] CI en verde (jobs test / train / build / gitops-update)
- [ ] CI en rojo por un gate o prueba que falla a propósito, y su corrección
- [ ] Reporte de cobertura y resultados de Bandit / pip-audit / Trivy
- [ ] MLflow: comparación de al menos 2-3 experimentos (`mlflow ui`)
- [ ] Imagen publicada en GHCR con tag `sha-xxxxxxxx`
- [ ] Argo CD: aplicación `Synced / Healthy` y un rollback con `git revert`
- [ ] Prometheus/Grafana: latencia p95, tasa de errores, predicciones por clase
- [ ] Reporte de drift (`metrics/drift.json`) y ejecución del runbook
- [ ] Logs de auditoría de `/predict` (JSON con `model_version` e `input_sha256`)
- [ ] Antes/después de una optimización (latencia, costo o recall)
