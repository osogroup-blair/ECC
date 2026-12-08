# Engineering Control Center (ECC)

ECC is an autonomous software engineering operating system. It turns an application development plan into working, independently validated application increments, under product-owner direction and explicit engineering governance.

The product owner defines what to build, authorizes an engineering phase, resolves meaningful business decisions and accepts the result. ECC coordinates native Zed engineering agents, live OSO Model Router inference, application execution, real-browser testing, independent validation, defect correction, evidence, promotion and recovery.

## Product documentation

| Document | Purpose |
| --- | --- |
| [Product vision](docs/product/PRODUCT_VISION.md) | Mission, responsibilities, architectural boundaries and non-goals |
| [Target user experience](docs/product/TARGET_USER_EXPERIENCE.md) | End-to-end product-owner workflow |
| [Definition of complete](docs/product/DEFINITION_OF_COMPLETE.md) | Observable product acceptance criteria |
| [Current state and gaps](docs/product/CURRENT_STATE_AND_GAPS.md) | Evidence-based maturity assessment as of December 8, 2026 |
| [Engineering guardrails](docs/engineering/ENGINEERING_GUARDRAILS.md) | Rules for safe, genuine and repeatable execution |

## Architecture audit and delivery

| Document | Purpose |
| --- | --- |
| [Architecture audit](docs/audit/README.md) | Point-in-time cross-repository findings and evidence |
| [Delivery control](docs/delivery/README.md) | Workflow for continuing ECC development across threads |
| [Roadmap](docs/delivery/ROADMAP.md) | Ten dependency-driven implementation work packages |
| [GitHub-first development](docs/delivery/GITHUB_DEVELOPMENT_WORKFLOW.md) | Permanent branch, local qualification and integration workflow |
| [Qualification protocol](docs/delivery/QUALIFICATION_PROTOCOL.md) | Exact source identity, evidence and report contract |
| [Current delivery state](docs/delivery/STATE.json) | Authoritative active package, status and outstanding verification |
| [New-thread prompt](docs/delivery/NEW_THREAD_PROMPT.md) | Reusable ChatGPT Project continuation instructions |

## Current state

As of December 8, 2026, Alpha.7g.6c has demonstrated the constrained Phase 02 qualification application's implementation, independent review, advisory assessment, controlled promotion, post-promotion verification and isolated rollback. The promoted candidate is verified but Baseline 003 is not yet accepted. General-purpose plan execution, autonomous orchestration, exploratory QA and autonomous correction remain incomplete.

The production goal is not to accumulate more project-specific gates. It is to eliminate routine human engineering coordination while preserving evidence and meaningful human decision boundaries.

## Repository boundaries

This repository is intended for ECC controller and UI source, reusable engineering workflows, tests and product documentation. The customized native Zed agent is maintained separately. Application source and its project artifacts may be co-located in the ECC working codebase under project-specific boundaries; credentials, live runtime state, private evidence, generated dependencies and local environment files must not be published here.

The Alpha.7g.6c controller source has been imported. The clean checkout is not yet independently runnable because required qualification inputs are missing. See the delivery state for the current work package and evidence disposition. The installed runtime is separate from GitHub source.
