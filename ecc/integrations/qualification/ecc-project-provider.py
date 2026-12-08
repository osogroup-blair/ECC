"""Project-specific host transport observation. No inference implementation or fallback."""
import errno, http.client, json, os, re, socket, ssl, urllib.error, urllib.parse

def timeout_seconds(value=None):
    value=os.environ.get('ECC_PROJECT_PROVIDER_TIMEOUT_SECONDS','120') if value is None else value
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{2,3}',value) or not 30<=int(value)<=180:
        raise ValueError('ECC_PROJECT_PROVIDER_TIMEOUT_SECONDS must be an integer from 30 to 180')
    return int(value)

def project_routing(seconds):
    # The last gateway timeout was ~125 s. Leave room for network/proxy response.
    if type(seconds) is not int or not 30<=seconds<=180: raise ValueError('Invalid project socket timeout')
    return {'max_latency_ms': min(100,seconds-10)*1000,'max_attempts':3}

def classify(exc):
    # Never return exception text: it may contain provider data or credentials.
    if isinstance(exc,urllib.error.HTTPError): return 'http_error'
    if isinstance(exc,urllib.error.URLError) and isinstance(exc.reason,BaseException): return classify(exc.reason)
    if isinstance(exc,socket.gaierror): return 'dns'
    if isinstance(exc,ssl.SSLError): return 'tls'
    if isinstance(exc,TimeoutError): return 'timeout'
    if isinstance(exc,(ConnectionError,http.client.RemoteDisconnected)) or isinstance(exc,OSError) and exc.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.ECONNREFUSED,errno.ECONNRESET,errno.EPIPE): return 'connection'
    if isinstance(exc,(json.JSONDecodeError,UnicodeDecodeError,http.client.HTTPException)) or isinstance(exc,RuntimeError) and str(exc) in ('Provider status','Provider response size'): return 'invalid_response'
    return 'unknown'

def relay_source(source,seconds):
    # Exact qualified relay template; fail closed if the companion changes.
    if source.count('settimeout(70)')!=2: raise RuntimeError('Unexpected isolated relay timeout template')
    result=source.replace('settimeout(70)',f'settimeout({seconds+30})')
    compile(result,'<isolated-project-supervisor>','exec');return result

def tls_probe(endpoint,seconds=10):
    u=urllib.parse.urlsplit(endpoint)
    if u.scheme!='https' or u.hostname!='models.oso.group' or u.port not in (None,443) or u.username or u.password or u.path!='/v1/chat/completions': raise RuntimeError('Unexpected router endpoint')
    # No HTTP request, authentication, prompt, model selection or inference.
    with socket.create_connection((u.hostname,443),timeout=seconds) as raw:
        with ssl.create_default_context().wrap_socket(raw,server_hostname=u.hostname) as conn:
            return conn.version()

class ObservedOpener:
    # Wrap the already-authorized central transport's actual opener. No bypass of its ledger.
    def __init__(self,inner,emit): self.inner=inner;self.emit=emit;self.sequence=None
    def open(self,request,timeout):
        if self.sequence not in (1,2): raise RuntimeError('Unknown project transport sequence')
        self.emit('provider_wait_'+str(self.sequence))
        response=self.inner.open(request,timeout=timeout)
        self.emit('provider_headers_'+str(self.sequence))
        return response


TASK_TYPES={'validation':'engineering_review','implementation':'engineering_implementation','correction':'engineering_correction'}
def engineering_request(envelope, intent, session, role, sequence, correlation, seconds):
    """Only trusted host context is used; native request metadata never forwarded."""
    prep=intent['preparation']; task=prep['task']['id']; phase=prep['phase']['id']; project=prep['project']['id']
    if role not in TASK_TYPES or project!='qualification-app' or phase!='01' or task!=('T02' if role=='validation' else 'T01') or sequence not in (1,2): raise ValueError('Invalid engineering context')
    assignment=intent.get('validationPreparationFingerprint') if role=='validation' else intent.get('correctionContextFingerprint',intent['baseline']['preparationFingerprint'])
    if not isinstance(assignment,str) or not re.fullmatch('[0-9a-f]{64}',assignment):raise ValueError('Invalid assignment identity')
    task_type=TASK_TYPES[role] if sequence==1 else 'agent_continuation'
    result=dict(envelope, metadata={'request_id':correlation,'project_id':project,'execution_id':intent['runId'],'phase_id':phase,'task_id':task,'assignment_id':assignment,'agent':role,'conversation_id':session,'task_type':task_type},routing={**project_routing(seconds),'task_type':task_type})
    if sequence==1:
        result['parallel_tool_calls']=False
        mode=os.environ.get('ECC_PROJECT_TOOL_CHOICE','required')
        if mode not in ('required','named'):raise ValueError('Invalid tool choice configuration')
        if mode=='named': result['tool_choice']={'type':'function','function':{'name':result['tools'][0]['function']['name']}}
        effort=os.environ.get('ECC_PROJECT_REASONING_EFFORT','')
        if effort not in ('','low','medium','high'):raise ValueError('Invalid reasoning configuration')
        if effort:result['reasoning_effort']=effort
        if role=='validation':
            tokens=os.environ.get('ECC_PROJECT_REVIEW_MAX_TOKENS','4096')
            if not re.fullmatch('[0-9]{3,5}',tokens) or not 1024<=int(tokens)<=8192:raise ValueError('Invalid review output allowance')
            result['max_tokens']=int(tokens)
    else: result['max_tokens']=512
    return result

# Exact known error codes only. Do not log raw provider error messages or arbitrary strings.
ERROR_CODES={'request_deadline_exceeded','attempt_limit_exceeded','tool_protocol_invalid','invalid_request','unsupported_capability','request_cancelled','unproductive_completion','rate_limited','timeout','authentication_error','forbidden','provider_unavailable','routing_failed','unknown_provider_error'}
ERROR_STAGES={'validation','execution','response_validation','provider_attempt','provider_first_token','admission_or_provider','routing','authentication','authorization','unknown'}
def structured_error(exc):
    try:
        raw=exc.read(16385)
        if len(raw)>16384:return None
        e=json.loads(raw).get('error',{})
        code=e.get('code');stage=e.get('stage');category=e.get('category');retryable=e.get('retryable')
        if code not in ERROR_CODES:return None
        return {'code':code,'stage':stage if stage in ERROR_STAGES else 'unknown','category':category if category in ERROR_CODES else 'unknown','retryable':retryable if type(retryable) is bool else None}
    except Exception:return None

def review_schema():
    ref={'type':'object','properties':{'path':{'type':'string'},'lineStart':{'type':'integer','minimum':1},'lineEnd':{'type':'integer','minimum':1}},'required':['path','lineStart','lineEnd'],'additionalProperties':False}
    narrative={'summary':{'type':'string'},'evidence':{'type':'string'},'sourceReferences':{'type':'array','items':ref},'testReferences':{'type':'array','items':{'type':'string'}}}
    def obj(props):return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
    finding=obj(dict(narrative,requirement={'type':'string','enum':['R01','R02','R03','R04','R05']},verdict={'type':'string','enum':['pass','fail','uncertain']}))
    return obj({'schemaVersion':{'type':'string','const':'2.0'},'findings':{'type':'array','items':finding,'minItems':5,'maxItems':5},'observations':{'type':'array','items':obj(narrative)}})
