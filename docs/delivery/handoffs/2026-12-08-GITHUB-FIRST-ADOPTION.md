# GitHub-first workflow adoption

Date: 2026-12-08 | Owner approval: explicit in development conversation.
Status: WP01 ready; no work package implementation or qualification newly completed.

## Decision
Adopt GitHub-first delivery permanently. ChatGPT commits code/test/docs to scoped remote delivery branches, owner pulls exact commits and runs local qualification, ChatGPT evaluates reports and commits corrections, owner explicitly approves integration of qualified commits, ChatGPT verifies integration and records the next handoff/state. Downloadable patches/installers are exceptions only. Main delivery metadata may be updated during pending work; authoritative code integration requires separate approval. See GITHUB_DEVELOPMENT_WORKFLOW.md and QUALIFICATION_PROTOCOL.md.

## Roadmap
Version 1.1 expands WP01 to establish reproducible checkout, standardized local qualification tooling, report schema, compatibility/build provenance and branch/report loop. WP02–WP10 scope and dependencies are unchanged. No product requirement relaxed.

## Existing source and installed evidence
Source and qualification facts remain as recorded in 2026-12-08-INITIAL-STATE.md. ECC source baseline 72216f638792537544253bb468d46102fc6c9f3e; Zed-ECC 4390df9a23579a796848a7e5e8013bd9587f7262. Alpha.7g.6c installed result was verified post-promotion and isolated rollback, Baseline 003 not accepted. Full installed regression and clean-checkout boot remain unverified. Required startup fixtures remain missing. No runtime was modified and no new live test performed.

## Next action
Start WP01 using NEW_THREAD_PROMPT.md; reconcile current heads and inspect missing assets, implement and commit a substantial GitHub-first increment, provide pinned checkout and actual qualification commands. Proposed npm scripts are not assumed implemented. Keep the historical installed ECC untouched until safe migration. Return actual sanitized reports in the same thread. No code integration or Baseline 003 acceptance without explicit authorization.
