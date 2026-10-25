# Agent threshold tuning (development split only)

- Git HEAD: `a5f77f544c9b`
- Development queries: 90
- Test split used: no
- Selected thresholds: `{"delta_fused": 0.12, "delta_kw": 0.2, "tau_kw": 0.8, "tau_sem": 0.7}`
- Development P@1: 0.567; MRR: 0.629; mean latency: 862.7 ms.

| Grid | Thresholds | P@1 | MRR | Mean ms | Within budget |
|---:|---|---:|---:|---:|:---:|
| 1 | `{"delta_fused": 0.08, "delta_kw": 0.1, "tau_kw": 0.65, "tau_sem": 0.6}` | 0.533 | 0.616 | 859.9 | yes |
| 2 | `{"delta_fused": 0.12, "delta_kw": 0.2, "tau_kw": 0.8, "tau_sem": 0.7}` | 0.567 | 0.629 | 862.7 | yes |
| 3 | `{"delta_fused": 0.16, "delta_kw": 0.25, "tau_kw": 0.9, "tau_sem": 0.8}` | 0.511 | 0.596 | 1149.4 | yes |
| 4 | `{"delta_fused": 0.1, "delta_kw": 0.15, "tau_kw": 0.7, "tau_sem": 0.75}` | 0.544 | 0.620 | 789.3 | yes |
