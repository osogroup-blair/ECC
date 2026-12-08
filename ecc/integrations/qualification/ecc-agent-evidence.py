"""Project agent evidence contract v2. No inference, writes or acceptance authority."""
import json, os
MAX_SUBMISSION_BYTES=256*1024
MAX_SUMMARY_CHARS=300
MAX_MCP_FRAME_BYTES=2*1024*1024
REQS=tuple(f'R0{i}' for i in range(1,6))
class ContractError(RuntimeError):
    def __init__(self,code): self.code=code;super().__init__('Review contract: '+code)
def need(ok,code):
    if not ok: raise ContractError(code)
def parse(raw):
    def unique(pairs):
        obj={}
        for k,v in pairs:
            need(k not in obj,'duplicate_key');obj[k]=v
        return obj
    try:return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ContractError('invalid_json')))
    except (ValueError,TypeError,RecursionError):raise ContractError('invalid_json') from None

def text(x):
    if not isinstance(x,str) or not x.strip():return False
    try:x.encode('utf-8')
    except UnicodeError:return False
    return True

def validate(raw,source_lines=None,checks=None):
    need(isinstance(raw,str),'submission_type')
    try:b=raw.encode('utf-8')
    except UnicodeError:raise ContractError('invalid_json') from None
    need(0<len(b)<=MAX_SUBMISSION_BYTES,'submission_size')
    obj=parse(raw);need(isinstance(obj,dict),'review_shape')
    legacy=set(obj)=={'findings'}
    need(legacy or (set(obj)=={'schemaVersion','findings','observations'} and obj['schemaVersion']=='2.0'),'review_shape')
    findings=obj['findings'];need(isinstance(findings,list) and len(findings)==len(REQS),'requirement_set')
    def narrative(f,expected):
        need(isinstance(f,dict) and set(f)==expected,'finding_shape')
        need(text(f['evidence']),'evidence_required')
        if legacy:return
        need(text(f['summary']),'summary_required')
        refs=f['sourceReferences'];tests=f['testReferences']
        need(isinstance(refs,list) and isinstance(tests,list),'reference_shape')
        for ref in refs:
            need(isinstance(ref,dict) and set(ref)=={'path','lineStart','lineEnd'} and text(ref['path']) and type(ref['lineStart']) is int and type(ref['lineEnd']) is int and 1<=ref['lineStart']<=ref['lineEnd'],'source_reference')
            if source_lines is not None:need(ref['path'] in source_lines and ref['lineEnd']<=source_lines[ref['path']],'source_reference')
        need(all(text(t) for t in tests) and len(set(tests))==len(tests),'test_reference')
        if checks is not None:need(all(t in checks for t in tests),'test_reference')
    fields={'evidence'} if legacy else {'evidence','summary','sourceReferences','testReferences'}
    for rid,f in zip(REQS,findings):
        narrative(f,fields|{'requirement','verdict'});need(f['requirement']==rid and f['verdict'] in ('pass','fail','uncertain'),'requirement_verdict')
    if not legacy:
        need(isinstance(obj['observations'],list),'observation_shape')
        for o in obj['observations']:narrative(o,fields)
    return b


def archive_provider_response(ev,seq,raw):
    """Store the bounded response exactly once, outside the agent workspace."""
    need(type(seq) is int and seq>0 and isinstance(raw,bytes) and 0<len(raw)<=MAX_SUBMISSION_BYTES,'submission_size')
    path=ev/f'provider-response-{seq}.json'
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    fd=os.open(ev,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
