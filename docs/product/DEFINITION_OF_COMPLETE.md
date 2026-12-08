# Definition of complete

The main acceptance test is behavioral: supply an unfamiliar application development plan, authorize a phase, receive a working independently validated increment, accept it and continue through dependent phases without changing ECC source or manually coordinating engineering.

| Capability | Observable acceptance criterion |
| --- | --- |
| Project independence | Import and execute distinct plans without ECC source edits. |
| Plan ingestion | Preserve project context, strategy, architecture, requirements, tasks, phase dependencies and acceptance criteria in navigable form. |
| Task orchestration | Automatically select, prepare and execute eligible tasks; respect dependencies; stop on blockers. |
| Context management | Agents receive relevant current context without hand-written routine prompts; decisions and conventions survive sessions. |
| Native engineering | Genuine native Zed sessions are controlled from ECC; no routine Zed UI interaction. |
| Model integration | Actual inference uses the live OSO Model Router with authorized roles, budgets, usage accounting and evidence. |
| Application management | Build, launch, stop and inspect an unfamiliar scoped application. |
| Browser operation | Agents independently discover and navigate relevant UI workflows using a real browser. |
| Testing | Execute requirement-driven functional, integration, API, database, accessibility and regression checks as applicable. |
| Independent validation | A distinct reviewer verifies results against requirements using evidence independent of implementation claims. |
| Autonomous correction | Discover a genuine defect, diagnose, correct, rebuild, retest and independently revalidate within a bounded budget. |
| State | Persist consistent task, phase, application and project state. |
| Continuity | Preserve context and safely resume across agent sessions/controller restarts without replaying uncertain side effects. |
| Governance | One normal phase authorization; escalate substantive decisions; explicit acceptance and promotion policy. |
| Recovery | Preserve and verify accepted baselines; actually restore in an isolated workspace and verify behavior. |
| Evidence | Conclusions trace to inspectable source, browser/API/DB evidence, decisions and receipts. |
| User experience | Standard project execution is possible entirely through ECC, without terminal commands or manual coordination. |
| Project completion | Complete multiple dependent phases and deliver a working application; support multiple projects with isolated state. |

## End-to-end product demonstration

Use a new property-management application or another genuinely unfamiliar project, with data model, UI, APIs, authentication and persistence. Import the plan, review and start a phase. ECC implements multiple tasks, runs and explores the application, validates independently, corrects a real defect and presents the completed acceptance report. Accept, verify promotion and recovery, then execute a dependent phase against the new baseline.

Record actual outcomes, evidence and human intervention counts. Zero routine prompts, agent starts, model approvals, terminal commands, manual test coordination or routine defect diagnosis are expected. Meaningful product decisions and explicit phase acceptance are allowed.

## Completion discipline

Qualification of the small reference application establishes underlying mechanisms, not general-purpose product completion. A new release label or a passing fixed test suite is not sufficient. Do not claim completion based on simulated inference or invented evidence. Unqualified or deferred capabilities remain visible. The full installed regression suite must be assessed; source-only fixture failures are not evidence of a fully green installed system.
