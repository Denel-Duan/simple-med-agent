Overall verdict: **WARN**. No fabricated targets, prediction-based score normalization, missing claimed results, or split leakage found. The numerical comparison is supported; several implementation/disclosure details need correction.

Review status: fresh read-only native Codex review, **same-family / provisional**. Actual reviewer model version: **unknown**. Main experiment reviewed at `d7e5388`; additional support diagnostics at `603e7f0`. No files modified or models fitted.

**A. Ground-truth provenance and leakage — WARN**

- Targets come from the worksheet, not model outputs: `tools/run_pdi_comparison.py:62–72`. I independently read the workbook and verified all 610 recipe PDI entries, all 229 finite labels, and their references. F0312 is worksheet `Sheet1!BN313`, value `1.227`, matching `docs/pdi-study/evidence/labels.csv:128`.
- The 54 model input fields also match the worksheet. Target/ID exclusion is explicit in `rhdl_tier1/pdi_models.py:23–28`; preprocessing is fitted inside `fit` at `rhdl_tier1/pdi_models.py:47–62`. Poisoning every final target and ID left all 211 features unchanged.
- I reproduced every outer and inner split, including the sensitivity analysis’s unchanged paper allocation. Code boundaries: `tools/run_pdi_comparison.py:34–48`, `:89–114`.
- **Disclosure mismatch:** the plan requires “缺失不填零” at `experiments/pdi/EXPERIMENT_PLAN.md:36`, while `SimpleImputer(...keep_empty_features=True)` at `rhdl_tier1/pdi_models.py:34` replaces entirely missing numeric columns with zero. The saved final Neighbor model contains **eight such columns**, confirmed by inspecting its fitted imputer. This is not target leakage and does not falsify the reported OOF metrics, but the categorical prohibition on zero filling is inaccurate.

Provenance is verified to the supplied curated worksheet; original publications and measurement definitions were not independently authenticated.

**B. Score normalization — PASS**

- MAE, RMSE, R² and paper-equal MAE use raw targets and predictions: `tools/run_pdi_comparison.py:129–134`.
- Risk denominators are accepted counts, with undefined rates left empty: `tools/run_pdi_comparison.py:142–150`.
- Input scaling at `rhdl_tier1/pdi_models.py:31–38` is feature preprocessing, not metric normalization.
- Predictions are lower-clipped to zero only: `rhdl_tier1/pdi_models.py:65–70`. I found no division by prediction maxima, means or ranges.

**C. Result existence and numerical agreement — PASS**

I independently recomputed, using the stored OOF records:

- All **24** per-seed metric groups.
- All **8** summary rows, including sample SD.
- All **168** risk rows, including coverage, recall, undefined denominators and empirical-upper coverage.
- All **72** shape diagnostic rows.

Results agree within `1e-12`. Packaged evidence matches the full local experiment files byte-for-byte wherever a counterpart exists.

Examples of supported claims:

- Report MAE `0.0917` for Neighbor and `0.0839` for Regression: `docs/pdi-study/REPORT.md:13–14`; full-precision evidence: `docs/pdi-study/evidence/metrics_summary.csv:4–5`.
- Threshold 0.20 unadjusted Neighbor acceptance `59/80/60` and false recommendations `37/40/36`: `docs/pdi-study/REPORT.md:24`; underlying rows: `docs/pdi-study/evidence/risk_coverage.csv:14`, `:70`, `:126`.
- Completion exists in `docs/pdi-study/evidence/run_status.json:2` and `experiments/pdi/EXPERIMENT_TRACKER.md:3`.

Both saved joblibs exist, match the full run, and reproduce all five forward examples and both generated-candidate CSVs. The exposed artifact version is **`rhdl-pdi-exploratory-20261217`**. Final selections are k=5 and CatBoost depth 5 / 350 iterations, matching `final_neighbor_config.json:523–525` and `final_regression_config.json:523–528`.

**D. Dead metric code / execution — WARN**

All reported metrics are on executed pipeline paths: inner MAE selection at `tools/run_pdi_comparison.py:42–44`, outer metrics at `:129–158`, model fitting and serialization at `:160–172`. All 60 stored route selections choose the lowest recorded inner MAE. No phantom metric function was identified.

However, two advertised configuration fields are unused:

- `experiments/pdi/config.json:4` declares `inner_folds`, while `tools/run_pdi_comparison.py:35` hardcodes `3`.
- `experiments/pdi/config.json:7` declares `residual_quantile`, while `tools/run_pdi_comparison.py:47` hardcodes `.9`.

Current values agree, so existing results are unaffected. Future config changes could silently fail to change the experiment.

**E. Scope and presentation — WARN**

Scope is appropriately bounded in the report:

- One curated dataset, **229 distinct records / 74 papers**, three repeated five-fold grouped partitions, plus the 228-record sensitivity analysis.
- Repeats are explicitly not 687 independent observations: `docs/pdi-study/REPORT.md:3`.
- No prospective experiments or external validation: `docs/pdi-study/evidence/verification.json:10–13`.
- Thresholds/margins are specified in the frozen plan and configuration; empirical residual margins are explicitly not independent calibration: `experiments/pdi/EXPERIMENT_PLAN.md:27–29`, `docs/pdi-study/REPORT.md:41`.

I inspected the actual `pdi_oof.png` and `pdi_risk_coverage.png`. The OOF figure correctly shows one seed, both routes, and F0312; its plotting path is `tools/report_pdi_comparison.py:38–50`.

The risk figure’s title says “Mean of 3 grouped repetitions” (`tools/report_pdi_comparison.py:70`), but its vertical coordinate averages **only repetitions with nonempty acceptance**, because `.mean()` skips NaN at `:32`. Some zero-rate points therefore represent only one defined repetition, while horizontal coverage averages all three. The report preserves the counts and acknowledges empty repetitions, but the standalone figure should state this distinction.

The support diagnostic is correctly labeled diagnostic only (`tools/diagnose_pdi_support.py:20–28`). Among the three default multi-paper Size families, F0012 has two PDI records from one paper, and F0213/F0370 have none: `docs/pdi-study/evidence/inverse_family_pdi_support.csv:2`, `:11`, `:17`. These do not support claims of validated joint inverse screening.

**F. Evaluation classification — PASS**

- Main and sensitivity comparisons: **`real_gt`**, meaning worksheet-provided measured labels, evaluated by internal repeated paper-grouped OOF.
- Forward examples: training-data inference demonstrations, not evaluation.
- Generated candidates: unmeasured computational inference, not `real_gt` or a validated synthetic-proxy experiment. Their status is explicit in `rhdl_tier1/pdi_models.py:92–99` and `docs/pdi-study/README.md:9`, `:32`.
- Family support table: descriptive label-coverage diagnostic, not predictive evaluation.

Required corrections:

1. Disclose the zero fallback for entirely missing numeric features; distinguish it from median imputation of partially observed features.
2. Clarify risk-figure/table averaging over repetitions with acceptance, preferably displaying `n_seeds_with_acceptance`, already computed at `tools/report_pdi_comparison.py:34`.
3. Wire `inner_folds` and `residual_quantile` into selection, or reject config values inconsistent with the implemented constants. No rerun is necessary merely to establish the existing matching values.

Claim impact: the reported numerical comparison and conclusion that neither route currently supports reliable cross-paper prediction or low-PDI guarantees are **supported**. Regression’s small average advantage over Median is descriptive, not demonstrated stable superiority. Experimental success, independently calibrated uncertainty, and validated joint inverse-design performance remain **unsupported**.
