# Agent evaluation — test

- Git HEAD: `a5f77f544c9bb8cc03a626421b8e27e757b17567` (worktree dirty: True)
- CPU: Intel64 Family 6 Model 154 Stepping 4, GenuineIntel; RAM: 7.68 GB
- Python: 3.13.5; packages: `{"chromadb": "1.5.9", "fastapi": "0.141.1", "numpy": "2.5.2", "sentence-transformers": "6.0.0", "torch": "2.13.0"}`
- Queries: 60; corpus files: 300; measured warm runs/query/system: 1; run date: 2026-10-25T08:07:30.021402+00:00
- Corpus is synthetic and AI-assisted. The test split is held out and must not be used for threshold tuning.

## Overall metrics

| System | P@1 | P@3 | Recall@3 | MRR | nDCG@5 | Mean ms | P50 ms | P95 ms | Tool calls | Step-1 stop % | Rerank % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| keyword | 0.317 | 0.217 | 0.158 | 0.344 | 0.302 | 12.9 | 7.5 | 49.1 | 1.00 | 0.0 | 0.0 |
| semantic | 0.250 | 0.189 | 0.090 | 0.284 | 0.234 | 84.0 | 44.3 | 324.0 | 1.00 | 0.0 | 0.0 |
| hybrid | 0.317 | 0.222 | 0.190 | 0.369 | 0.330 | 126.5 | 57.1 | 429.0 | 2.00 | 0.0 | 0.0 |
| router | 0.317 | 0.222 | 0.190 | 0.369 | 0.330 | 109.1 | 54.6 | 448.0 | 1.63 | 0.0 | 0.0 |
| hybrid_rerank | 0.350 | 0.256 | 0.319 | 0.454 | 0.398 | 1905.1 | 671.5 | 5972.1 | 2.00 | 0.0 | 100.0 |
| agent_no_rerank | 0.617 | 0.406 | 0.393 | 0.654 | 0.601 | 435.8 | 435.7 | 840.5 | 2.63 | 38.3 | 0.0 |
| agent | 0.533 | 0.389 | 0.423 | 0.614 | 0.575 | 767.3 | 764.7 | 2833.7 | 2.63 | 38.3 | 55.0 |

## Per-category metrics

### keyword

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.750 | 0.854 | 0.602 | 7.5 |
| conceptual | 12 | 0.000 | 0.000 | 0.000 | 17.5 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 12.2 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 16.2 |
| metadata_only | 6 | 0.000 | 0.000 | 0.000 | 7.4 |
| metadata_text | 12 | 0.000 | 0.000 | 0.000 | 11.5 |
| short_keyword | 8 | 0.625 | 0.729 | 0.665 | 15.5 |

### semantic

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.875 | 0.917 | 0.751 | 42.5 |
| conceptual | 12 | 0.000 | 0.021 | 0.021 | 128.1 |
| exact_filename | 8 | 0.250 | 0.250 | 0.250 | 60.9 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 101.9 |
| metadata_only | 6 | 0.000 | 0.000 | 0.000 | 44.4 |
| metadata_text | 12 | 0.083 | 0.158 | 0.153 | 81.9 |
| short_keyword | 8 | 0.625 | 0.698 | 0.494 | 101.9 |

### hybrid

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.625 | 0.771 | 0.552 | 95.1 |
| conceptual | 12 | 0.000 | 0.021 | 0.021 | 175.9 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 116.6 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 125.6 |
| metadata_only | 6 | 0.000 | 0.000 | 0.000 | 60.6 |
| metadata_text | 12 | 0.083 | 0.158 | 0.153 | 116.7 |
| short_keyword | 8 | 0.625 | 0.729 | 0.662 | 158.8 |

### router

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.625 | 0.771 | 0.552 | 121.5 |
| conceptual | 12 | 0.000 | 0.021 | 0.021 | 192.8 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 32.1 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 117.6 |
| metadata_only | 6 | 0.000 | 0.000 | 0.000 | 69.3 |
| metadata_text | 12 | 0.083 | 0.158 | 0.153 | 130.1 |
| short_keyword | 8 | 0.625 | 0.729 | 0.665 | 39.8 |

