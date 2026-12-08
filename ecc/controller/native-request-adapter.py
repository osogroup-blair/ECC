"""Native request contract inspection and projection, no transport or inference."""
import hashlib,json,re

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def need(ok,reason):
    if not ok:raise ValueError(reason)
# Explicit aliases only; do not select by suffix or normalized fuzzy matching.
ALIASES=frozenset(('submit_solution','ecc_engineering_submit_solution','ecc_engineering__submit_solution','mcp_ecc_engineering_submit_solution','mcp__ecc_engineering__submit_solution','mcp:ecc_engineering:submit_solution','ecc_engineering:submit_solution','ecc_engineering.submit_solution','mcp.ecc_engineering.submit_solution'))
def schema_contract(x):
    if not isinstance(x,dict):return x
    out={}
    for k,v in x.items():
        if k in ('description','title'):continue
        if k=='properties' and isinstance(v,dict):out[k]={name:schema_contract(sub) for name,sub in v.items()}
        elif k=='items' and isinstance(v,dict):out[k]=schema_contract(v)
        else:out[k]=v
    return out

def inspect(obj):
    if not isinstance(obj,dict):return {'shape':'not_object'}
    tools=obj.get('tools'); msgs=obj.get('messages');out={'toolListType':type(tools).__name__,'toolCount':len(tools) if isinstance(tools,list) else None,'tools':[], 'messageCount':len(msgs) if isinstance(msgs,list) else None,'messages':[],'modelMatches':obj.get('model')=='oso/auto','stream':obj.get('stream') is True}
    if isinstance(msgs,list):
        for m in msgs[:80]:
            if not isinstance(m,dict):out['messages'].append({'role':'invalid'});continue
            c=m.get('content');role=m.get('role');entry={'role':role if role in ('system','user','assistant','tool','developer') else 'other','contentType':type(c).__name__}
            if isinstance(c,list):entry['parts']=[{'type':p.get('type') if isinstance(p,dict) and p.get('type') in ('text','image_url','input_text','input_image') else 'other','textBytes':len(p['text'].encode()) if isinstance(p,dict) and isinstance(p.get('text'),str) else None,'textSha256':hashlib.sha256(p['text'].encode()).hexdigest() if isinstance(p,dict) and isinstance(p.get('text'),str) else None} for p in c[:20]]
            elif isinstance(c,str):entry.update(textBytes=len(c.encode()),textSha256=hashlib.sha256(c.encode()).hexdigest())
            out['messages'].append(entry)
    if isinstance(tools,list):
        for t in tools[:128]:
            f=t.get('function') if isinstance(t,dict) else None;n=f.get('name') if isinstance(f,dict) else None;p=f.get('parameters') if isinstance(f,dict) else None
            out['tools'].append({'name':n if isinstance(n,str) and re.fullmatch(r'[A-Za-z0-9_:.\-]{1,80}',n) else None,'type':'function' if isinstance(t,dict) and t.get('type')=='function' else 'other','schemaSha256':digest(p) if isinstance(p,dict) else None,'authorizedAlias':isinstance(n,str) and n in ALIASES})
    return out

def project(obj,challenge,expected_schema):
    """First-turn only. Preserve exact user challenge; discard extraneous tools/context.
    Native schemas never become outbound schemas. The pinned driver builds the body.
    """
    need(isinstance(obj,dict) and obj.get('model')=='oso/auto' and obj.get('stream') is True,'model_or_stream')
    msgs=obj.get('messages');need(isinstance(msgs,list) and 1<=len(msgs)<=80 and all(isinstance(m,dict) and m.get('role') in ('system','developer','user') for m in msgs),'first_turn_history')
    users=[m for m in msgs if m.get('role')=='user'];need(len(users)==1,'user_count');c=users[0].get('content')
    if isinstance(c,str):need(c==challenge,'prompt_mismatch')
    else:
        need(isinstance(c,list) and len(c) in (1,2) and all(isinstance(p,dict) and set(p)=={'type','text'} and p['type']=='text' and isinstance(p['text'],str) for p in c),'prompt_parts')
        need(c[0]['text']==challenge,'prompt_mismatch')
        if len(c)==2:need(0<len(c[1]['text'].encode())<=16384 and c[1]['text']!=challenge,'additional_context')
    tools=obj.get('tools');need(isinstance(tools,list) and 1<=len(tools)<=128,'tool_inventory_missing_or_invalid')
    candidates=[];names=set()
    for t in tools:
        need(isinstance(t,dict) and t.get('type')=='function' and isinstance(t.get('function'),dict),'tool_shape');f=t['function'];n=f.get('name');need(isinstance(n,str) and re.fullmatch(r'[A-Za-z0-9_:.\-]{1,80}',n) and n not in names,'tool_name_or_duplicate');names.add(n)
        if n in ALIASES:candidates.append(t)
    need(len(candidates)==1,'authorized_tool_missing_or_ambiguous');selected=candidates[0];f=selected['function'];need(isinstance(f.get('parameters'),dict) and schema_contract(f['parameters'])==schema_contract(expected_schema),'authorized_tool_schema_mismatch')
    clean={**obj,'messages':[{'role':'user','content':[{'type':'text','text':challenge}]}],'tools':[selected]}
    return clean,{'selectedNativeTool':f['name'],'excludedTools':len(tools)-1,'selectedSchemaSha256':digest(f['parameters']),'hostSchemaSha256':digest(expected_schema),'promptVerified':True}

def verify_canonical(body,system,prompt,schema,profile):
    need(isinstance(body,dict) and body.get('model')=='oso/auto' and body.get('stream') is False,'canonical_model_or_stream')
    need(body.get('messages')==[{'role':'system','content':system},{'role':'user','content':prompt}],'canonical_context')
    tools=body.get('tools');need(isinstance(tools,list) and len(tools)==1 and tools[0].get('type')=='function' and tools[0].get('function',{}).get('name')=='submit_solution' and tools[0]['function'].get('parameters')==schema,'canonical_tool')
    need(body.get('tool_choice')=='required' and body.get('max_tokens')==profile['initial']['maxTokens'] and body.get('parallel_tool_calls') is False and 'reasoning_effort' not in body,'canonical_profile')
    need(body.get('routing')=={'task_type':profile['initial']['taskType'],'max_latency_ms':profile['routerDeadlineMs'],'max_attempts':profile['maxAttempts']},'canonical_routing')
    need(set(body)=={'model','messages','tools','tool_choice','stream','max_tokens','routing','parallel_tool_calls'},'canonical_unexpected_fields')
    return {'bodySha256':digest(body),'model':body['model'],'tool':'submit_solution','toolChoice':body['tool_choice'],'maxTokens':body['max_tokens'],'routing':body['routing'],'messages':2,'stream':False}
