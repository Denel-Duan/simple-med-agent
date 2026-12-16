# Replacement audit

Date: 2026-12-16. Fresh native Codex reviewer `/root/github_replacement_review`; same-family review, provisional acceptance. Exact serving model/reasoning identifiers are not exposed.

Overall verdict: **WARN**. Deterministic replacement checks: **PASS**. No implementation blocker found. This is the delta review of original entrypoint/data replacement; `EXPERIMENT_AUDIT.md/json` remains the original portable-model parity audit of commit `cbd86bb`. No new model accuracy has been established.

## Evidence

- **Data and missingness — PASS.** Independently compared all 610 records × 54 canonical input fields (32,940 cells) loaded through the original workbook path with `Tier1.rows`: zero mismatches. Explicit `none`, numeric zero and unknown null/NaN remain distinct. There are 563 measured-size labels. Compatibility aliases preserve their source fields; EE/DL display aliases use cargo 1 fraction ×100 (`app.py:2585`, `app.py:2595`, `tools/test_existing_entrypoints.py:20`).
- **Original model path — PASS.** Shipped `models/rhdl_model_bundle.pkl` is a 126-byte builtins dictionary marker. `load_model_bundle` expands it through `legacy_adapter.model_bundle`, which loads SHA-verified portable assets (`app.py:7399`, `app.py:7411`, `rhdl_tier1/legacy_adapter.py:9`). An independently injected adapter failure returns `None`; no previous-estimator fallback is invoked. Compatibility support for a separately supplied legacy bundle still exists; it is not an active shipped-model path.
- **Original pages and navigation — PASS.** Independently reran `tools/test_existing_entrypoints.py`: exit 0. Both original page functions and their submit buttons pass Streamlit AppTest with zero feature tabs (`app.py:8074`, `app.py:8112`). `render_page_navigation` AST is identical to HEAD. Homepage and tour copy now describe size/shape and the current full-recipe workflow; obsolete EE/PDI/Optuna feature promises found during review were corrected.
- **Current tools and adapters — PASS.** Existing tool names now accept a recipe or size/shape target; schema and result renderer reflect this (`app.py:5497`, `app.py:5515`, `app.py:5645`, `app.py:5858`). F0058 chat prediction agrees with the original predictor adapter; old four-proxy and empty requests reject, EE targets reject, and 200–300 nm strict reverse returns no candidates. Bayesian/Pareto compatibility entrypoints dispatch to the updated strict cached-PFN adapter. AST finds zero `_toy_formula` call sites; its retained definition is inactive.
- **A. Ground-truth provenance — PASS.** Replacement evidence is implementation parity against already frozen outputs and raw workbook inputs. It is not an independent predictive evaluation (`tools/test_existing_entrypoints.py:20`, `README.md:27`).
- **B. Score normalization — PASS.** No new metric or normalization is introduced. Reverse ranking remains cached interval support × shape score, with the existing ≥0.8 gates and mean in [low, high). UI explicitly denies an experimental-success interpretation (`rhdl_tier1/runtime.py:136`, `rhdl_tier1/ui.py:28`).
- **C. Result existence — PASS.** `replacement_verification.json` exists and its workbook SHA matches current bytes. Displayed R²/MAE/F1 match existing `assets/metrics.json`; these are historical internal metrics, not replacement-derived accuracy (`rhdl_tier1/legacy_adapter.py:9`).
- **D. Dead code — PASS for active replacement routes.** Original page/tool/model functions are exercised. Retained toy definition has no callers. Unrelated dormant legacy helpers were not exhaustively audited.
- **E. Scope — WARN.** No retraining, PFN inference, external endpoint/deployment verification or independent experiment was performed. Existing historical evaluation caveats remain required. The CLI validates snapshot IDs, while this audit independently checked every current canonical input cell.
- **F. Evaluation type:** implementation parity; frozen model outputs are references, not new ground truth. Historical research evaluation remains governed by the original audit.

## Claim limits

The in-place data/model replacement claim is supported. New accuracy, new-experiment success probability and cross-family independent approval are not established. In particular, “all incomplete recipes fail closed” would overstate the implementation: a sparse recipe containing only `phos_primary_type=DPPC` still returns a prediction under the pre-existing missing-value semantics. The old four-scalar proxy call, empty recipe and invalid/unsupported targets reject. This caveat does not change runtime algorithms.

Exact reviewed hashes and structured checks are in `REPLACEMENT_AUDIT.json`. No additional implementation work is requested by this bounded review.
