# Reusable ChatGPT project prompt

Paste the following in a new thread in the ECC ChatGPT Project. It is intentionally stable across work packages.

---

Continue development of the Engineering Control Center (ECC) from its authoritative GitHub state.

Repositories:
- https://github.com/osogroup-blair/ECC (main)
- https://github.com/osogroup-blair/zed-ecc (ecc/main)

First use the GitHub connector to read ECC docs/delivery/STATE.json, ROADMAP.md, WORK_PACKAGE_PROTOCOL.md, the latest referenced handoff(s), docs/product/PRODUCT_VISION.md, TARGET_USER_EXPERIENCE.md, DEFINITION_OF_COMPLETE.md, CURRENT_STATE_AND_GAPS.md, docs/engineering/ENGINEERING_GUARDRAILS.md and the dated architectural audit in docs/audit/. Inspect current commits and relevant source in both repos. Do not rely on previous ChatGPT conversations or assume the installed version matches GitHub.

Determine the next eligible work package from the actual state and dependency gates. If previous work is awaiting application or live qualification, reconcile it first using actual evidence I supply, or give me the exact remaining command/report request. Do not repeat qualified work or start the next package prematurely.

For the active package, complete a substantial coherent implementation increment now, including source changes, tests, documentation and a durable handoff. Reuse and generalize the existing ECC foundation rather than inventing new application-specific gates. Keep the Zed fork small, use native Zed and the live OSO Model Router for every inference-dependent qualification, and use real Playwright for browser qualification. No simulated inference, fake live evidence, automatic replay of uncertain operations, unauthorized production changes or exposure of private runtime data. Deterministic non-inference tests may run locally. Preserve historical evidence, accepted baselines and the existing installed system.

Follow WORK_PACKAGE_PROTOCOL.md. Use scoped work branches unless I explicitly authorize direct commits. Deliver actual changed/new source files and explicit deletions, preferably as a downloadable patch/ZIP with base and result commits, or as committed Git branches with exact commands if artifact generation is unavailable. Include exact apply/build/test/start commands for my local paths, rollback instructions, real test results, outstanding qualification and limitations. Do not just provide a plan. Do not say work is completed when it is only implemented or awaiting installed testing.

Local ECC source: /srv/lab/Applications/boilerplates/ecc
Historical installed ECC: /srv/lab/Applications/boilerplates/ecc-v1-alpha1
Native Zed source: /srv/lab/Applications/zed-ecc

Record a handoff in docs/delivery/handoffs and propose/update STATE.json without overwriting concurrent changes. When the package's actual exit criteria are satisfied and owner acceptance is recorded where required, identify the next eligible work package and provide the same reusable continuation prompt. If not satisfied, state the exact blocker and next verification action. Do not promise to work in the background.

The product success measure is the target owner experience: import an unfamiliar development plan, start a phase once, ECC autonomously coordinates genuine native engineering, actual testing, independent QA and bounded correction, then I accept the verified result and continue to the next phase. Eliminate routine human engineering coordination, not safety checks.

Proceed with the next eligible work package.

---
