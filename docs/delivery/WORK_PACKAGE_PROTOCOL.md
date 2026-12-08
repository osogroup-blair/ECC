# Work-package execution and handoff protocol

## 1. Recover authoritative context

At the start of each thread, access both GitHub repositories. Read the current ECC main head, Zed-ECC ecc/main head, STATE.json, ROADMAP.md, relevant handoffs, product documents and audit. Inspect actual source and diffs from exact commits. Do not rely on remembered upgrade versions. If a working branch or pending delivery exists, inspect it before starting anything new. If GitHub is unavailable, state the blocker and request only the missing export or access; do not invent code.

Local paths: ECC Git checkout /srv/lab/Applications/boilerplates/ecc; historical installed runtime /srv/lab/Applications/boilerplates/ecc-v1-alpha1; Zed-ECC /srv/lab/Applications/zed-ecc. Preserve historical state. Do not assume local host access, repository contents on disk, test results, build provenance or that latest GitHub commit is installed.

## 2. Select exactly one coherent package

Read state and dependency gates. First reconcile outstanding owner qualification or delivery. If a package is ready/in_progress/partial, continue it; if awaiting_application/awaiting_qualification, inspect evidence and provide remaining commands or corrections rather than starting another package. Select the first dependency-satisfied uncompleted package. Explain the chosen scope, concrete deliverables, exit criteria and relevant existing components to reuse. Implement a useful substantial slice in this thread, not only a plan or another tiny qualification gate. If the scope exceeds the session, return the working subset and exact remaining work; don't mark the package complete.

## 3. Implementation and source control

Default: develop on a work branch named delivery/wpNN-short-name from the inspected current base; for Zed use a corresponding work branch from ecc/main only when needed. Record base commits and proposed commits. Do not force push, overwrite unrelated owner work, change visibility, merge or deploy without owner authorization. If the owner explicitly requests direct commits, follow that scope. Keep Zed fork changes minimal and version the ECC compatibility contract.

Provide actual source changes, tests and docs. Prefer a downloadable unified patch or ZIP of changed/new files plus a manifest with paths, base SHA(s), hashes, explicit deletions and apply/rollback instructions. If connector commits are available, commit to the work branch and provide exact commit/branch and commands to fetch/review/apply; if a downloadable artifact can be produced, also supply it. Do not invent a sandbox link. If local artifact generation is unavailable, repository commits and reproducible git commands are the delivery, and disclose the limitation. Use one authoritative patch/commit, not two divergent copies.

Never upload credentials, private runtime SQLite, raw inference archives, screenshots, backups, customer data, or machine-specific secrets. No broad rsync of live runtime. Use sanitized fixtures. Preserve immutable history and verify scope. Avoid project-specific production branches and new adapters where reusable existing behavior suffices.

## 4. Test and qualify

Run feasible deterministic tests against actual code, not just syntax or a proposed patch; report exact commands, test totals, failures and environment. If execution is unavailable, say so and provide local commands. Do not claim tests passed based on static inspection. All inference-dependent qualification uses actual native Zed and live OSO Model Router, no mock inference, fabricated tool responses or mock fallback. Deterministic non-inference tests can use controlled fixtures. A real browser means actual Playwright/Chromium, not invented screenshots.

Distinguish source implementation, deterministic test results, installed live qualification and owner acceptance. Record actual hashes, run IDs, receipt IDs, timestamps and evidence references when safe. Unknown costs remain unknown. No automatic replay of uncertain operations. No production promotion.

## 5. Return update files and a complete handoff

Each thread must deliver:
- Work package ID, goal and changes with relevant file paths and architecture decisions.
- Base and result commits for each affected repo, work branch, changed/new/deleted file inventory and downloadable update artifact where possible; otherwise exact Git commands.
- Validation performed, exact results, limitations, known regressions, installed verification commands and expected status shapes (label expected vs observed).
- Safe application instructions (check working tree, preserve runtime, verify compatibility, build/restart only as needed) and rollback/recovery instructions.
- A handoff Markdown file at docs/delivery/handoffs/WPnn-<date>-<sequence>.md and an updated STATE.json proposal/commit. Include the next action and dependency, not an unverified completion assertion.
- One explicit next-thread prompt when ready to advance; when qualification is pending, tell owner to return the actual report first. No promises of background work.

The handoff contains: package/status, repos/base/result commits, summary, files, decisions, tests, live evidence, application commands, rollback, blockers, exit criterion disposition, next action. Use only sanitized metadata in GitHub. Store detailed private evidence on the host and refer to its local identity/hash without copying its contents.

## 6. State and advancement

Allowed package statuses: not_started, ready, in_progress, partial, awaiting_application, awaiting_qualification, blocked, completed. Completed requires all package exit criteria, evidence, and any required owner acceptance; a generated patch is not completed. Record implementation commit separately from qualified installed version. Do not claim a test or owner action not observed.

STATE.json on main is the shared handoff pointer. Work branches can propose state changes but the authoritative state is main after owner-approved integration. For pending unmerged work, update main delivery metadata only with the owner's authority or give the owner an explicit state update to apply; reconcile actual branch heads and prior handoff before new work. Do not advance activePackage while any exit criterion remains pending. When completed, append evidence reference and mark next dependency-satisfied package ready. Never erase completed entries or audit snapshots. Check latest main before writing to avoid overwriting concurrent work; use non-force commits.

If work is blocked, persist exact missing dependency or verification and smallest next action. If a roadmap adjustment is necessary, document rationale and get owner approval before changing product scope. The goal is fewer human coordination steps, not more micro-releases.
