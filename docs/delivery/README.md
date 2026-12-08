# ECC delivery control

This section governs iterative development of ECC itself, not the application development plans that ECC will eventually execute.

Permanent development method: [GitHub-first workflow](GITHUB_DEVELOPMENT_WORKFLOW.md), with [qualification protocol](QUALIFICATION_PROTOCOL.md). Owner pulls pinned work branches, runs local qualification, returns reports and approves integration; ChatGPT commits implementation/corrections, verifies and integrates after approval.

Start here in every new ChatGPT project thread:
1. Read [STATE.json](STATE.json), [ROADMAP.md](ROADMAP.md), [WORK_PACKAGE_PROTOCOL.md](WORK_PACKAGE_PROTOCOL.md) and the latest relevant handoff.
2. Read the governing product definition, target UX and engineering guardrails. Use the audit for historical context, then inspect the actual current source in both repositories.
3. Use [NEW_THREAD_PROMPT.md](NEW_THREAD_PROMPT.md) to request one substantial, bounded implementation package.
4. Commit actual source and tests to the remote work branch; deliver exact fetch/checkout/qualification commands and explicit evidence disposition. Downloadable updates are exceptions.
5. After owner qualifies the work, evaluate the report, correct as needed, obtain explicit integration approval, integrate and verify authoritative commits, then reconcile STATE.json and record a handoff. Advance only when all gates are met.

Sources of truth: Git commits for code, product documents for intended behavior, STATE.json and linked handoffs for delivery status, installed receipts/reports for live qualification. Do not substitute conversation memory for any of these.

A new thread is a new delivery session, not a new architecture. Work packages are ordered dependency gates, not calendar promises. The roadmap may be amended only with an explicit rationale and preserved history. Do not silently reduce product requirements or declare unavailable live evidence passed.

The initial state is ready for WP01. No implementation package has been completed by creating these documents.
