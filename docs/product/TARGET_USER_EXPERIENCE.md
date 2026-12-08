# Target user experience

This is the desired product behavior, not a description of features already implemented.

## 1. Create a project

Open ECC, select New Project, enter a name and application workspace, and upload a development plan or import an existing project. ECC ingests business objectives, project context, architecture, strategy, requirements, phases, tasks, dependencies, acceptance criteria and constraints.

The user can inspect and adjust the imported plan before execution. Different plans should not require controller source changes.

## 2. Review the plan

The project workspace presents Overview, Context, Architecture, Strategy, Development Plan (phases and tasks), Live Execution, Application, Validation, Evidence, Decisions and Activity Log. Tasks expose objectives, requirements, dependencies, permitted scope and verification criteria. Show completed, active, eligible, blocked and pending work in context.

## 3. Start a phase

A phase review summarizes objectives, requirements, eligible tasks, dependencies, acceptance criteria, authorized source scope, local application execution, browser/API/database access, approved inference limits and bounded correction policy.

The user clicks Start Phase. This is the normal authorization to perform routine engineering within that phase's explicit boundaries. Internal safety checks remain enforced without requiring a separate human click for every agent session, model request or browser check.

## 4. Watch autonomous execution (optional)

ECC chooses the next eligible task, prepares context, launches a native Zed implementation agent, manages source changes in an isolated candidate and runs the application. ECC schedules an independent validation agent and captures its findings.

Show task progress, current activity, evidence, application preview, model usage and blockers. The user can inspect, pause or stop execution. Zed runs behind the scenes; opening Zed is optional for audit.

## 5. Operate the application like a human

ECC hosts a real Playwright browser, exposed to the agent through controlled tools/MCP. The agent reasons about what to inspect and interact with. ECC captures browser configuration, session state, screenshots, network and console activity, recordings where appropriate, and evidence.

Example workflow for a property management application:

| User action | Verification |
| --- | --- |
| Open application | Page loads and renders |
| Sign in | Authentication and session persistence |
| Navigate to Properties | Navigation and correct page |
| Click Create Property | Accessible form opens |
| Submit invalid data | Validation and error behavior |
| Submit valid data | Successful creation |
| Open the new record | Correct displayed information |
| Refresh | Persistence |
| Inspect API/database | Correct stored record |
| Edit property | Updates persist |
| Sign in as another role | Access restrictions |

The implementation agent's own test results are not sufficient for independent acceptance. QA must investigate unfamiliar flows and relevant edge cases, and reconcile browser, API and database evidence.

## 6. Correct defects automatically

If testing or independent validation identifies a defect, ECC diagnoses it using evidence, assigns a correction agent, rebuilds the candidate, reruns relevant and regression tests and obtains independent revalidation. Repeat within the phase's authorized budget. Escalate genuine blockers, exhausted correction budgets, permission changes and business or architectural decisions. Never silently replay an uncertain operation.

## 7. Review a completed phase

Present task completion, requirement coverage, functional and regression checks, discovered and corrected defects, unresolved findings, independent validation, recovery qualification, execution time, inference usage/cost and human interventions. The user can explore the working application, view changes, inspect evidence, request changes or accept the phase. Metrics must reflect real evidence; unknown cost is not zero.

The user reviews business outcomes rather than manually repeating QA.

## 8. Accept and continue

At the approved acceptance boundary, ECC prepares and verifies recovery, promotes the exact approved candidate, runs post-promotion checks and establishes an accepted local baseline. Preserve predecessor lineage, decisions, requirements, technical context and evidence. Subsequent phases consume the accepted baseline under a new authorized scope. Local acceptance does not authorize production deployment.

## Normal interaction budget

The owner provides the plan, starts the phase, answers meaningful decisions if needed and accepts the result. Routine implementation prompts, individual agent and model starts, terminal commands, manual QA, diagnosis, correction coordination and internal engineering gate approvals should be zero.

Illustrative flows and example application names are product-design examples, not measured qualification results.
