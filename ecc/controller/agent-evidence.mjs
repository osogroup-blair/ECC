// Project evidence policy v2. Narrative limits are aggregate, never individual.
export const MAX_SUBMISSION_BYTES=256*1024,MAX_SUMMARY_CHARS=300;
const need=(ok,code)=>{if(!ok)throw Error('Review contract: '+code)};
const exact=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===[...keys].sort().join(',');
const text=x=>typeof x==='string'&&!!x.trim()&&!/[\uD800-\uDFFF]/u.test(x);
// JSON.parse does not report duplicate keys; independently inspect the valid JSON token stream.
function strictJSON(raw){let value;try{value=JSON.parse(raw)}catch{throw Error('Review contract: invalid_json')}
 let i=0;const ws=()=>{while(i<raw.length&&/[ \r\n\t]/.test(raw[i]))i++};
 function str(){const start=i++;while(i<raw.length){const c=raw[i++];if(c==='\\')i++;else if(c==='"')return JSON.parse(raw.slice(start,i));}throw Error('Review contract: invalid_json');}
 function walk(){ws();const c=raw[i];if(c==='{'){i++;ws();const seen=new Set();if(raw[i]==='}'){i++;return;}while(true){ws();const k=str();need(!seen.has(k),'duplicate_key');seen.add(k);ws();i++;walk();ws();if(raw[i++]==='}')return;}}else if(c==='['){i++;ws();if(raw[i]===']'){i++;return;}while(true){walk();ws();if(raw[i++]===']')return;}}else if(c==='"'){str();}else while(i<raw.length&&!/[,}\] \r\n\t]/.test(raw[i]))i++;}
 try{walk()}catch(e){if(e.message==='Review contract: duplicate_key')throw e;throw Error('Review contract: invalid_json')};return value;
}
export function summarize(s){const chars=[...s.replace(/\s+/gu,' ').trim()];return chars.length<=MAX_SUMMARY_CHARS?chars.join(''):chars.slice(0,MAX_SUMMARY_CHARS-1).join('')+'…';}
export function validateAgentReview(raw,{sourceLines=null,checks=null}={}){
 need(typeof raw==='string'&&Buffer.byteLength(raw)>0&&Buffer.byteLength(raw)<=MAX_SUBMISSION_BYTES,'submission_size');const obj=strictJSON(raw);
 const legacy=exact(obj,['findings']);need(legacy||(exact(obj,['schemaVersion','findings','observations'])&&obj.schemaVersion==='2.0'),'review_shape');need(Array.isArray(obj.findings)&&obj.findings.length===5,'requirement_set');
 const fields=legacy?['evidence']:['evidence','summary','sourceReferences','testReferences'];
 function narrative(f,keys){need(exact(f,keys),'finding_shape');need(text(f.evidence),'evidence_required');if(!legacy){need(text(f.summary),'summary_required');need(Array.isArray(f.sourceReferences)&&Array.isArray(f.testReferences),'reference_shape');for(const r of f.sourceReferences){need(exact(r,['path','lineStart','lineEnd'])&&text(r.path)&&Number.isSafeInteger(r.lineStart)&&Number.isSafeInteger(r.lineEnd)&&r.lineStart>=1&&r.lineEnd>=r.lineStart,'source_reference');if(sourceLines!==null)need(Object.hasOwn(sourceLines,r.path)&&r.lineEnd<=sourceLines[r.path],'source_reference');}need(f.testReferences.every(text)&&new Set(f.testReferences).size===f.testReferences.length,'test_reference');if(checks!==null)need(f.testReferences.every(t=>checks.includes(t)),'test_reference');}return {...f,summary:summarize(legacy?f.evidence:f.summary),sourceReferences:legacy?[]:f.sourceReferences,testReferences:legacy?[]:f.testReferences};}
 const findings=obj.findings.map((f,i)=>{const n=narrative(f,[...fields,'requirement','verdict']);need(f.requirement==='R0'+(i+1)&&['pass','fail','uncertain'].includes(f.verdict),'requirement_verdict');return n;});need(legacy||Array.isArray(obj.observations),'observation_shape');const observations=legacy?[]:obj.observations.map(o=>narrative(o,fields));return {format:legacy?'legacy_compact':'2.0',findings,observations};
}
