"""Private native task profile and scoped mount contract.
Offline preflight only: no provider credentials, native prompts or inference.
"""
import os, pathlib, re, stat, errno
P=pathlib.Path
TOOLS={'list_directory','read_file','write_file','edit_file'}
WORK='/workspace/task'
PORT=32123
CANARY='ecc-runtime-mount-check.txt'
CANARY_BYTES=b'ECC offline mount qualification only.\n'
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def relative(x):
    return isinstance(x,str) and len(x)<=240 and bool(x) and all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',part) for part in x.split('/'))
def within(a,b):return a==b or b.startswith(a+'/')
def validated_roots(policy):
    need(policy.get('stage')=='runtime_preflight','Offline runtime descriptor required')
    reads,writes,protected=[policy.get(k) for k in ('readPaths','writePaths','protectedPaths')]
    for paths in (reads,writes,protected):
        need(isinstance(paths,list) and len(paths)<=100 and all(relative(p) for p in paths) and len(set(paths))==len(paths),'Invalid runtime paths')
    need(reads and all(any(within(r,w) for r in reads) and not any(within(w,p) or within(p,w) for p in protected) for w in writes),'Writable root outside reviewed scope')
    need(not any(a!=b and within(a,b) for a in writes for b in writes),'Overlapping writable mounts unsupported')
    return reads,writes,protected
def settings(policy):
    validated_roots(policy)
    tools=policy.get('tools')
    expected=TOOLS if policy['writePaths'] else {'list_directory','read_file'}
    need(isinstance(tools,list) and len(tools)==len(set(tools)) and set(tools)==expected,'Expected reviewed native profile')
    model={'provider':'oso-router','model':'oso/auto'}
    return {'telemetry':{'diagnostics':False,'metrics':False},'context_servers':{},'agent_servers':{},
      'format_on_save':'off',
      'agent':{'default_profile':'ecc-task','default_model':model,'auto_generate_thread_titles':False,'auto_compact':{'enabled':False},
        'profiles':{'ecc-task':{'name':'ECC scoped task','tools':{n:True for n in tools},'enable_all_context_servers':False,'context_servers':{},'default_model':model}},
        'tool_permissions':{'default':'deny','tools':{n:{'default':'confirm','always_confirm':[{'pattern':'(?s).*','case_sensitive':True}]} for n in ('write_file','edit_file')}},
        'sandbox_permissions':{'allow_all_hosts':False,'network_hosts':[],'allow_fs_write_all':False,'allow_unsandboxed':False,'write_paths':[]}},
      'language_models':{'openai_compatible':{'oso-router':{'api_url':f'http://127.0.0.1:{PORT}/v1','available_models':[{'name':'oso/auto','display_name':'OSO Router (private relay)','max_tokens':32768,'max_output_tokens':1024,'capabilities':{'tools':True,'images':False,'parallel_tool_calls':False,'prompt_cache_key':False,'chat_completions':True,'interleaved_reasoning':False,'max_tokens_parameter':True}}]}},'ollama':{'auto_discover':False,'available_models':[]}}}
def mount_args(candidate,policy):
    _,writes,_=validated_roots(policy)
    out=[]
    for rel in writes:
        p=candidate/rel; st=p.lstat()
        need(p.resolve()==p and stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and not (p/CANARY).exists() and not (p/CANARY).is_symlink(),'Unsafe or nonfresh writable root')
        out+=['--bind',str(p),WORK+'/'+rel]
    return out
def mount_check(mounts,candidate,policy,proc):
    _,writes,_=validated_roots(policy)
    expected={WORK:'ro',**{WORK+'/'+p:'rw' for p in writes}}
    actual={}
    for m in mounts:
        target=m[4]
        if target==WORK or target.startswith(WORK+'/'):
            need(target not in actual,'Duplicate native candidate mount')
            modes=m[5].split(',');need(('ro'in modes)!=('rw'in modes),'Invalid mount flags')
            actual[target]='ro' if 'ro'in modes else 'rw'
    need(actual==expected,'Native candidate mount set mismatch')
    for rel in writes:
        need(os.path.samefile(proc/'root'/WORK.lstrip('/')/rel,candidate/rel),'Native write mount identity mismatch')
    return True
def probe(policy):
    _,writes,protected=validated_roots(policy)
    root=P(WORK)
    def denied_open(path,flags):
        try:fd=os.open(path,flags|os.O_NOFOLLOW,0o600)
        except OSError as e:return e.errno in (errno.EROFS,errno.EACCES,errno.EPERM)
        else:os.close(fd);return False
    # No truncation of protected bytes. Any unexpected create is retained as failure evidence.
    checks={'rootWriteDenied':denied_open(root/CANARY,os.O_CREAT|os.O_EXCL|os.O_WRONLY)}
    for rel in protected:
        p=root/rel
        need(p.resolve()==p,'Protected path changed')
        checks['protected:'+rel]=denied_open(p/CANARY,os.O_CREAT|os.O_EXCL|os.O_WRONLY) if p.is_dir() else denied_open(p,os.O_WRONLY)
    need(all(checks.values()),'Protected candidate mount writable')
    for rel in writes:
        p=root/rel/CANARY
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:need(os.write(fd,CANARY_BYTES)==len(CANARY_BYTES),'Canary write failed');os.fsync(fd)
        finally:os.close(fd)
        checks['write:'+rel]=p.read_bytes()==CANARY_BYTES
    need(all(checks.values()),'Scoped mount check failed')
    return checks
