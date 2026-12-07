# Evidence-group evaluation

The prepared-corpus evaluator preserves the original labels. A case is complete
only when every evidence group is satisfied. Alternatives within a group are OR;
all chunk IDs within one alternative are required together (AND). This prevents
a single related paragraph from counting as a complete multi-document answer.

For a frozen corpus with matching dataset hash, the generic prepared retriever
can be evaluated with `scripts/evaluate_scat.py`. The local GPU profile can be
called through `/search` and scored with `score_groups` from
`src.observability.evaluation.scat_adapter`. Always retain the exact dataset,
corpus and model identities alongside the result.

`benchmarks/scat-v7-20261207.summary.json` is an aggregate receipt from the earlier
SCAT integration deployment, not a rerun against this standalone repository.
It contains no question text, answer text, private documents or retrieved
passages. The corpus and labels are private and therefore that benchmark cannot
be fully reproduced from the public repository alone. The included synthetic
demo provides a reproducible smoke check, not an accuracy benchmark.

The 120-case dataset was an existing assistant-reviewed candidate diagnostic set.
No new training or label tuning was performed for the recorded test. Its
retrieval metrics do not measure generated-answer factuality, hallucination
frequency, independent expert acceptance or untouched-holdout performance.
