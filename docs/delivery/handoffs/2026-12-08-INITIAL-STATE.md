# Initial delivery handoff

Date: 2026-12-08
Status: WP01 ready, no implementation packages completed.

## Source
ECC source import: 72216f638792537544253bb468d46102fc6c9f3e (Alpha.7g.6c).
Zed-ECC ecc/main: 4390df9a23579a796848a7e5e8013bd9587f7262, seven commits ahead of upstream 610ea4b8de1c6e887f03563f067278002f41256e. GitHub documentation commits may follow these source snapshots; inspect latest heads.

## Installed evidence
User supplied final successor post-promotion response: verified, registered 11/11, restored Baseline 002 seven passes/four expected failures, zero browser errors, sandbox enabled, servers stopped, registered tree preserved. Execution b5997b64-c5c6-4688-a9fe-d3a9800c8d52; receipt f420371606f84dc36289adee8ed8fb9f3fd3189c9ca540f1775691922ce4c665. Baseline 003 not accepted. No additional inference required for acceptance. Full installed suite unverified.

## Architectural decision
Preserve the modular monolith and small native Zed fork; generalize existing qualified mechanisms into reusable contracts. Move fixed qualification fixtures and hardcoded historical IDs out of general production paths. See the dated audit and product definition.

## Pending
Clean checkout lacks required project/plans files; tests rely on root application and project fixtures. Use actual sanitized source assets, do not reconstruct qualified hashes by guessing. Keep runtime and secrets private. Verify Zed tag/build provenance. Close Baseline 003 only through explicit owner acceptance against actual installed receipts. Do not create another fixed successor assignment.

## Next action
Start WP01 using the reusable prompt. Deliver reproducible bootstrap/test improvements and a safe acceptance path, with exact changed files and commands. Current docs commit does not modify installed application, accept a baseline, perform new qualification or implement WP01.
