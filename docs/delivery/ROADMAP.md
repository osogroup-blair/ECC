# ECC product delivery roadmap
Version 1.1 | 2026-12-08

## Goal and approach

Deliver the [target user experience](../product/TARGET_USER_EXPERIENCE.md) and satisfy the [Definition of Complete](../product/DEFINITION_OF_COMPLETE.md). This plan is derived from the [architectural audit](../audit/2026-12-08-ARCHITECTURAL-AUDIT.md). Preserve the already qualified native agent, live inference, SQLite, evidence, promotion and recovery mechanisms. Move qualification-specific logic out of the reusable production path. Keep ECC and Zed-ECC separate, with an explicit compatibility contract. Do not introduce Temporal, distributed services, additional agent engines or a speculative rewrite.

A work package is a substantial, coherent increment suitable for a new ChatGPT thread, not one isolated API or one micro-release. It includes implementation, tests, docs and a handoff. If a package cannot be completed in one thread, deliver a working bounded subset and mark it partial with exact remaining tasks. Never advance just because code was committed. The permanent delivery method is [GitHub-first](GITHUB_DEVELOPMENT_WORKFLOW.md); see [qualification protocol](QUALIFICATION_PROTOCOL.md).

## Work package sequence

| ID | Work package | Dependencies | Primary repos | User-visible outcome |
| --- | --- | --- | --- | --- |
| WP01 | Reproducible source and qualification closure | None | ECC | Clean checkout boots and tests; verified Phase 02 can be accepted locally |
| WP02 | Reusable project and engineering domain | WP01 | ECC | Register an unfamiliar plan and compile tasks without source edits |
| WP03 | General-purpose native engineering engine | WP02 | ECC + Zed-ECC | Native agent explores and changes a scoped candidate across files |
| WP04 | Application runtime and generic browser toolkit | WP02, WP03 | ECC | Launch an unfamiliar app and interact with it through reusable browser tools |
| WP05 | Independent requirement-driven QA | WP03, WP04 | ECC + Zed-ECC if needed | Independent agent explores actual flows and returns corroborated findings |
| WP06 | Autonomous orchestration and defect correction | WP02–WP05 | ECC | One phase start runs eligible tasks and fixes a genuine defect |
| WP07 | Reusable promotion, acceptance and recovery | WP02, WP05, WP06 | ECC | Accept a phase and advance to the next baseline/phase safely |
| WP08 | Product-owner workspace and operational UX | WP02–WP07 | ECC | Normal workflow entirely through UI; advanced gates moved to inspection |
| WP09 | Unfamiliar multi-phase application demonstration | WP01–WP08 | ECC + Zed-ECC | Two dependent phases complete with no routine human coordination |
| WP10 | Resilience, multi-project isolation and completion audit | WP09 | ECC + Zed-ECC | Repeatable product qualification, safe restart and project isolation |

WP01–WP10 are identifiers, not version numbers or time estimates. Sequence is dependency-driven; only the active package may be implemented without an explicit roadmap amendment. Each package should be internally broken into a small set of coherent engineering tasks in its handoff. Do not restart earlier packages if their evidence is still valid.

## WP01 — Reproducible source and qualification closure

**Purpose:** establish a reliable Git-managed baseline and close the old Phase 02 without creating another fixed successor.

