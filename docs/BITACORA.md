# Bitácora de trabajo

> Registra aquí cada sesión: qué hiciste, qué falló, qué decidiste y por qué. Es evidencia de autenticidad
> y alimenta el documento de operación y el portfolio. Acompaña cada entrada con commits y capturas
> (`docs/evidencias/`).

| Fecha | Actividad | Problema / hallazgo | Decisión | Evidencia |
|---|---|---|---|---|
| 2026-11-21 | Estructura del repo, datos sintéticos, entrenamiento, gate, drift | Primer dataset era demasiado fácil (recall 0.994) | Añadir ataques "low and slow" y tráfico legítimo atípico para métricas realistas (recall 0.937) | `metrics/baseline.json`, commit inicial |
| _(completa)_ | Primer run de CI en GitHub Actions | | | captura del workflow |
| _(completa)_ | Gate fallando a propósito (p. ej. `min_recall: 0.99`) | | | captura roja + corrección |
| _(completa)_ | Despliegue con Argo CD en kind/minikube | | | captura de sincronización |
| _(completa)_ | Incidente de drift simulado (`make drift-demo`) | | | `metrics/drift.json`, captura |
| 2026-11-28 | Segundo despliegue para demostrar rollback | | Cambio de bitácora | git log |
