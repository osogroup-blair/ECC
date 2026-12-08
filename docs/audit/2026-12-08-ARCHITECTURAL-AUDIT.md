# ECC comprehensive architectural audit
Date: 2026-12-08

## 1. Scope and evidence
This is the retained architectural audit from the product-owner discussion. It is source-based, supplemented by installed qualification reports, not an exhaustive file-by-file audit, fresh live qualification, rebuild or security penetration test.

| Repository | Branch | Audited commit |
| --- | --- | --- |
| ECC | main | [72216f638792537544253bb468d46102fc6c9f3e](https://github.com/osogroup-blair/ECC/commit/72216f638792537544253bb468d46102fc6c9f3e) |
| Zed-ECC | ecc/main | [4390df9a23579a796848a7e5e8013bd9587f7262](https://github.com/osogroup-blair/zed-ecc/commit/4390df9a23579a796848a7e5e8013bd9587f7262) |

ECC Alpha.7g.6c. Both repositories were accessible and reported public during the audit. No source was modified in the audit. Governing product documents: [Product Vision](../product/PRODUCT_VISION.md), [Target User Experience](../product/TARGET_USER_EXPERIENCE.md), [Definition of Complete](../product/DEFINITION_OF_COMPLETE.md), [Engineering Guardrails](../engineering/ENGINEERING_GUARDRAILS.md).

## 2. Executive assessment
Retain both repositories, native Zed, SQLite, Model Router package, evidence, promotion and recovery mechanisms. Do not rebuild ECC or another coding agent. Consolidate the qualification-specific controller pathways into reusable services. ECC has a substantial demonstrated foundation but remains a controlled engineering qualification environment rather than a general-purpose autonomous engineering product.

The primary architectural debt is not missing individual capabilities but the embedding of those capabilities in fixed application identities, task contracts, known hashes, prompts and manually coordinated gates. Clean repository installation is blocked by missing assets. General-purpose orchestration, project isolation, exploratory testing, correction and product UX are incomplete. Production readiness is not established.

## 3. Zed-ECC
The comparison of [upstream 610ea4b8de to customized head](https://github.com/osogroup-blair/zed-ecc/compare/610ea4b8de...4390df9a23579a796848a7e5e8013bd9587f7262) reports seven commits ahead, zero behind, two changed files: 972 added lines in crates/zed/src/ecc_bridge/mod.rs and 14 in crates/zed/src/main.rs (986 additions). This small customization surface is worth retaining.

The [bridge](https://github.com/osogroup-blair/zed-ecc/blob/4390df9a23579a796848a7e5e8013bd9587f7262/crates/zed/src/ecc_bridge/mod.rs) directly uses NativeAgent, NativeAgentConnection, ThreadStore, Templates, native permission requests and AcpThread events. Its JSON-RPC capabilities include bridge.health/version, capabilities.list, workspace.inspect, session.create/inspect/prompt/status/cancel, model.list/select/current, permission.respond, events.read/subscribe, thread.archive, session.restore and archive-mode UI audit (thread.open_ui/ui_status). Availability depends on mode. Native history restoration uses load_session with the stored session ID and workspace association. Native session state belongs in Zed; project context, task state, cross-agent handoffs and durable events belong in ECC.

Limitations: [lines 127–210](https://github.com/osogroup-blair/zed-ecc/blob/4390df9a23579a796848a7e5e8013bd9587f7262/crates/zed/src/ecc_bridge/mod.rs#L127-L210) define smoke_permission_allowed, approved_plan, planned_file_matches and planned_permission_allowed. The smoke workspace is ecc-runtime-smoke/application/hello.txt. Planned mode supports two to eight predetermined new .txt files and exact content in ecc-plan-smoke. Permission grants are one-time and restricted to the current task; generic sandbox/subagent permissions are rejected. Prompt acceptance and restore behavior are constrained; the in-memory event journal is explicitly not durable. These are qualification policies, not a general engineering contract.

Retain JSON-RPC, native thread creation/restoration, identity, workspace checks, permission checks, event subscriptions and optional UI audit. Replace fixed task constraints in a new general mode with ECC-authorized validated task scopes, keeping historical smoke modes for regression. Preserve a small fork. No need for another agent or multiple engine adapters now.

## 4. ECC controller
- [orchestrator.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/orchestrator.mjs) and phase-lifecycle.mjs already implement plan approval, dependency validation, sequential task execution, adapter dispatch, evidence and interruption/checkpoint handling. But executable mode is scoped-qualification-v1; generic tasks accept native-browser-cycle and verify-native-evidence, and live plans are recognized by exact JSON equality. Evolve this foundation instead of inventing a second scheduler.
- [server.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/server.mjs) is about 64,000 characters and coordinates HTTP, storage, readiness, processes, routing, project operations and governance. Separate transport, domain services, orchestrator, adapters and storage inside a modular monolith. No microservices required.
- [project-context.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/project-context.mjs) fixes qualification-app Phase 01, known plan/requirements hashes and edit paths. [project-next-assignment.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/project-next-assignment.mjs) fixes qualification-app-phase02-character-counter-v1, T03/T04, R06–R09, eleven checks, four files and one editable HTML path. [project-successor-execution.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/project-successor-execution.mjs) binds the same task and specialized recovery keys.
- [successor-promoted-history.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/successor-promoted-history.mjs) binds particular completed UUIDs and hashes in source. Historical verification should be data-driven, independent of the currently registered tree.
- Parallel first-generation and successor implementation, validation, governance, promotion and verification paths are qualification history. Baseline acceptance currently fixed to the original project/phase, with Baseline 003 unaccepted. A reusable baseline chain must work for revision N without another controller release.

## 5. Engineering execution
Actual live native Zed inference was demonstrated. The Phase 02 native worker does not independently explore/edit arbitrary source: it instructs the model to submit markup and JS through a single proposal tool, then host-side grammar validation inserts known markup and script into the HTML file. See [successor-native-worker.py lines 102–127](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/successor-native-worker.py#L102-L127) and [successor-proposal.py](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/successor-proposal.py). Retain the constrained path as regression, not the general implementation model.

The worker uses runpy and replaces globals and State.dispatch/State.payload to extend pinned drivers. Replace runtime patching with explicit configuration and interfaces. ECC compiles task objectives/context, scopes tool capabilities, manages isolated candidates and verifies results; native Zed explores, edits and reasons. ECC should not implement a new source parser for every task. The live adapter should preserve authorized native messages and tools, rather than rebuild a fixed two-turn request every time. Never relax egress, permission or uncertainty safeguards merely to make a test pass.

## 6. Browser and application runtime
Existing real Playwright, browser MCP, console/network/screenshot capture, deterministic tests and rollback checks are valuable. [ecc-playwright-mcp.py](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/integrations/qualification/ecc-playwright-mcp.py) provides fixed operations open_board, add_fixture_task, complete_fixture_task, reload_board and inspect_board; real-browser.mjs defines a prescribed sequence and correction. successor-browser-checks.py and post-promotion/rollback scripts prove fixed checks. A synthetic native-browser driver is not live exploratory QA.

Generalize browser primitives: navigate scoped origin, accessibility/page inspection, element discovery, click/fill/select/keyboard, wait/reload, screenshot, network/console inspection and isolated sessions. Capture actual evidence. Distinguish deterministic regression from live agent-directed discovery of unfamiliar flows and edge cases; corroborate through API/DB when applicable. Create an application runtime contract for approved install/build/start/test commands, environment, health, ports, browser origins, process isolation and cleanup. Do not execute arbitrary plan shell strings without policy validation.

## 7. Project and context
[project-registry.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/project-registry.mjs) has source descriptors and snapshots with context, architecture, requirements, plan and source, but a bounded explicit file inventory and workspace application. [engineering-context.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/engineering-context.mjs) compiles role context but older architecture is marked not_bound; project-context adds another path. Consolidate. The project contract should place context, architecture, strategy, plan, decisions, progress and application beside each other; runtime data remains private. Compile tasks from arbitrary plan-defined IDs, requirements, dependencies, allowed/protected paths, capabilities, independent validation and bounded correction policies. A plan changes data, not controller code.

## 8. State, evidence and recovery
[state.mjs](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/state.mjs) uses SQLite WAL, FULL synchronous and foreign keys. execution-assignments, project-checkpoints, recovery, project-resolution and packages/execution-runtime implement receipts, checkpoints and bounded subprocess supervision. Retain SQLite and local modular monolith, not Temporal. Preserve immutable intents, source/candidate fingerprints, independent sessions, provider accounting, artifacts, approval and recovery manifests. Consolidate the domain: Project > PlanRevision > Phase > Task > Attempt > sessions, candidate, test runs, findings, correction, evidence. Baselines link predecessor, approved candidate, completed tasks, verified requirements, promotion, verification and recovery. Separate archived validity from current application drift. Never replay uncertain operations automatically.

Observed Alpha.7g.6c result: promoted application 11/11 functional checks; isolated Baseline 002 restoration seven accepted checks passed and exactly four new counter checks failed as expected; zero browser errors, sandbox enabled, servers stopped, registered source unchanged, receipt recorded. Baseline 003 eligible for acceptance preparation, not accepted. Actual registered rollback not performed.

## 9. Model Router
[packages/model-router](https://github.com/osogroup-blair/ECC/tree/72216f638792537544253bb468d46102fc6c9f3e/packages/model-router) already separates discovery, credential handling, contract, request policy, transport, accounting, adaptive routing, terminal lookup and diagnostics. Retain. Live inference, provider fallback, usage and JEV observed. [native-request-adapter.py lines 36–64](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/controller/native-request-adapter.py#L36-L64) filters to one approved tool and fixed canonical context. Generalize without bypassing policy, approved data scope, budgets, request correlation or uncertainty handling. JEV is advisory. Router server internals not audited.

## 10. UX
[ecc/web/index.html](https://github.com/osogroup-blair/ECC/blob/72216f638792537544253bb468d46102fc6c9f3e/ecc/web/index.html) exposes monitoring, agent inventory, source context preview, diagnostic exports, checkpoints, model-contract lab and individual gate controls. Useful as a qualification console, not the normal product-owner experience. Move machinery to advanced audit/admin. Normal navigation: Projects > Overview, Context, Architecture, Strategy, Development Plan (phases/tasks), Live Execution, Application, Validation, Decisions, Evidence, Acceptance. Admin: Engineering Engines, Model Router, Execution Policies, Browser Settings, Qualification Lab. One phase start and one acceptance (plus meaningful exceptions), not individual internal authorizations.

## 11. Target architecture
```text
Product UI and HTTP transport
   |
Domain services: project intelligence, plan, requirements,
decisions, policies, baselines and acceptance
   |
Durable orchestration: dependencies, assignment compilation,
dispatch, supervision, independent validation, bounded correction,
phase completion and exception escalation
   |                 |                 |
Agent adapter        Application       Validation runtime
   |                 runtime           browser/API/DB/regression
Native Zed-ECC
   |
OSO Model Router

Shared SQLite state, event ledger, context, candidate artifacts,
evidence, decisions, recovery and baseline lineage
```
Zed is the first engine, conceptually replaceable without losing project intelligence. Do not implement additional engines now.

## 12. Repository completeness
The source import deliberately excluded project/ runtime and local workspaces. Startup directly reads project/plans/native-browser-qualification.json and real-browser-qualification.json; both were confirmed missing (404). Other referenced plans include scoped-orchestration-qualification, real-model-qualification, review-correction-qualification and independent-review-qualification. Root application, project/registry and project/targets are copied by existing tests; fixtures exist under ecc/tests/fixtures/qualification-baseline but tests do not consistently use them. A clean clone is not independently runnable. The installed full regression suite is still outstanding; previous source-only missing-fixture failures were not a passing full suite. Make sanitized, versioned fixtures independent of installed runtime; document dependencies, compatibility pins and bootstrap. No private state or credentials in Git.

Both repositories were public at audit time. No confirmed credential exposure, but no complete secret scan. Owner should review visibility and scan history. Zed comparison by SHA succeeded; comparison by v1.30.2 tag returned 404, so verify tag availability. Do not assume tag exists remotely.

## 13. Product acceptance assessment
| Criterion | Status |
| --- | --- |
| Project independence | Not met |
| Plan ingestion | Partial |
| Autonomous task orchestration | Partial |
| Context management | Partial |
| Native engineering agent | Partial: genuine native constrained sessions |
| Model Router | Demonstrated in qualified scope |
| General-purpose application management | Not met |
| Autonomous browser operation | Partial |
| Requirement-driven testing | Partial |
| Independent validation | Partial: constrained |
| Autonomous correction | Partial: earlier constrained paths; general live loop unqualified |
| Persistent engineering state | Partial |
| Session continuity | Partial |
| Phase-level governance | Not met |
| Baseline recovery | Demonstrated in isolated qualified scope |
| Engineering evidence | Demonstrated in qualified scope |
| Complete owner UX | Not met |
| Multi-project execution | Not met |
| Multi-phase autonomous delivery | Not met |

Earlier approximate 40% overall maturity is a subjective estimate, not a measured completion fraction.

## 14. Disposition
Retain separate repositories, SQLite, native bridge, Router package, supervisor, evidence and recovery. Generalize registry, context, agent scope, app runtime and browser tools. Evolve orchestrator. Consolidate Python adapters and duplicate lifecycle/persistence pathways. Move fixed prompts, source grammar, hardcoded UUIDs and known test selectors into versioned qualification fixtures. Reorganize UI. Do not discard historical evidence or silently change acceptance authority.

## 15. Recommended direction
Close the verified Phase 02 with explicit local Baseline 003 acceptance, without another application-specific successor. Establish a reproducible repository and actual full test baseline. Define reusable project, plan, assignment, agent, application, browser, validation, execution policy, baseline and outcome contracts. Then use these to execute an unfamiliar application through dependent phases. The delivery roadmap is maintained separately.

## 16. Conclusion and limitations
Success is an unfamiliar development plan, registered without editing ECC, one Start Phase, genuine native implementation, real browser testing, independent review, real defect correction, one acceptance, verified baseline and continuation. Measure eliminated routine human coordination rather than additional qualification releases.

No rebuild, full installed suite, exhaustive review, live rerun or complete security audit was performed in this audit. The audit used selected critical source paths and complete Zed customization comparison. Repository completeness must be resolved before treating the GitHub checkout as a verified execution environment.