Scope:
- Establish reproducible GitHub-first delivery and local tooling: documented bootstrap, doctor, build, start/stop, test, qualify and diagnostics commands, pinned ECC/Zed compatibility and build provenance, safe isolated runtime paths, structured sanitized reports with exact commit identity, test totals and exit criteria. Use the existing package scripts where possible; no silent sudo or automatic live inference. Implement the standard qualification interface and demonstrate a complete branch fetch/qualification/report loop. Keep owner approval and verified integration as explicit gates; no new custom update installers as the default.
- Inventory actual repository trees and pinned installed versions, startup inputs, tests, driver manifests, dependency requirements and Git ignore rules. Verify exact Zed base/head and tag availability; compare actual runtime binary/build provenance rather than assume it matches the repository.
- Recover missing non-sensitive qualification plan and registry/application fixtures from the installed checkout or existing repository fixtures, preserving their bytes where qualified hashes depend on them. If unavailable, provide a targeted allowlisted export command; do not invent originals. Keep runtime, provider secrets, private evidence and customer data local.
- Decouple deterministic tests from installed root state; make clean bootstrap reproducible, document Node/Python/Chromium/Zed dependencies, create a compatibility manifest and full suite command. Keep source-only, deterministic and live tests distinct. No mock inference in live qualifications.
- Close Baseline 003 using the exact verified Phase 02 lineage and explicit owner acceptance. Reuse a minimal safe baseline acceptance path; do not add a new application-specific successor. Preserve Baseline 002, accepted historical evidence, and the actual promoted source. If the installed receipts are unavailable, implementation may be delivered but qualification remains blocked.
- Verify no tracked credentials or private runtime artifacts in the new changes. Owner controls repository visibility; do not change visibility automatically.

Exit: documented GitHub-first branch checkout, repeatable local qualification command and sanitized report are demonstrated; clean clone installs/boots and has independently runnable full deterministic suite with actual results (failures triaged, no hidden exclusions); pinned Zed compatibility documented; installed Baseline 003 explicitly accepted and evidence-linked, or remain awaiting qualification with exact commands. Existing working installation stays intact until validated migration. No new application functionality or inference is required. Separate Git source commit from installed runtime acceptance.

## WP02 — Reusable project and engineering domain

**Purpose:** replace hardcoded project/phase/task assumptions with a reusable data model.

Scope:
- Define versioned project, plan revision, phase/task DAG, requirements, assignment, scope/capability, validation, outcome, policy, baseline and event contracts. Include stable IDs, hashes, role and dependency checks.
- Consolidate registry/context compilation. Store context, architecture, strategy, plan and decisions beside the application. Support arbitrary project identities and isolated roots; no hardcoded task IDs in the new path.
- Introduce durable generic execution state and projections. Preserve legacy records read-only; provide additive migration or explicit compatibility adapters. Historical validity must not depend on current application bytes.
- Extract API/service boundaries in the existing modular monolith. Keep SQLite/local supervisor. Add tests for invalid plans, cycles, path escapes, cross-project access, stale revisions and receipt tampering.

Exit: two different sanitized project plans can be registered and compiled into role-specific eligible task assignments without changing ECC source; rejected scopes and dependencies are evidenced; predecessor/history retained. No claim of live dispatch until WP03.

## WP03 — General-purpose native engineering engine

**Purpose:** allow genuine Zed engineering work instead of fixed proposal grammar.

Scope:
- Extend the small Zed bridge with a versioned, capability-discoverable authorized task mode. Keep legacy smoke modes isolated. Validate workspace identity, task/session binding, permissions, allowed/protected paths, allowed commands and network scope; enforce in OS/runtime isolation, not prompt alone.
- Generalize native session create/prompt/status/cancel/restore, permission handling and event capture. Maintain durable ECC event cursors and explicit uncertainty. No automatic replay of unknown actions.
- Consolidate Python/native transport into explicit configuration/services rather than runpy/global monkeypatching. Preserve approved native message/tool interactions through live Router with egress, request/cost budgets, attribution and transport evidence. No substitute fake agent or alternate model provider.
- Execute an actual bounded multi-file engineering assignment on an unfamiliar disposable candidate using native file exploration and editing. Independently inspect final diff and verify protected-file and out-of-scope denials. Preserve genuine inference and native session identity.

Exit: native Zed edits more than one authorized file using real inference; scoped candidate and events recorded; protected changes, unauthorized egress and replay rejected; cancellation/restart disposition proven; existing smoke modes regressions pass. Provide compatible commits and build/install steps for both repositories.

