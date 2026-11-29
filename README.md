# ml-cybersec-pipeline

![CI-CD](https://github.com/gaboverriding/ml-cybersec-pipeline/actions/workflows/ci.yml/badge.svg)

Pipeline **MLOps + GitOps** de extremo a extremo para un detector de intrusiones de red:
datos → validación → entrenamiento → quality gate → imagen de contenedor → despliegue GitOps → monitoreo, detección de drift y auditoría.

## Arquitectura

```
PR / push ─► GitHub Actions
              ├─ test:   ruff · bandit · pip-audit · pytest (cobertura mínima 70 %)
              ├─ train:  validación de datos → entrenamiento → MLflow → QUALITY GATE
              ├─ build:  imagen → escaneo Trivy (CRITICAL) → publicación en GHCR
              └─ gitops: commit del nuevo tag en deploy/k8s/kustomization.yaml
                                  │
                       Argo CD (pull, sincronización automática)
                                  ▼
                 Kubernetes: Deployment · Service · HPA
                                  ▼
                       API FastAPI ─┬─ /metrics ─► Prometheus (reglas de alerta)
                                    └─ log de auditoría en JSON

 drift-monitor (semanal): PSI + KS ─► metrics/drift.json
```

## Requisitos

- Python 3.12 (la versión que usa el CI) y `make`.
- Para el despliegue local: `kubectl`, `kind` y podman o Docker.

## Inicio rápido (local)

```bash
git clone https://github.com/gaboverriding/ml-cybersec-pipeline.git
cd ml-cybersec-pipeline

python3.12 -m venv .venv
source .venv/bin/activate        # repetir en cada terminal nueva
make install                     # dependencias de desarrollo
make pipeline                    # lint + pruebas + entrenamiento + quality gate (igual que el CI)
```

Otros comandos útiles:

| Comando | Qué hace |
|---|---|
| `make test` | Pruebas con reporte de cobertura |
| `make train` / `make gate` | Entrena el modelo / valida las métricas contra los umbrales |
| `make security` | bandit y pip-audit |
| `make drift-demo` | Simula un cambio en el tráfico y detecta el drift. Termina en `ALERT` (código de salida 1), lo cual es lo esperado |
| `make serve` | API en http://localhost:8000/docs |
| `make docker` | Construye la imagen local (`docker build` o `podman build`) |

Ver los experimentos en MLflow:

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
```

Ejemplo de inferencia:

```bash
curl -X POST localhost:8000/predict -H 'content-type: application/json' -d '{
  "duration":0.2,"src_bytes":150,"dst_bytes":30,"packets_per_s":90,"syn_flag_ratio":0.9,
  "unique_dst_ports":2,"failed_logins":0,"payload_entropy":4.5,"conn_rate":20}'
```

## API

| Endpoint | Uso |
|---|---|
| `POST /predict` | Clasifica un flujo de red (`label` 1 = ataque) y devuelve puntaje y versión del modelo |
| `GET /health` | Sonda de vida |
| `GET /ready` | Sonda de preparación: responde solo si el modelo está cargado |
| `GET /metrics` | Métricas Prometheus |

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `src/mlsec/` | `data` (generación y validación), `train`, `gate`, `drift`, `serve` (API) y `tracking` (MLflow) |
| `tests/` | 16 pruebas: datos, modelo, gate, drift y API |
| `.github/workflows/` | `ci.yml` (CI/CD) y `drift-monitor.yml` (revisión semanal de drift) |
| `deploy/k8s/` | Manifiestos Kubernetes con Kustomize: Deployment, Service, HPA |
| `deploy/argocd/` | `Application` de Argo CD |
| `monitoring/` | Reglas de alerta de Prometheus |
| `docs/` | Bitácora de trabajo, decisiones de arquitectura (`adr/`) y checklist de evidencias |
| `params.yaml`, `dvc.yaml` | Hiperparámetros, umbrales del gate y etapas reproducibles |
| `Dockerfile` | Imagen de servicio (nombre estándar que entienden Docker y podman) |

## Pipeline de CI/CD

| Job | Qué hace |
|---|---|
| **Lint, seguridad y pruebas** | ruff, bandit (análisis estático), pip-audit (dependencias) y pytest con cobertura mínima del 70 % |
| **Entrenar y validar** | Valida los datos, entrena, registra el run en MLflow, aplica el quality gate y guarda los artefactos |
| **Construir, escanear y publicar** | Construye la imagen, la escanea con Trivy (falla ante vulnerabilidades críticas) y la publica en GHCR solo desde `main` |
| **GitOps** | Cambia el `newTag` en `kustomization.yaml` y hace commit con `[skip ci]`; Argo CD aplica el cambio |

La imagen se publica como `ghcr.io/gaboverriding/ml-cybersec-pipeline:sha-xxxxxxxx`. Para que el clúster pueda descargarla, el paquete debe tener visibilidad pública.

## Despliegue local con kind y Argo CD

```bash
export KIND_EXPERIMENTAL_PROVIDER=podman     # solo si usas podman
kind create cluster --name mlsec

kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server --timeout=300s

kubectl apply -f deploy/argocd/application.yaml
kubectl get applications -n argocd           # intrusion-api en Synced
kubectl get pods -n mlsec
```

Acceso a la API y a la interfaz de Argo CD (cada `port-forward` en su propia terminal):

```bash
kubectl -n mlsec port-forward svc/intrusion-api 8000:80
kubectl port-forward svc/argocd-server -n argocd 8080:443       # https://localhost:8080, usuario admin
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d; echo
```

Con podman rootless, kind requiere delegar controladores de cgroup v2 al usuario: ver la [guía de kind para rootless](https://kind.sigs.k8s.io/docs/user/rootless/).

Cada merge a `main` actualiza el tag de la imagen en Git y Argo CD sincroniza el clúster solo. Un **rollback** consiste en revertir el commit de despliegue (`git revert`, conservando `[skip ci]` en el mensaje) y subirlo.

## Decisiones técnicas clave

| Decisión | Justificación |
|---|---|
| Gradient boosting (scikit-learn) | Datos tabulares, sin GPU, latencia p95 de 1 a 4 ms según el equipo |
| Datos sintéticos reproducibles | CI determinista y sin descargas; incluyen ataques sigilosos y ráfagas legítimas para que las métricas sean realistas. Sustituibles por CIC-IDS2017 o UNSW-NB15 en `data.py` |
| Quality gate con recall prioritario | Un ataque no detectado es el error más caro; además bloquea regresiones frente a `metrics/baseline.json` |
| MLflow con SQLite | MLflow 3 dejó el almacenamiento en carpeta en modo mantenimiento; SQLite habilita el Model Registry |
| Argo CD (despliegue pull) | El CI no necesita credenciales del clúster; cada despliegue es un commit auditable y reversible |
| Trivy fijada por hash de commit | Sus etiquetas se migraron tras un incidente de cadena de suministro; un hash no puede reescribirse |
| Imagen no root con sistema de archivos de solo lectura | Reduce la superficie de ataque del contenedor |

El detalle de las decisiones está en `docs/adr/`.

## Monitoreo y auditoría

- **Métricas** en `/metrics`: `mlsec_requests_total`, `mlsec_predictions_total`, `mlsec_predict_latency_seconds` y `mlsec_model_info`.
- **Alertas** definidas en `monitoring/alerts.yml`: tasa de errores superior al 1 %, latencia p95 superior a 50 ms, proporción anómala de ataques y ausencia de tráfico.
- **Drift:** PSI y prueba KS por característica contra una muestra de referencia, con umbrales de 0.10 (aviso) y 0.25 (alerta).
- **Auditoría:** cada predicción registra versión del modelo, hash SHA-256 de la entrada (no los datos crudos), puntaje y latencia. Cada modelo enlaza commit, hash del dataset y run de MLflow.

## Resultados de referencia

| Métrica | Resultado | Umbral del gate |
|---|---|---|
| Recall | 0.937 | ≥ 0.90 |
| Precisión | 0.983 | ≥ 0.85 |
| F1 | 0.960 | ≥ 0.88 |
| ROC-AUC | 0.969 | ≥ 0.95 |
| Latencia p95 | 1 a 4 ms según el equipo | ≤ 50 ms |

Medidos sobre 5 000 flujos de prueba. Los resultados se reprodujeron en dos equipos distintos.

## Limitaciones y trabajo futuro

- Los datos son sintéticos: validar con un dataset real de intrusiones.
- Las reglas de alerta están definidas como código; falta desplegar Prometheus y Grafana en el clúster.
- DVC está declarado sin almacenamiento remoto; la trazabilidad de datos se apoya en la semilla y el hash del dataset.
- Medir el recall en producción requiere etiquetado diferido de una muestra de tráfico.
- Mejoras de entrega: despliegue canario y fijar por hash todas las acciones del CI.
