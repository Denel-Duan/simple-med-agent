# Tier 1 portability and experiment integrity audit

Date: 2026-12-16. Reviewer: fresh native Codex agent `/root/github_tier1_portability_audit`, OpenAI GPT-6 family. Exact serving model identifier and reasoning setting were not exposed to this reviewer. Review independence: **same-family**. Acceptance status: **provisional**. No cross-family review is claimed.

## Overall verdict: WARN

Integrity status: **warn (scope limits)**. No implementation blocker was found in the inspected integration. Deterministic artifact and completed portability checks pass. This audit does not establish new validation accuracy, clinical utility, or performance of a hosted PFN service.

Reviewed repository: `C:/Users/duanz/.codex/worktrees/rhdl-model-update/simple-med-agent`. Original source: `D:/desktop/rhdl药物设计/Tier1`. The reviewer changed only these two audit reports. No training or full TabPFN inference was run by the reviewer.

## A. Ground truth provenance: PASS

The eight explicit measured outcomes are defined in `rhdl_tier1/features.py:16`; input features exclude them and identifiers at `rhdl_tier1/features.py:102`. `runtime.py:113` strips these keys again before feature building. The optional observed size entered in the UI is added only to the result export and error comparison (`ui.py:84`, `ui.py:98`). The remote origin restricts inputs to recipe fields (`tools/serve_tabpfn.py:48`). No submitted measured target enters the deployed forward models.

Independent lightweight checks matched all 534 exported OOF observed sizes and all 610 original shape OOF observed labels to the exported original recipe snapshot. The original size evaluator obtains labels from the frozen Excel snapshot and checks identity with prior observed values (`D:/desktop/rhdl药物设计/Tier1/evaluate_without_cargo_measurements.py:54`, `:67`). The selective evaluator explicitly compares size and shape labels to original Excel before counting hits (`evaluate_selective_recommendation.py:31`). Its references are observed literature outcomes, not generated predictions.

The 46 interpolated recipes contain none of the eight measured target keys. Historical library records retain observations for provenance, but `runtime.py:156` strips them from exported recipe inputs. This audit does not certify globally leakage-free descriptor provenance: the frozen tree and shape model deliberately preserve their original feature definitions. Original PFN209 sensitivity documentation also leaves identity/MW/other proxy provenance unresolved (`evaluate_without_cargo_measurements.py:84`).

## B. Score normalization: PASS

The exporter preserves numeric imputation statistics, missingness indicators, scaler parameters and fitted one-hot categories (`tools/export_tier1.py:37`). The portable implementation applies these in the same order, converts transformed input to float32, traverses each fitted tree using its saved thresholds, and averages leaf predictions (`runtime.py:87`, `:99`). The final frozen size estimate clips each base estimate at zero and blends the original weights, `[0.5, 0.5]` (`runtime.py:116`). Copied feature code is byte-identical to both the original current code and frozen snapshot; the phospholipid normalizer is byte-identical to its original. Shape scores are matched by the fitted class names (`runtime.py:120`), rather than an assumed column order.

PFN scores use the saved distribution's softmax bucket masses and raw-scale borders, including the source criterion's half-normal tail scales (`tools/export_tier1.py:61`). `runtime.py:122` computes CDF(high) minus CDF(low); there is no division by a candidate score maximum. Its two tails follow the source distribution. Bucket accumulation uses float64 before rounding to the saved probability dtype to match the original Torch cumulative sum. `docs/tier1/verification.json:11` records zero maximum difference against the original criterion for all 335 candidates over eight intervals, including custom and tail-spanning intervals.

The fixed conservative rule is size score >=0.8, target shape score >=0.8 and mean in `[low, high)`; sorting is descending product, descending shape score, ascending candidate ID, then `head(limit)` with no padding (`runtime.py:136`). This matches the original `selective_recommendation.py:11` and `predict.py` rank path. Thresholds and products are explicitly not experimental success probabilities (`ui.py:135`, `:145`).

## C. Result file existence and numerical claims: PASS

All 11 deployed file hashes and all four original model/cache provenance hashes in `rhdl_tier1/assets/manifest.json` were independently verified. Runtime repeats the deployed asset checks on load (`runtime.py:65`). Candidate IDs are unique and align exactly with cached prediction row order: 289 historical plus 46 interpolated, total 335.

The reviewer independently recomputed existing OOF metrics from `assets/size_oof.csv`: frozen tree n=534, R²=0.7252324566702584 and MAE=15.544965590976322 nm; PFN209 R²=0.7358641230955256 and MAE=14.594817961706324 nm. Original shape OOF rows recompute Macro-F1=0.9214316918087463. These agree with `assets/metrics.json`, the original metric files, README and UI rounded values. The original no-cargo experiment status is COMPLETE with five folds, 531 training records and 534 evaluation records. Original selective summaries and by-shape counts support 37/39, 15/75 query coverage, discoidal 33/33, spherical 4/4 and core-shell 0/2.

