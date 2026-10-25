# Agent evaluation — dev

- Git HEAD: `a5f77f544c9bb8cc03a626421b8e27e757b17567` (worktree dirty: True)
- CPU: Intel64 Family 6 Model 154 Stepping 4, GenuineIntel; RAM: 7.68 GB
- Python: 3.13.5; packages: `{"chromadb": "1.5.9", "fastapi": "0.141.1", "numpy": "2.5.2", "sentence-transformers": "6.0.0", "torch": "2.13.0"}`
- Queries: 90; corpus files: 300; measured warm runs/query/system: 1; run date: 2026-10-25T07:24:27.062738+00:00
- Corpus is synthetic and AI-assisted. The test split is held out and must not be used for threshold tuning.

## Overall metrics

| System | P@1 | P@3 | Recall@3 | MRR | nDCG@5 | Mean ms | P50 ms | P95 ms | Tool calls | Step-1 stop % | Rerank % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| keyword | 0.311 | 0.200 | 0.155 | 0.344 | 0.291 | 22.7 | 20.1 | 57.0 | 1.00 | 0.0 | 0.0 |
| semantic | 0.189 | 0.196 | 0.075 | 0.251 | 0.202 | 134.3 | 113.3 | 362.8 | 1.00 | 0.0 | 0.0 |
| hybrid | 0.267 | 0.200 | 0.182 | 0.345 | 0.297 | 172.3 | 150.9 | 467.1 | 2.00 | 0.0 | 0.0 |
| router | 0.289 | 0.207 | 0.183 | 0.356 | 0.304 | 126.2 | 79.8 | 438.7 | 1.63 | 0.0 | 0.0 |
| hybrid_rerank | 0.400 | 0.274 | 0.272 | 0.482 | 0.401 | 9770.9 | 2476.1 | 4548.7 | 2.00 | 0.0 | 100.0 |
| agent_no_rerank | 0.611 | 0.411 | 0.394 | 0.654 | 0.596 | 395.1 | 396.7 | 1684.8 | 2.60 | 38.9 | 0.0 |
| agent | 0.578 | 0.404 | 0.404 | 0.639 | 0.591 | 814.0 | 757.3 | 2296.7 | 2.60 | 38.9 | 47.8 |

## Per-category metrics

### keyword

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.750 | 0.861 | 0.592 | 17.6 |
| conceptual | 18 | 0.000 | 0.000 | 0.000 | 16.2 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 26.2 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 30.9 |
| metadata_only | 9 | 0.000 | 0.000 | 0.000 | 16.4 |
| metadata_text | 18 | 0.000 | 0.000 | 0.000 | 25.8 |
| short_keyword | 12 | 0.583 | 0.718 | 0.594 | 27.7 |

### semantic

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.833 | 0.889 | 0.687 | 103.4 |
| conceptual | 18 | 0.000 | 0.011 | 0.011 | 102.5 |
| exact_filename | 12 | 0.083 | 0.111 | 0.111 | 134.7 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 180.1 |
| metadata_only | 9 | 0.000 | 0.037 | 0.016 | 109.9 |
| metadata_text | 18 | 0.000 | 0.097 | 0.088 | 170.1 |
| short_keyword | 12 | 0.500 | 0.694 | 0.559 | 142.3 |

### hybrid

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.583 | 0.764 | 0.528 | 112.3 |
| conceptual | 18 | 0.000 | 0.011 | 0.011 | 148.6 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 169.3 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 236.8 |
| metadata_only | 9 | 0.000 | 0.037 | 0.016 | 136.1 |
| metadata_text | 18 | 0.000 | 0.097 | 0.088 | 230.9 |
| short_keyword | 12 | 0.417 | 0.635 | 0.537 | 162.0 |

### router

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.583 | 0.764 | 0.528 | 99.0 |
| conceptual | 18 | 0.000 | 0.011 | 0.011 | 144.6 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 41.9 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 190.7 |
| metadata_only | 9 | 0.000 | 0.037 | 0.016 | 133.8 |
| metadata_text | 18 | 0.000 | 0.097 | 0.088 | 203.7 |
| short_keyword | 12 | 0.583 | 0.718 | 0.594 | 39.9 |

