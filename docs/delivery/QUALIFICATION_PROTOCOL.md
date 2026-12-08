# Qualification protocol
Version 2.0 | 2026-12-08

## Purpose
Qualification links an exact Git candidate to actual local behavior. A commit, static review, generated test or successful pull is not a successful build or live qualification. Use [engineering guardrails](../engineering/ENGINEERING_GUARDRAILS.md). All inference-dependent qualification uses actual native Zed and live OSO Model Router, never mock inference/fallback or invented observations. Deterministic tests not requiring inference may use fixtures. Actual browser qualification uses real Playwright/Chromium.

## Preflight
Check repository identity, branch, full commit and clean tracked/untracked source (known generated ignored artifacts permitted only by documented policy). Verify expected ECC/Zed pins, runtime binary/build provenance, Node/Python/browser dependencies, permissions, port and state paths, controller availability, explicit live authorization and required recovery. Stop if source or runtime identity differs. Do not run unrelated work or expose secrets. Use isolated runtime/workspace, nonproduction test data, scoped credentials and bounded budgets. Preserve historical installation.

## Run stages
1. Source and compatibility check; build only as needed; capture observed build outcome and binary identity.
2. Run actual complete applicable deterministic regression suite and package-specific tests; report totals, failures, skips and command exit codes. No silently excluded tests.
3. Start scoped runtime and verify health when required. Execute only the package's authorized live/browser checks; reserve and record real inference if needed, preserve distinct reviewer sessions and verified evidence. Do not initiate inference for deterministic-only changes.
4. Reconcile actual checks with each work-package exit criterion, verify cleanup and application state; stop on uncertainty, do not auto-replay.
5. Generate sanitized JSON report even on failure when feasible; keep raw restricted artifacts on host. Never emit credentials, secrets, raw prompts/archives, private screenshots, private DB data or customer content. A report is not a substitute for underlying receipts.

## Proposed standard local interface (WP01 deliverable, not yet implemented)
npm run bootstrap (documented dependency setup, no silent privileged installs)
npm run doctor (readiness and compatibility)
npm run build (where required)
npm start / npm run stop (managed isolated runtime)
npm test (deterministic suite)
npm run qualify (package-scoped qualification, explicit live authorization only)
npm run diagnostics (sanitized diagnostics)

The active handoff specifies actual commands, exact commits and report path until these interfaces exist. Report schema below is a design contract for WP01, not an existing output format.

```json
{
  "schemaVersion": "1.0",
  "workPackage": "WPnn",
  "runId": "<observed-id>",
  "startedAt": "<observed-time>",
  "finishedAt": "<observed-time>",
  "repositories": {
    "ecc": {"branch": "<actual>", "commit": "<full-sha>", "workingTreeClean": null},
    "zedEcc": {"branch": "<actual>", "commit": "<full-sha>", "binarySha256": null, "binaryVerified": null, "bridgeProtocolVersion": null}
  },
  "environment": {"node": null, "python": null, "browser": null, "runtimeVersion": null, "isolatedState": null},
  "build": {"status": "not_run", "commands": []},
  "deterministicTests": {"status": "not_run", "passed": null, "failed": null, "skipped": null, "commands": []},
  "liveQualification": {"required": null, "status": "not_run", "authorized": null, "runIds": [], "evidence": [], "usage": null},
  "exitCriteria": [],
  "cleanup": {"status": "not_run"},
  "blockers": [],
  "status": "pending"
}
```

Use actual values; null means unavailable, not zero or success. Command records include sanitized command, exit code and result; evidence references include run/receipt identity, hash, scope and safe observation summary. Status values for checks: passed, failed, blocked, not_run, not_required, uncertain. Overall pending/passed/failed/blocked/uncertain. not_required must have a rationale tied to scope. Unknown cost remains unknown. Record owner application acceptance separately, only when observed. Do not treat example fields as evidence.

## Review and advancement
ChatGPT verifies candidate SHA(s), provenance, report freshness, actual test outcomes, exit criteria, evidence bindings, isolation and cleanup. Failed/incomplete/uncertain or mismatched results stay pending; deliver corrective commits or smallest verification action. Requalification after changes must include impacted and required regression checks, not reuse stale passes. A passed report still requires owner integration approval, actual verified merge and state/handoff update before a work package is completed. If merged code differs from qualified code, requalify. Historical Baseline 003 acceptance is distinct and requires explicit owner acceptance against actual preserved receipts. No production authorization.

See [GitHub-first workflow](GITHUB_DEVELOPMENT_WORKFLOW.md).
