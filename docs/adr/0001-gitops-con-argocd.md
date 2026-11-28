# ADR 0001: Despliegue GitOps (pull-based) con Argo CD

- **Estado:** aceptada
- **Contexto:** el modelo debe desplegarse de forma auditable y reversible.
- **Decisión:** el CI publica la imagen y modifica `deploy/k8s/kustomization.yaml`; Argo CD sincroniza el clúster desde Git (pull).
- **Alternativas:** `kubectl apply` desde CI (credenciales del clúster en el CI, menos auditable); Flux (equivalente, menor UI).
- **Consecuencias:** cada despliegue es un commit; rollback = `git revert`; `selfHeal` corrige cambios manuales.
