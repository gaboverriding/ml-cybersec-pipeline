# ADR 0003: PSI + KS para drift sin etiquetas

- **Estado:** aceptada
- **Decisión:** PSI (warn ≥ 0.10, alert ≥ 0.25) y KS por feature entre `data/reference.csv` y el tráfico reciente.
- **Justificación:** en producción las etiquetas llegan tarde; el drift de entrada es un indicador adelantado de degradación.
- **Acción ante alert:** runbook de reentrenamiento (reentrenar → gate → PR → despliegue GitOps).