### hybrid_rerank

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.500 | 0.688 | 0.551 | 1708.9 |
| conceptual | 12 | 0.000 | 0.125 | 0.125 | 1610.8 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 3045.3 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 1028.0 |
| metadata_only | 6 | 0.000 | 0.083 | 0.036 | 1389.3 |
| metadata_text | 12 | 0.583 | 0.625 | 0.559 | 1368.3 |
| short_keyword | 8 | 0.250 | 0.529 | 0.381 | 3252.8 |

### agent_no_rerank

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.875 | 0.917 | 0.748 | 492.8 |
| conceptual | 12 | 0.000 | 0.021 | 0.021 | 922.4 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 46.7 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 247.4 |
| metadata_only | 6 | 1.000 | 1.000 | 0.976 | 53.1 |
| metadata_text | 12 | 0.917 | 0.958 | 0.958 | 245.5 |
| short_keyword | 8 | 0.625 | 0.771 | 0.557 | 751.8 |

### agent

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 8 | 0.500 | 0.688 | 0.540 | 916.3 |
| conceptual | 12 | 0.000 | 0.083 | 0.083 | 1369.3 |
| exact_filename | 8 | 1.000 | 1.000 | 1.000 | 43.6 |
| hard_cases | 6 | 0.000 | 0.000 | 0.000 | 861.5 |
| metadata_only | 6 | 1.000 | 1.000 | 0.976 | 49.2 |
| metadata_text | 12 | 1.000 | 1.000 | 1.000 | 538.7 |
| short_keyword | 8 | 0.250 | 0.546 | 0.413 | 1249.9 |

## Confidence intervals and paired comparisons

| System | P@1 95% CI | MRR 95% CI |
|---|---:|---:|
| keyword | [0.200, 0.433] | [0.231, 0.461] |
| semantic | [0.150, 0.350] | [0.183, 0.395] |
| hybrid | [0.200, 0.433] | [0.263, 0.482] |
| router | [0.200, 0.433] | [0.263, 0.482] |
| hybrid_rerank | [0.233, 0.467] | [0.343, 0.562] |
| agent_no_rerank | [0.500, 0.733] | [0.537, 0.764] |
| agent | [0.417, 0.667] | [0.501, 0.726] |

{
  "agent_vs_router_p@1": {
    "mean_difference": 0.21666666666666667,
    "ci95_low": 0.06666666666666667,
    "ci95_high": 0.36666666666666664,
    "p_value": 0.004
  },
  "agent_vs_router_mrr": {
    "mean_difference": 0.2452777777777778,
    "ci95_low": 0.12833333333333333,
    "ci95_high": 0.375,
    "p_value": 0.0
  },
  "agent_vs_hybrid_rerank_p@1": {
    "mean_difference": 0.18333333333333332,
    "ci95_low": 0.08333333333333333,
    "ci95_high": 0.2833333333333333,
    "p_value": 0.0
  },
  "agent_vs_hybrid_rerank_mrr": {
    "mean_difference": 0.16055555555555556,
    "ci95_low": 0.07722222222222222,
    "ci95_high": 0.25222222222222224,
    "p_value": 0.0
  }
}

## Parser and complexity diagnostics

- Parser filter precision: 1.000; recall: 1.000.
- Complexity estimator agreement with cheapest successful strategy: 0.317.
- Entry-vs-oracle confusion table: `{"hybrid": {"hybrid": 0, "keyword": 0, "none": 0, "semantic": 0}, "keyword": {"hybrid": 0, "keyword": 19, "none": 24, "semantic": 4}, "none": {"hybrid": 0, "keyword": 0, "none": 0, "semantic": 0}, "semantic": {"hybrid": 0, "keyword": 0, "none": 13, "semantic": 0}}`.
- The complexity estimate is a hand-written heuristic; low oracle agreement means it is not a reliable strategy selector.
