# ADR 0002: Quality gate con umbrales y no-regresión

- **Estado:** aceptada
- **Decisión:** el modelo solo avanza si cumple recall/precision/F1/AUC mínimos, p95 de latencia máximo y no empeora más de 0.02 frente a `metrics/baseline.json`.
- **Justificación:** en detección de intrusiones un falso negativo es el error más costoso, por eso recall tiene el umbral más exigente (0.90).
- **Promoción de baseline:** manual y revisada (`python -m mlsec.gate --update-baseline` en un PR).
