# Work-package execution and handoff protocol

Version 2.0 | 2026-12-08. [GitHub-first workflow](GITHUB_DEVELOPMENT_WORKFLOW.md) and [qualification protocol](QUALIFICATION_PROTOCOL.md) govern all packages.

## 1. Recover authoritative context

At the start of each thread, access both GitHub repositories. Read the current ECC main head, Zed-ECC ecc/main head, STATE.json, ROADMAP.md, relevant handoffs, product documents and audit. Inspect actual source and diffs from exact commits. Do not rely on remembered upgrade versions. If a working branch or pending delivery exists, inspect it before starting anything new. If GitHub is unavailable, state the blocker and request only the missing export or access; do not invent code.

Local paths: ECC Git checkout /srv/lab/Applications/boilerplates/ecc; historical installed runtime /srv/lab/Applications/boilerplates/ecc-v1-alpha1; Zed-ECC /srv/lab/Applications/zed-ecc. Preserve historical state. Do not assume local host access, repository contents on disk, test results, build provenance or that latest GitHub commit is installed.

## 2. Select exactly one coherent package

Read state and dependency gates. First reconcile outstanding owner qualification or delivery. If a package is ready/in_progress/partial, continue it; if awaiting_application/awaiting_qualification, inspect evidence and provide remaining commands or corrections rather than starting another package. Select the first dependency-satisfied uncompleted package. Explain the chosen scope, concrete deliverables, exit criteria and relevant existing components to reuse. Implement a useful substantial slice in this thread, not only a plan or another tiny qualification gate. If the scope exceeds the session, return the working subset and exact remaining work; don't mark the package complete.

## 3. Implementation and source control

Commit the implementation directly to GitHub on delivery/wpNN-short-name from the inspected authoritative base; use a corresponding Zed branch only when needed. Reconcile an existing pending branch before creating another. Record base/candidate full SHAs and compatibility pins; inspect the committed diff. Commit corrections to the same branch. Do not force push, overwrite concurrent work, change visibility, merge unapproved code or deploy. The owner has adopted GitHub-first delivery and authorizes scoped implementation-branch writes and sanitized delivery metadata updates on main. Integrating code into an authoritative branch requires separate explicit approval of the qualified commits.

Default delivery is remote Git commits plus exact local fetch/checkout/fast-forward, build, qualification and recovery commands. ZIPs and installers are exceptions only with explicit approval if GitHub-first is blocked. Never present a second divergent implementation. Owner should not need to commit/push routine implementation changes. Stop on local divergence or identity mismatch.

Never upload credentials, private runtime SQLite, raw inference archives, screenshots, backups, customer data, or machine-specific secrets. No broad rsync of live runtime. Use sanitized fixtures. Preserve immutable history and verify scope. Avoid project-specific production branches and new adapters where reusable existing behavior suffices.

## 4. Test and qualify

Run feasible deterministic tests against actual code, not just syntax or a proposed patch; report exact commands, test totals, failures and environment. If execution is unavailable, say so and provide local commands. Do not claim tests passed based on static inspection. All inference-dependent qualification uses actual native Zed and live OSO Model Router, no mock inference, fabricated tool responses or mock fallback. Deterministic non-inference tests can use controlled fixtures. A real browser means actual Playwright/Chromium, not invented screenshots.

Distinguish source implementation, deterministic test results, installed live qualification and owner acceptance. Record actual hashes, run IDs, receipt IDs, timestamps and evidence references when safe. Unknown costs remain unknown. No automatic replay of uncertain operations. No production promotion.

## 5. Deliver GitHub commits and a complete handoff

Each thread must deliver:
- Work package ID, goal and changes with relevant file paths and architecture decisions.
- Base and result commits for each affected repo, work branch, changed/new/deleted file inventory, exact pinned checkout and qualification commands; no routine downloadable installer.
- Validation performed, exact results, limitations, known regressions, installed verification commands and expected status shapes (label expected vs observed).
- Safe local checkout instructions (check working tree, verify exact SHA, preserve runtime, verify compatibility, build/restart only as needed) and rollback/recovery instructions. Report path and expected versus observed results.
- A handoff Markdown file at docs/delivery/handoffs/WPnn-<date>-<sequence>.md and an updated STATE.json proposal/commit. Include the next action and dependency, not an unverified completion assertion.
- One explicit next-thread prompt when ready to advance; when qualification is pending, tell owner to return the actual report first. No promises of background work.

The handoff contains: package/status, repos/base/result commits, summary, files, decisions, tests, live evidence, application commands, rollback, blockers, exit criterion disposition, next action. Use only sanitized metadata in GitHub. Store detailed private evidence on the host and refer to its local identity/hash without copying its contents.

## 6. State and advancement

Allowed package statuses: not_started, ready, in_progress, partial, awaiting_application, awaiting_qualification, blocked, completed. Completed requires all package exit criteria, evidence, any required owner acceptance, explicit integration approval, verified integration of qualified source into authoritative branches and updated handoff/state. A commit or generated patch is not completed. Record implementation commit separately from qualified installed version. Do not claim a test or owner action not observed.

STATE.json on main is the shared handoff pointer. Record pendingDelivery on main with branch/base/candidate SHAs, compatibility, handoff, commands and outstanding gates; the adopted workflow authorizes these metadata-only changes. Code integration still requires owner approval. Reconcile actual branch heads and prior handoff before new work. When both repos change, qualify the exact pair, integrate in documented order and track partial integration. Recheck expected head and base before merge; verify resulting code trees and requalify if executable bytes changed. Clear pendingDelivery only after verified completion. Do not advance activePackage while any exit criterion remains pending. When completed, append evidence reference and mark next dependency-satisfied package ready. Never erase completed entries or audit snapshots. Check latest main before writing to avoid overwriting concurrent work; use non-force commits.

If work is blocked, persist exact missing dependency or verification and smallest next action. If a roadmap adjustment is necessary, document rationale and get owner approval before changing product scope. The goal is fewer human coordination steps, not more micro-releases.
