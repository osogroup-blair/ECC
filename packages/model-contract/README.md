# Model Contract Qualification Lab (Alpha.7g.1-R3.2)

Independent of project execution: no candidate modifications, application egress, mock inference or acceptance authority. The lab uses the existing host-only Router key and fixed `https://models.oso.group/v1/chat/completions` transport. First run read-only qualification to establish the development environment and chat authorization. Each Run button asks for a new explicit bounded authorization. No scheduled test, model selection override, automatic retry, or replay is performed. The Router retains responsibility for permitted fallback and provider selection.

| Test | Purpose | Logical requests (maximum) |
| --- | --- | ---: |
| Q01 | exact text, no tools | 1 |
| Q02 | required simple tool, provider default reasoning | 1 |
| Q03 | named simple tool, provider default reasoning | 1 |
| Q04 | same simple named tool, low reasoning | 1 |
| Q05 | nested structured tool arguments, low reasoning | 1 |
| Q06 | exact tool submission, followed by a deterministic echo result and verified text continuation | 2 |
| Q07 | same five-requirement review schema as the project driver, invented source and observations; verify IDs, verdicts, exact source/check references, structure | 1 |
| Q08 | existing native T02 project workflow; link only, not executed or qualified by the lab | existing project authorization |

Q07 does not prove narrative quality or actual project correctness. Q04's local contract pass does not prove that a provider honored reasoning effort; retrieve terminal evidence and compare mapped controls, usage, finish reason and model. For Q02/Q03/Q04 comparison, compare the actual deployed provider/model, effective controls, and routing settings; the alias alone does not establish matched conditions. No performance improvement or adaptive activation is implied.

One lab run at a time; project and decision dispatch are blocked while it is active. Each run has its own immutable ID, bounded logical allowance, fresh correlated request IDs and conversation identity. SQLite stores exact request bytes and their hashes before dispatch. A lost connection or controller restart preserves the uncertain reservation, does not reissue it. Q06 dispatches the second request only after a valid first tool call and a matching stored response receipt. The known echo is ordinary deterministic tool execution, not simulated inference. Each request allows three Router attempts and requests a 100-second Router deadline; the lab's separate local transport deadline is 115 seconds. Q01/02/03/04/05/06/07 token allowances are 512/1024/1024/1024/2048/1024/4096; Q06 continuation is 512. No dollar budget is implied; all known attempt costs are partial unless the Router reports completeness.

Read-only terminal lookup is independent of project automatic polling, limited to eight refreshes per request and only after the lab run finishes. It verifies Router correlation and terminal record/attempt consistency. Read-only checks never trigger inference. Existing verified terminal receipts are not replaced by failed lookups. A conflicting terminal record is surfaced as such. Raw request and response bodies can be inspected locally; the downloadable JSON report intentionally excludes them, the key, application source, and prompts. The report shows the latest 40 runs, individual request states, effective controls as reported, model/attempt evidence, costs and hashes. All local fixture data and responses are retained in the existing protected SQLite runtime database in two additive tables, `model_contract_runs` and `model_contract_dispatch`. Do not upload the runtime database or credential file.

Development tests validate the parser against fixed examples, actual SQLite state and static transport rejection. They do not simulate provider execution or claim live qualification. Full controller and browser integration require the installed ECC runtime. Existing project inference defaults are unchanged; profile promotion is a separate R3.3 milestone after actual evidence review.
