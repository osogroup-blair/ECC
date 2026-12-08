"""Intent-bound engineering attribution, preserving the qualified canonical request."""
import re
TASK_TYPES={'validation':'engineering_review','implementation':'engineering_implementation','correction':'engineering_correction'}
def engineering_request(envelope,intent,session,role,sequence,correlation,seconds):
    def need(ok,msg):
        if not ok: raise ValueError(msg)
    p=intent['profile']; stage=p['initial' if sequence==1 else 'continuation']
    need(sequence in (1,2) and role=='validation' and intent['taskId']=='T04' and p['role']==role and intent['contract']['phaseId']==intent['phaseId'] and any(t['id']==intent['taskId'] and t['role']==role for t in intent['contract']['tasks']), 'Invalid execution attribution')
    need(intent['authorization']=={'maxRequests':2,'allowProjectEgress':True,'mockFallback':False} and p['automaticReplay'] is False and p['socketTimeoutSeconds']==seconds,'Invalid execution policy')
    need(all(isinstance(intent[k],str) and re.fullmatch(r'[0-9a-f]{64}',intent[k]) for k in ('assignmentFingerprint','contractHash')), 'Invalid assignment identity')
    expected=TASK_TYPES[role] if sequence==1 else 'agent_continuation'
    need(stage['taskType']==expected and envelope.get('model')==p['model'] and envelope.get('stream') is False and envelope.get('tool_choice')==({'type':'function','function':{'name':'submit_review'}} if stage['toolChoice']=='named' else stage['toolChoice']) and envelope.get('max_tokens')==stage['maxTokens'] and envelope.get('routing')=={'task_type':expected,'max_latency_ms':p['routerDeadlineMs'],'max_attempts':p['maxAttempts']} and 'metadata' not in envelope and (envelope.get('reasoning_effort')==stage['reasoningEffort'] and ('reasoning_effort' in envelope)==(stage['reasoningEffort'] is not None)) and (sequence!=1 or envelope.get('parallel_tool_calls') is False),'Canonical profile mismatch')
    return dict(envelope,metadata={'request_id':correlation,'project_id':intent['projectId'],'execution_id':intent['runId'],'phase_id':intent['phaseId'],'task_id':intent['taskId'],'assignment_id':intent['assignmentFingerprint'],'agent':role,'conversation_id':session,'task_type':expected})