## WP04 — Application runtime and generic browser toolkit

**Purpose:** run arbitrary authorized applications and expose reusable browser operations.

Scope:
- Application runtime contract: explicit approved argv-based install/build/start/test commands, working directory, environment allowlist, ports, health, dependency/service setup, isolated candidate and cleanup. Avoid unrestricted shell strings or host permissions.
- Consolidate real Playwright MCP into generic origin-scoped navigate, inspect/accessibility snapshot, click/fill/select/keyboard, wait/reload, screenshot, network/console and session operations. Manage test data/authentication privately and enforce origin/operation policy. Capture browser configuration and evidence.
- Add API testing primitives and narrowly authorized data/DB inspection contracts. Verify runtime teardown, timeouts and negative cases.
- Demonstrate against a different small local app with a UI and API. Native live agent directs real browser primitives rather than a predetermined fixture sequence; retain deterministic tests as regressions.

Exit: unfamiliar local app builds, launches, passes health, supports agent-directed browser navigation/interaction, captures actual evidence and stops cleanly. Unauthorized origins/commands/data access blocked. No qualification using a fake browser or simulated live inference.

## WP05 — Independent requirement-driven QA

**Purpose:** make validation independently reason about requirements and observed behavior.

Scope:
- Generate reviewer assignments from approved requirements, candidate identity and test strategy; use separate native sessions and read-only candidate access, with explicitly authorized test data writes.
- Combine deterministic regression tests with live agent-directed exploratory UI/API and applicable DB observations. Verify persistence, error/edge cases and cross-layer evidence rather than accept agent assertions.
- Generalize findings schema (requirement, expected/actual, reproduction, severity, source/evidence, uncertainty); require coverage, corroboration and explicit pass/fail/inconclusive. JEV advisory may assess evidence but cannot override failed tests.
- Store validated test artifacts and requirements coverage as reusable project evidence. Prevent same-session review, fabricated evidence or mutation of producer artifacts.

Exit: independent live reviewer validates an unfamiliar workflow, detects a real independently verifiable failing behavior or exercises a deliberately seeded non-mocked defect in a disposable fixture, returns actionable evidence, and blocks acceptance on failed/uncertain requirements. Actual checks and evidence retained. A seeded defect is a test fixture, never falsely represented as a naturally discovered production defect.

## WP06 — Autonomous orchestration and bounded correction

**Purpose:** eliminate manual coordination inside an authorized phase.

Scope:
- Evolve existing orchestration into a durable, project-scoped task scheduler: dependencies, eligible work, leases/locks, state transitions, intent before side effects, work assignment and evidence-driven progression.
- One explicit phase authorization binds plan revision, allowed capabilities, model budget, time/attempt limits, candidate scope and escalation policy. Internal implementation, validation and correction gates remain enforced without manual clicks.
- Route failed findings to a distinct correction attempt; rebuild, rerun failed and regression checks, independently revalidate. Use actual native Zed and live inference. Enforce retry budgets, pause/stop, unknown-outcome reconciliation and exception escalation.
- Coordinate task artifacts and context across dependencies and restarts; preserve prior attempts. Implement the minimal API needed for phase start/status/stop and acceptance-ready projection.

Exit: one authorization drives multiple dependent tasks automatically, detects/corrects a genuine defect in a test application with real code change, retests and independently validates, produces an acceptance-ready phase report; no routine manual gate actions. Exhaustion, interruptions and uncertainty block/route correctly. Do not auto-promote before policy/owner acceptance.

## WP07 — Reusable promotion, acceptance and recovery

**Purpose:** unify initial/successor baseline lifecycle for arbitrary projects and revisions.

