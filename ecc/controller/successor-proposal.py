"""Bounded T03 proposal grammar. No inference or execution in this module."""
import json,re

def need(ok,msg):
    if not ok: raise ValueError(msg)
def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'Duplicate proposal key');d[k]=v
    return d

def validate_source(s):
    need(isinstance(s,str) and 0<len(s.encode())<=4096,'Proposal size')
    obj=json.loads(s,object_pairs_hook=unique)
    need(isinstance(obj,dict) and set(obj)=={'markup','script'} and all(isinstance(v,str) for v in obj.values()),'Proposal shape')
    markup,script=obj['markup'],obj['script']
    # Fixed safe HTML attribute vocabulary; the agent selects markup and event logic.
    need(re.fullmatch(r'<label for="character-count">(?:Character count|Characters)</label>\s*<output id="character-count" aria-live="polite">[0-9]{1,3}</output>',markup) is not None,'Counter markup outside permitted grammar')
    # A small expression grammar, never arbitrary script. Permit incorrect implementations
    # (e.g. UTF-16 length or missing input listener) so deterministic tests can expose them.
    q=lambda node:r'document\s*\.\s*querySelector\s*\(\s*[\'\"]#'+node+r'[\'\"]\s*\)'
    val=q('message')+r'\s*\.\s*value'
    expr=r'(?:Array\s*\.\s*from\s*\(\s*'+val+r'\s*\)\s*\.\s*length|\[\s*\.\.\.\s*'+val+r'\s*\]\s*\.\s*length|'+val+r'\s*\.\s*length|[0-9]{1,3})'
    pat=re.compile(r'\s*('+q('message')+'|'+q('clear')+r')\s*\.\s*addEventListener\s*\(\s*([\'\"])(input|click)\2\s*,\s*\(\s*\)\s*=>\s*\{\s*'+q('character-count')+r'\s*\.\s*textContent\s*=\s*'+expr+r'\s*;?\s*\}\s*\)\s*;\s*')
    pos=0;seen=set()
    while pos<len(script):
        m=pat.match(script,pos);need(m is not None,'Counter event outside permitted grammar');node='message' if '#message' in m[1] else 'clear';event=m[3];need((node,event) in {('message','input'),('clear','click')} and node not in seen,'Counter event target or duplicate');seen.add(node);pos=m.end()
    need(bool(seen),'No counter event submitted')
    return s.encode()

def apply(source,baseline):
    validate_source(source);obj=json.loads(source);need(baseline.count('</form>')==baseline.count('</script>')==1,'Ambiguous insertion points');need('id="character-count"' not in baseline,'Counter already exists');return baseline.replace('</form>',obj['markup']+'</form>').replace('</script>',obj['script']+'</script>')
