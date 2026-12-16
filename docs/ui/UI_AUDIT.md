# Core workflow UI/data-integrity audit

Date: 2026-12-16T13:01:22.273321+00:00
Baseline: `e66ef1ae45895e5d77e533dd74e00d81ee4efb50`.

**Verdict: PASS for the scoped UI/data-integrity checks; no blocker found.** Same-family review; acceptance remains provisional.

Fresh native Codex reviewer `/root/core_workflow_ui_audit`. Model and reasoning effort were inherited with no task-specific override; the host exposes neither exact serving model nor effective effort. This report does not claim a separately observed GPT-6-Astra/ultra identity.

## A. Ground truth and historical reference provenance: PASS

No new ground truth or evaluation labels introduced. Forward historical fit and OOF observations are labeled internal; interpolated candidates explicitly lack measurements, and displayed measurements belong only to reference formulations.

Evidence: `rhdl_tier1/workflow_ui.py:246`, `rhdl_tier1/workflow_ui.py:248`, `rhdl_tier1/workflow_ui.py:366`, `rhdl_tier1/workflow_ui.py:367`, `rhdl_tier1/runtime.py:155`.

## B. Scores and conservative thresholds: PASS

Runtime unchanged. No new self-max/min/mean score normalization. Interval distribution support, morphology scores and their product are not represented as calibrated experiment success probabilities. Existing 0.8/0.8 and in-range conservative gates preserved; no filling to requested count.

Evidence: `rhdl_tier1/runtime.py:122`, `rhdl_tier1/runtime.py:140`, `rhdl_tier1/runtime.py:147`, `rhdl_tier1/workflow_ui.py:234`, `rhdl_tier1/workflow_ui.py:307`, `rhdl_tier1/workflow_ui.py:360`.

## C. Persistent results and snapshot/export integrity: PASS

Saved sample/model/version/fingerprint/OOF and inverse target/entries/export retain computation-time provenance. Changed inputs/target show prior-result warnings. Independent AppTest captured identical original CSV after edits in both workflows; empty rerun produced no download invocation. Existing JSON result files and all five images exist and were read/viewed.

Evidence: `rhdl_tier1/workflow_ui.py:202`, `rhdl_tier1/workflow_ui.py:211`, `rhdl_tier1/workflow_ui.py:226`, `rhdl_tier1/workflow_ui.py:237`, `rhdl_tier1/workflow_ui.py:321`, `rhdl_tier1/workflow_ui.py:340`, `rhdl_tier1/workflow_ui.py:342`, `rhdl_tier1/workflow_ui.py:372`, `tools/test_core_workflows_ui.py:89`, `tools/test_core_workflows_ui.py:99`.

## D. Reachability, field preservation and bounded regression evidence: PASS

Both wrappers remain connected to app paths. Independent AST/data coverage found all 54 raw input fields represented; four component counts are computed, with unknown preserved. Tests exercise absence/zero/unknown, re-addition, Apo, solvent and F0114 mass/molar parity. Results persist for selection/navigation and download. No dead new metric pipeline is claimed.

Evidence: `rhdl_tier1/ui.py:52`, `rhdl_tier1/ui.py:57`, `rhdl_tier1/workflow_ui.py:55`, `rhdl_tier1/workflow_ui.py:82`, `rhdl_tier1/workflow_ui.py:104`, `rhdl_tier1/workflow_ui.py:112`, `rhdl_tier1/workflow_ui.py:129`, `rhdl_tier1/workflow_ui.py:172`, `tools/test_core_workflows_ui.py:26`, `tools/test_core_workflows_ui.py:43`, `tools/test_core_workflows_ui.py:74`, `tools/test_core_workflows_ui.py:102`.

## E. Scope, visuals and app integration: PASS

Scope is software/UI regression, not new model validation. Five supplied screenshots visually inspected: desktop core area uses full available width; prior result and empty abstention explicit; mobile first screen is legible with horizontal nav. Core chat is retained in help expander; other pages keep chat columns. Tour selector keys retained; chat tour routes to experiment helper page. No exhaustive mobile scrolling, every tour step, authenticated routes, live chat/backend or remote PFN service was independently exercised.

Evidence: `app.py:7922`, `app.py:8216`, `app.py:8265`, `app.py:8281`, `app.py:8407`, `app.py:8447`, `app.py:8543`, `tools/preview_core_ui.py:95`, `docs/ui/preview/browser_verification.json:1`, `docs/ui/workflow_verification.json:1`.

## F. Evaluation type and immutable computation boundary: PASS

