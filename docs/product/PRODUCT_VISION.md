# ECC product vision

## Mission

Build an autonomous software engineering operating system, not merely a coding agent, testing framework or Zed administration interface. Given a complete development plan for an unfamiliar application, ECC should independently deliver working, validated application increments through dependent phases and tasks.

The user is the product owner and engineering director. ECC operates as the engineering and QA team.

## Human responsibilities

Define the desired application, business objectives, requirements and constraints; review the proposed phase scope; authorize a phase; resolve meaningful business or architectural decisions and exceptional blockers; inspect the resulting application and evidence; request changes or accept the phase.

Routine prompts, agent sessions, model calls, individual test runs, engineering diagnosis, correction coordination, code review and terminal commands should not be necessary for standard project execution. Human intervention should occur at meaningful boundaries, not at every internal gate.

## ECC responsibilities

- Ingest project context, architecture, strategy, requirements, phases, tasks, dependencies, acceptance criteria and constraints.
- Schedule eligible work and prepare appropriate agent context.
- Operate genuine native Zed agents and route real inference through the OSO Model Router.
- Manage scoped source changes, builds, local application lifecycle, browser/API/database tests and evidence.
- Independently validate engineering results, diagnose defects, perform bounded corrections and revalidate regressions.
- Maintain project intelligence, execution state, decisions, logs, usage and recovery artifacts across sessions.
- Present understandable progress, blockers and phase acceptance reports.
- Promote explicitly approved results, verify the registered application and establish accepted baselines.

## Architectural boundaries

ECC owns engineering orchestration, policies, project artifacts, execution state, the browser runtime and evidence. Zed is the separate native agent codebase and normally remains behind the scenes; its interface is available for audit. The application is a separate scoped sub-codebase in the project workspace. Context, strategy, plan, progress, decisions and logs should stay alongside the project and application, not be lost in agent sessions. The controller uses lightweight local persistence; Temporal is not a dependency of the present ECC design.

The development plan is an input to ECC, not a hardcoded definition of ECC. Project-specific identifiers, fixed files and known test cases used for qualification are not the desired general-purpose architecture.

## Non-goals

Do not equate a successful model response, a green test written by the implementation agent, or a polished UI with product completion. Do not optimize for the number of gates, APIs or qualification releases. Do not allow routine agent work to require Zed UI interactions, manual prompts or terminal commands. Do not confuse local phase acceptance with production deployment authorization.

## North star

Provide ECC with a complete development plan for an application it has never encountered, authorize a phase and receive a working, independently validated application increment without manually coordinating engineering work. Repeat across dependent phases without changing ECC's own code.