Scope:
- Generalize candidate manifest, verified approval, durable recovery, atomic/transactional source promotion (including safe multi-file behavior), permission preservation, post-promotion verification and isolated restoration. Reuse qualified primitives; handle partial/mixed trees conservatively.
- Bind acceptance to exact candidate, requirement coverage, phase authorization, predecessor and current tree. One explicit owner phase acceptance authorizes the specified local promotion and verification sequence; production remains separate. No silent acceptance or replay.
- Generalize historical archive verification using stored identities and hashes; retain legacy records without rewriting.
- Register new baseline, mark completed tasks/requirements/phase, prepare next eligible phase based on plan, preserve recovery lineage.

Exit: accept an independently verified multi-file candidate, verify actual registered application, prove isolated rollback, register revision N and compile a dependent phase without hardcoded identities or ECC source edits. Tamper, unexpected drift, partial promotion, restart and rollback tests pass. Actual registered rollback only with separately authorized policy.

## WP08 — Product-owner workspace and operational UX

**Purpose:** deliver the experience specified in TARGET_USER_EXPERIENCE.md.

Scope:
- Project create/import, context/architecture/strategy/requirements navigation, plan/phase/task view, readiness and scope review.
- Start Phase, pause/stop, live task/agent/application progress, actual browser preview and evidence links, findings/correction state, usage/cost (unknown is unknown), decisions and blocker resolution.
- Acceptance report, candidate preview, review changes, request changes, accept and continue. Meaningful owner decisions only; fingerprints and internal gates enforced behind the UI. Qualification lab, Router, engine diagnostics, historical receipts and browser settings remain accessible under advanced inspection/admin.
- Verify UI end-to-end with real browser and accessibility checks; distinguish pending/failed/unqualified states. No fake data presented as live.

Exit: product owner can import, review, start, monitor, resolve a blocker if needed and accept a phase entirely in ECC without shell commands, manual prompts or routine engineering gate authorization.

## WP09 — Unfamiliar multi-phase application demonstration

**Purpose:** prove ECC is reusable, not specialized to its qualification app.

Scope:
- Choose an application plan not embedded in controller code (e.g., a property-management slice with UI, API, persistence and authorization). Register its complete plan and context with at least two dependent phases, multiple tasks, test criteria and an actual correction opportunity.
- Run genuine native Zed, live Router, actual browser/API/DB checks, independent validation, correction, phase acceptance, promotion, rollback qualification and subsequent phase from the new baseline.
- Record actual intervention counts, usage, coverage, evidence, exceptions and elapsed execution. No application-specific changes to ECC to pass. If generalized defects appear, fix the reusable system and requalify; do not hide work as manual application changes.

Exit: two dependent phases delivered from an unfamiliar plan with real evidence, zero routine prompts, terminal commands, agent/model starts, QA coordination or gate approvals. Meaningful owner choices/acceptance allowed. Any missing criterion remains open and blocks completion.

## WP10 — Resilience, multi-project isolation and completion audit

**Purpose:** establish reproducible product acceptance, not merely one happy path.

Scope:
- Register multiple separate projects, verify isolation of workspaces, secrets, policies, state, evidence, candidate and baseline lineage. Concurrency may be safely serialized; no cross-project contamination.
- Exercise controller restart, native session loss/restore, Router outage, uncertain request, process/browser failure, budget exhaustion, failed validation and safe recovery. Distinguish known outcomes from uncertainty; no automatic replay.
- Clean install from pinned repository commits, complete deterministic suite, actual live qualification reports, documentation, operational/security review (including secret scan and least privilege), explicit limitations and compatibility.
- Perform a fresh dated audit against every Definition of Complete row, cite observed evidence, gaps and intervention count; obtain owner product acceptance.

Exit: all product acceptance criteria demonstrated or explicitly remain incomplete; no claim of production deployment authority. The product is complete only when the target user experience is actually reproducible.

## Change control
Use STATE.json and handoffs for status. Update roadmap only when scope/dependency changes are explicitly justified; retain audit history and product guardrails. Work-package completion is evidence-driven, not version-number-driven.