### hybrid_rerank

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.417 | 0.632 | 0.477 | 2090.0 |
| conceptual | 18 | 0.000 | 0.048 | 0.048 | 2143.2 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 2281.1 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 2202.2 |
| metadata_only | 9 | 0.444 | 0.500 | 0.243 | 2280.6 |
| metadata_text | 18 | 0.278 | 0.421 | 0.364 | 2400.9 |
| short_keyword | 12 | 0.833 | 0.903 | 0.726 | 58732.7 |

### agent_no_rerank

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.833 | 0.889 | 0.686 | 607.3 |
| conceptual | 18 | 0.056 | 0.056 | 0.056 | 736.2 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 28.3 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 146.6 |
| metadata_only | 9 | 1.000 | 1.000 | 0.968 | 23.3 |
| metadata_text | 18 | 0.889 | 0.935 | 0.914 | 331.3 |
| short_keyword | 12 | 0.583 | 0.778 | 0.608 | 598.8 |

### agent

| Category | N | P@1 | MRR | nDCG@5 | Mean ms |
|---|---:|---:|---:|---:|---:|
| ambiguous | 12 | 0.417 | 0.618 | 0.487 | 1276.4 |
| conceptual | 18 | 0.056 | 0.099 | 0.099 | 1362.4 |
| exact_filename | 12 | 1.000 | 1.000 | 1.000 | 104.5 |
| hard_cases | 9 | 0.000 | 0.000 | 0.000 | 288.7 |
| metadata_only | 9 | 1.000 | 1.000 | 0.968 | 58.3 |
| metadata_text | 18 | 0.833 | 0.917 | 0.901 | 807.2 |
| short_keyword | 12 | 0.833 | 0.903 | 0.719 | 1209.3 |

## Confidence intervals and paired comparisons

| System | P@1 95% CI | MRR 95% CI |
|---|---:|---:|
| keyword | [0.222, 0.411] | [0.258, 0.442] |
| semantic | [0.111, 0.278] | [0.174, 0.332] |
| hybrid | [0.178, 0.367] | [0.259, 0.439] |
| router | [0.200, 0.389] | [0.271, 0.450] |
| hybrid_rerank | [0.311, 0.511] | [0.389, 0.571] |
| agent_no_rerank | [0.511, 0.711] | [0.565, 0.744] |
| agent | [0.478, 0.678] | [0.551, 0.733] |

{
  "agent_vs_router_p@1": {
    "mean_difference": 0.28888888888888886,
    "ci95_low": 0.17777777777777778,
    "ci95_high": 0.4111111111111111,
    "p_value": 0.0
  },
  "agent_vs_router_mrr": {
    "mean_difference": 0.28296296296296297,
    "ci95_low": 0.18518518518518517,
    "ci95_high": 0.37962962962962965,
    "p_value": 0.0
  },
  "agent_vs_hybrid_rerank_p@1": {
    "mean_difference": 0.17777777777777778,
    "ci95_low": 0.1,
    "ci95_high": 0.25555555555555554,
    "p_value": 0.0
  },
  "agent_vs_hybrid_rerank_mrr": {
    "mean_difference": 0.1574074074074074,
    "ci95_low": 0.09444444444444444,
    "ci95_high": 0.22870370370370371,
    "p_value": 0.0
  }
}

## Parser and complexity diagnostics

- Parser filter precision: 1.000; recall: 1.000.
- Complexity estimator agreement with cheapest successful strategy: 0.311.
- Entry-vs-oracle confusion table: `{"hybrid": {"hybrid": 0, "keyword": 0, "none": 0, "semantic": 0}, "keyword": {"hybrid": 0, "keyword": 28, "none": 37, "semantic": 6}, "none": {"hybrid": 0, "keyword": 0, "none": 0, "semantic": 0}, "semantic": {"hybrid": 0, "keyword": 0, "none": 19, "semantic": 0}}`.
- The complexity estimate is a hand-written heuristic; low oracle agreement means it is not a reliable strategy selector.
