"""T03 live continuation projection. Never transports requests or generates model replies."""
import json,re

def need(ok,reason):
    if not ok:raise ValueError(reason)

def unique_json(text):
    def pairs(xs):
        d={}
        for k,v in xs:
            need(k not in d,'duplicate_json_key');d[k]=v
        return d
    return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('invalid_json_constant')))

def project_continuation(adapter,obj,challenge,schema,native_name,call,receipt):
    """Only actual native call/receipt lineage is accepted; host reconstructs outbound history."""
    need(isinstance(obj,dict) and isinstance(obj.get('messages'),list) and 1<=len(obj['messages'])<=80,'continuation_message_shape')
    msgs=obj['messages'];need(all(isinstance(m,dict) and m.get('role') in ('system','developer','user','assistant','tool') for m in msgs),'continuation_role')
    need(isinstance(call,dict) and isinstance(call.get('id'),str) and call.get('type')=='function' and call.get('function',{}).get('name')==native_name,'missing_host_call')
    need(isinstance(receipt,dict) and receipt.get('state')=='staged' and receipt.get('taskVerified') is False and isinstance(receipt.get('sha256'),str) and re.fullmatch(r'[a-f0-9]{64}',receipt['sha256']),'missing_host_receipt')
    selected,info=adapter['project']({**obj,'messages':[m for m in msgs if m['role'] not in ('assistant','tool')]},challenge,schema)
    need(info['selectedNativeTool']==native_name,'continuation_tool_identity')
    tools=[(j,m) for j,m in enumerate(msgs) if m['role']=='tool'];assistant=[(j,m) for j,m in enumerate(msgs) if m['role']=='assistant' and m.get('tool_calls')]
    need(len(tools)==len(assistant)==1,'continuation_history_count');j,t=tools[0];k,a=assistant[0];u=next(j for j,m in enumerate(msgs) if m['role']=='user');need(u<k<j,'continuation_history_order')
    calls=a['tool_calls'];need(isinstance(calls,list) and len(calls)==1 and isinstance(calls[0],dict),'continuation_call_count');c=calls[0];f=c.get('function');need(c.get('id')==call['id'] and c.get('type')=='function' and isinstance(f,dict) and f.get('name')==native_name,'continuation_call_identity')
    need(isinstance(f.get('arguments'),str) and unique_json(f['arguments'])==unique_json(call['function']['arguments']),'continuation_call_arguments')
    need(t.get('tool_call_id')==call['id'] and receipt['sha256'] in json.dumps(t.get('content'),ensure_ascii=False),'continuation_receipt_mismatch')
    # The original pinned driver independently checks durable dispatch state and tool receipt.
    # Only the actual observed call and result are supplied to it, never manufactured history.
    selected['messages'] += [a,t];info['continuationReceiptVerified']=True
    return selected,info

def verify_continuation(adapter,body,system,prompt,schema,profile,call,receipt_text):
    expected_call={**call,'function':{**call['function'],'name':'submit_solution'}}
    expected=[{'role':'system','content':system},{'role':'user','content':prompt},{'role':'assistant','content':None,'tool_calls':[expected_call]},{'role':'tool','tool_call_id':call['id'],'content':receipt_text}]
    need(isinstance(body,dict) and body.get('model')=='oso/auto' and body.get('stream') is False and body.get('messages')==expected,'canonical_continuation_context')
    ts=body.get('tools');need(isinstance(ts,list) and len(ts)==1 and ts[0].get('type')=='function' and ts[0].get('function',{}).get('name')=='submit_solution' and ts[0]['function'].get('parameters')==schema,'canonical_continuation_tool')
    need(body.get('tool_choice')=='none' and body.get('max_tokens')==profile['continuation']['maxTokens'] and body.get('routing')=={'task_type':profile['continuation']['taskType'],'max_latency_ms':profile['routerDeadlineMs'],'max_attempts':profile['maxAttempts']},'canonical_continuation_profile')
    need(set(body)=={'model','messages','tools','tool_choice','stream','max_tokens','routing'},'canonical_continuation_fields')
    return {'bodySha256':adapter['digest'](body),'model':body['model'],'tool':'submit_solution','toolChoice':'none','maxTokens':body['max_tokens'],'routing':body['routing'],'messages':4,'stream':False}