Completed `docs/tier1/verification.json:1` reports all 610 forward recipes and three shape scores match the original exactly, all eight interval comparisons have zero maximum difference, and all 144 combinations of interval/shape/conservative mode/source have identical top-five IDs. It also records the edited temperature/cholesterol check, invalid numeric rejection, both Streamlit panels, and abstention on an unsupported target. The reviewer inspected this artifact and its generating assertions (`tools/verify_tier1.py:26`, `:33`, `:44`, `:59`).

Completed `docs/tier1/cloud_verification.json:1` records Python 3.11.9, NumPy 2.4.6 and pandas 3.1.2, all 610 original recipes with zero size difference, both panels and existing app startup, and no Torch requirement. Its adapter mock checks accept PFN209 and reject a different declared model (`tools/test_cloud_runtime.py:24`). These are implementation checks using saved models, not a new holdout evaluation.

## D. Dead code and integration: PASS

`app.py:8462` invokes the new inverse panel in the design page; `app.py:8610` invokes the new forward panel in the prediction page. The UI actually calls recipe validation and forward inference (`ui.py:88`), cached interval ranking (`ui.py:139`) and CSV export with target, source/reference, model version, score method, mode and thresholds (`ui.py:146`, `runtime.py:151`). Historical templates show original observations only when submitted inputs match; edits invalidate that comparison (`ui.py:100`, `forward_fields.py:37`). Existing OOF values are explicitly identified as prior internal validation.

Arbitrary-input PFN prediction is available only after both remote settings are configured (`ui.py:58`). The client requires HTTPS, sends a bearer token, checks declared model/version, output validity and that shape probabilities sum to one, and does not substitute another model after failure (`ui.py:32`, `:91`, `:112`). The optional origin checks authentication with constant-time comparison, calls the existing PFN209 model and suppresses request logging (`tools/serve_tabpfn.py:36`, `:52`, `:58`). Secrets are absent from recipe/result exports. No actual external endpoint was supplied or tested; the service route is optional implementation, not deployed capability evidence.

## E. Scope assessment: WARN

The portability evidence covers 610 existing recipes, one edited recipe case, 335 fixed candidates, eight size intervals and 144 top-five ranking configurations. Source and clean-environment panel checks passed. It does not exhaust arbitrary inputs, all cargo filters, all requested result counts, remote authentication/deployment behavior, or Community Cloud operation itself. Remote tests use a mocked response; `cloud_verification.json` explicitly records `external_PFN_endpoint_tested: false`.

Historical performance uses outcome-selected literature data and repeatedly inspected development folds. The 75 inverse queries are repeated fold/size/shape queries, not 75 independent experiments; 39 recommendation events may repeat formulations. The high conditional precision has only 20% query coverage and includes two failed core-shell recommendations. Newly interpolated candidates have no experimental outcomes. README lines 25–29 and UI lines 29, 145 and 153 retain these qualifications. An unconstrained novel formulation success claim or a 95% experimental success guarantee would be unsupported. Frozen tree descriptors and other proxy provenance remain inherited limitations.

## F. Evaluation classification: PASS

- Historical size/shape and selective backtest: **real_gt**, measured literature outcomes with exploratory internal scope.
- Original-versus-portable predictions, CDF comparisons, rankings and clean-environment tests: **implementation parity**, model outputs serve as an explicitly labeled reference implementation, not ground truth accuracy.
- New interpolated recommendations: **unmeasured proposals**, no experimental evaluation.
- Remote PFN adapter: **mock protocol test**; actual external endpoint untested.

## Claim impact and follow-up

- Supported: existing frozen tree and shape behavior is preserved on all 610 original recipes; the source PFN distribution and ranking behavior are preserved within the recorded check scope.
- Supported with qualifiers: existing R²/MAE/F1 and 37/39 historical backtest figures, only as internal exploratory evidence with coverage and class breakdown.
- Unsupported: new experimental validation, calibrated success probabilities, globally leakage-free features, or an operational arbitrary-input hosted PFN endpoint.
- Keep the historical/internal qualifications in exports/documentation and do not replace them with a new-accuracy or deployment-success claim. When an external PFN endpoint is configured, verify the real authenticated endpoint and source-model identity before reporting it as operational.

The accompanying JSON contains hashes of reviewed implementation and verification artifacts. This report is the retained review evidence record within the parent task's two-file write scope; no separate reviewer trace directory was written. Deterministic checks are accepted within their stated scope; semantic same-family judgment remains provisional.
