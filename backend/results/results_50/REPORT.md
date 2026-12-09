# 50 Case RAG Evaluation

## Run summary

- Run completed: 2026-12-08 19:17:53 EST (2026-12-09 00:17:53 UTC)
- Dataset: `cases.json` (50 prompt formulations from 15 parent cases)
- Generation provider/model: Ollama `qwen3:4b`
- Ragas judge provider/model: Ollama `qwen3:4b`
- Retrieval configuration: 20 candidate chunks; 8 context chunks
- Outcome: 50/50 successful generations for each variant; 0 failures

The sample was selected deterministically and stratified across all 15 parent cases: three spaced prompt variants per parent (45 cases), plus five additional variants. Category distribution:

| Category | Cases |
| --- | ---: |
| Direct | 20 |
| Multi chunk | 10 |
| Specific detail | 14 |
| Comparison | 3 |
| Unanswerable | 3 |
| **Total** | **50** |

## Aggregate results

Retrieval and answer-content metrics below aggregate all 50 successful cases. Ragas metrics were computed on the same three sampled answerable cases for each variant.

| Metric | Without reranker | With reranker | Change |
| --- | ---: | ---: | ---: |
| Recall@5 | 0.9350 | **0.9675** | +0.0325 |
| Precision@5 | 0.0976 | **0.1189** | +0.0213 |
| MRR | 0.4124 | **0.6341** | +0.2217 |
| Faithfulness (Ragas) | **0.6667** | 0.4167 | -0.2500 |
| Context recall (Ragas) | 0.3333 | 0.3333 | 0.0000 |
| Answer content coverage | **0.6402** | 0.4776 | -0.1626 |

### Per variant

| Result | Without reranker | With reranker |
| --- | ---: | ---: |
| Successful cases | 50 | 50 |
| Failed cases | 0 | 0 |
| Answerable cases eligible for Ragas | 41 | 41 |
| Ragas scored cases | 3 | 3 |

Ragas sampled these case IDs for both variants: `direct_algorithm`, `multi_chunk_time_memory_tradeoff`, and `nist_four_functions`. No Ragas scoring errors were recorded.

## Interpretation

The reranker improved the retrieval metrics in this run: Recall@5 rose by 3.25 percentage points, Precision@5 by 2.13 points, and MRR by 22.17 points. The answer quality indicators moved in the opposite direction: faithfulness fell by 25 points and answer-content coverage fell by 16.26 points. Context recall was unchanged.

Treat the Ragas comparison as preliminary because only 3 of the 41 answerable cases were scored per variant. The sample is too small to support a strong conclusion about answer faithfulness or context recall. Precision@5 is also low for both variants, despite the relative improvement with reranking.

## Method and limitations

- The evaluator records generation failures but excludes them from aggregate benchmark metrics. There were no generation failures in this run.
- Retrieval relevance uses labeled evidence terms and multi term relevance groups.
- Ragas faithfulness and context recall use the two highest ranked retrieved chunks for sampled answerable cases. Unsupported source cases are included only when generation succeeds.
- Hugging Face model metadata HEAD requests emitted Windows `WinError 10013` socket access warnings during startup. The cached `BAAI/bge-reranker-v2-m3` model revision loaded and the reranker comparisons completed for all 50 cases.
- Scores describe this dataset sample and these local models/configuration; they are not a general performance guarantee.

## Files

- `cases.json` — exact 50 case sample used
- `results.json` — complete case level results and aggregate metrics
- `result.png` — generated metric comparison chart
