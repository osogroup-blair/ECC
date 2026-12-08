// Binding is evidence of the bridge call, not the full upstream inference envelope.
import {verifyRouterLedger,PROMPT as LIVE_PROMPT} from './real-browser.mjs';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {sha,verifyArtifacts} from './state.mjs';
const need=(v,m)=>{if(!v)throw Error(m)};
const hash=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(x);
export const PROMPT="Use only ECC scoped MCP tools in this order: open_board, add_fixture_task, complete_fixture_task, reload_board, inspect_board, apply_approved_correction. Report the observed defect and correction result. ECC independently restarts and verifies the application. Do not use native file or terminal tools.";
export function installNativeBinding(db){db.exec(`CREATE TABLE IF NOT EXISTS native_binding_runs(run_id TEXT PRIMARY KEY REFERENCES runs(id));
CREATE TRIGGER IF NOT EXISTS native_binding_no_update BEFORE UPDATE ON native_binding_runs BEGIN SELECT RAISE(ABORT,'Immutable binding policy'); END;
CREATE TRIGGER IF NOT EXISTS native_binding_no_delete BEFORE DELETE ON native_binding_runs BEGIN SELECT RAISE(ABORT,'Immutable binding policy'); END;`)}
export function bindingRequired(db,id){installNativeBinding(db);return !!db.prepare('SELECT run_id FROM native_binding_runs WHERE run_id=?').get(id)}
export function bindingEnvelope(a){const c=JSON.parse(a.context_body);return {assignmentId:a.id,contextHash:a.context_hash,runId:a.run_id,taskId:a.task_id,driverPin:c.driverPin};}
export function verifyNativeBinding(dir,manifest,a){const files=verifyArtifacts(dir,manifest);need(files,'Native binding evidence invalid');const map=new Map(files.map(f=>[f.name,f.sha256]));const read=n=>{need(map.has(n),'Missing native binding evidence: '+n);const b=readFileSync(join(dir,n));need(sha(b)===map.get(n),'Changed native binding evidence');return JSON.parse(b)};
const live=JSON.parse(a.context_body).authorization?.maxBillableRequests===7;const prompt=live?LIVE_PROMPT:PROMPT;
const i=read('native/assignment-dispatch-intent.json'),r=read('native/assignment-dispatch-receipt.json'),q=read('native/qualification.json'),s=read('native/final-status.json'),events=read('native/events.json'),lineage=read('cycle/artifact-lineage.json'),plan=read('native/approved-plan.json');
if(live){const expected=['accessible_form','create_task','complete_task','reload_persistence','second_task_pending','blank_title_rejected','exactly_two_tasks'].sort().join(',');const base=read('baseline/baseline/acceptance.json'),final=read('cycle/corrected/acceptance.json');need(lineage.beforeSha256==='703b3b3e6dbe1130a996216d947cc2716f50abc63916e1a0a303cc05f2af82ef'&&lineage.afterSha256==='7af33c785fb62e159bb3378e0926253ee875a3c67169bdd55223963d9972cfe6'&&lineage.freshTestState===true&&[base,final].every(x=>x.assertions.map(c=>c.name).sort().join(',')===expected),'Real browser fixture or regression gate mismatch');need(q.realProvider===true&&q.requests===7,'Live qualification identity mismatch');}
for(const [k,v] of Object.entries(bindingEnvelope(a)))need(i[k]===v,'Native assignment binding mismatch: '+k);
need(i.kind===(live?'native_real_dispatch_intent':'native_mock_dispatch_intent')&&i.schemaVersion==='1.0'&&i.mockOnly===!live&&i.model==='oso-router/oso/auto'&&i.prompt===prompt&&i.promptSha256===sha(prompt)&&hash(i.inputArtifactSha256)&&i.inputArtifactSha256===lineage.beforeSha256,'Native prompt or input mismatch');
need(uuid(i.sessionId)&&typeof i.requestId==='string'&&i.requestId.length>0&&i.requestId.length<=200&&q.sessionId===i.sessionId&&q.requestId===i.requestId&&s.sessionId===i.sessionId&&s.requestId===i.requestId&&q.mockOnly===!live&&s.outcome?.state==='ended'&&s.hadError===false,'Native session mismatch');
need(Array.isArray(plan)&&plan[0]?.requestId===i.requestId&&plan[0]?.prompt===i.prompt,'Native plan mismatch');
need(r.intentSha256===map.get('native/assignment-dispatch-intent.json')&&r.sessionId===i.sessionId&&r.receipt?.accepted===true&&r.receipt.duplicate===false&&r.receipt.requestId===i.requestId,'Native prompt receipt mismatch');
need(Array.isArray(events)&&events.length>0&&events.every((e,j)=>e.sessionId===i.sessionId&&e.sequence===j+1)&&events.some(e=>e.requestId===i.requestId&&e.type==='activity.stopped'&&e.payload?.stopReason==='EndTurn'),'Native event lineage mismatch');
return {sessionId:i.sessionId,requestId:i.requestId,promptSha256:i.promptSha256,inputArtifactSha256:i.inputArtifactSha256,intentSha256:r.intentSha256,receiptSha256:map.get('native/assignment-dispatch-receipt.json'),mockOnly:!live,...(live?{router:verifyRouterLedger(read,map,i,s)}:{})};}