Not a new GT performance experiment. Historical evaluation numbers are inherited internal results, not recomputed or certified here. Byte comparison confirmed 12 tracked Tier1 assets unchanged; normalized-line comparison confirmed runtime/features/forward_fields/phospholipid_input unchanged against baseline. No new unsafe user-derived HTML or secret handling; added app HTML/CSS is static and existing HTTPS/token inference transport unchanged.

Evidence: `rhdl_tier1/runtime.py:72`, `rhdl_tier1/runtime.py:147`, `rhdl_tier1/ui.py:24`, `rhdl_tier1/ui.py:28`, `rhdl_tier1/workflow_ui.py:35`, `rhdl_tier1/workflow_ui.py:328`.

## Actual verification scope

Independently compared all 12 tracked Tier1 asset files byte for byte against the baseline and compared runtime, features, forward-field and phospholipid-normalization source after line-ending normalization: unchanged. AST plus recipe-schema coverage found 54 fields and no omitted field; the four material count fields are automatic.

Independently ran bounded in-memory Streamlit AppTest checks with the supplied `.venv-cloud` interpreter: initial forward result/download absent; successful prediction stores 54 input fields; editing cholesterol leaves the exported CSV exactly equal to the original computed snapshot and marks it previous; editing inverse lower bound leaves the CSV exactly equal to the original target snapshot; the default query returns three candidates; rerunning 200–300 nm empties the result and never calls the download function. All passed. First system-Python attempt lacked pandas; the supplied-venv rerun completed. No training or full PFN inference was run.

Read `tools/test_core_workflows_ui.py`, `tools/preview_core_ui.py`, both verification JSON files and final snapshot code. Existing verification reports pass, including weighted template F0114, F0058 12.32 nm and edited 28.96 nm, material semantics, candidate selection and actual page navigation. These broader author-generated checks were inspected, not all independently rerun by this reviewer.

Visually opened all five supplied images with `view_image`: `forward_desktop.png`, `forward_previous_result.png`, `inverse_desktop.png`, `inverse_empty.png`, `forward_mobile.png`. Desktop hierarchy, full-width core layout, compact scrollable editor, separate summary, stale warning and honest empty state are visible. Mobile image shows a readable 390 px first screen and horizontally scrollable navigation; it does not show the result panel below the editor.

No new user-derived unsafe HTML or secret handling was found. Static app CSS/markup and sidebar-opening tutorial code reuse the existing integration. Chat rendering is retained; no chat message was sent during review.

## Limits and claim impact

The UI persistence, provenance, conservative abstention and tested input semantics are supported within the scenarios above. No new experiment-success, external-validation or calibration claim is supported by this work. Inherited R²/MAE/F1 and 37/39 historical results were not recomputed; internal-data and reuse qualifiers remain visible.

Full mobile scrolling to results, every tutorial step, authenticated pages, live chat/backend behavior, remote PFN inference and cross-browser behavior were not independently exercised. Stable tutorial selector keys and routing were checked in source. These are scope limits, not observed failures.

Exact source/artifact hashes and A–F evidence are recorded in `UI_AUDIT.json`. Only the two requested audit reports were written by this reviewer.

## Incremental deployment-entry review: PASS

Reviewed at 2026-12-16T13:21:32.492874+00:00 against `f5816e97b62d080a4e8a43c6723a1a7be60f3d2c`. The executor reported a deployed new-navigation/old-body mismatch associated with cached `rhdl_tier1.ui` rendering wrappers. The production change is exactly two import lines: `app.py:7846` now imports `workflow_ui.render_inverse`, and `app.py:8111` imports `workflow_ui.render_forward`. Public `ui.py` wrappers remain compatible. Independently confirmed `ui.py`, `workflow_ui.py` and `runtime.py` are unchanged from that commit. No algorithm, asset, threshold or parameter change is part of this increment.

Independent bounded verification extracted and executed the two actual app entry functions with mocked `workflow_ui` render targets and legacy `ui` wrappers configured to raise if called. Both dispatched successfully to the new targets; neither legacy wrapper ran. This verifies import dispatch, not the production server cache lifecycle.

The existing AppTest suite covers the public wrappers (`tools/test_core_workflows_ui.py:24`, `:78`) and actual app navigation through both entries (`:102`). The executor reports the full existing core AppTest rerun passed after this increment; its verification JSON is unchanged. This reviewer did not repeat that whole suite. `tools/preview_core_ui.py:37` additionally waits for “预测摘要”, so subsequent browser checks must observe the new workflow body before testing prediction. No post-increment production browser refresh is independently certified here.

Scoped PASS and same-family/provisional acceptance remain unchanged. Source/artifact hashes in the JSON are refreshed to this incremental snapshot.
