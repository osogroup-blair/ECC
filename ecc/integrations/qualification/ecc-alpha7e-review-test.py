#!/usr/bin/env python3
"""Deterministic review schema and exact materialized input tests; no inference or simulated responses."""
import json, pathlib, runpy, tempfile, hashlib, os
P=pathlib.Path
m=runpy.run_path(str(P(__file__).with_name('ecc-alpha7e-review.py')))
validate=m['validate_source']; verify=m['verify_input']; good={'findings':[{'requirement':f'R0{i}','verdict':'pass','evidence':'Contract fixture'} for i in range(1,6)]}
def rejects(fn):
    try:fn()
    except (RuntimeError,ValueError,KeyError,TypeError):return
    raise AssertionError('Expected fail-closed rejection')
assert validate(json.dumps(good))==json.dumps(good).encode()
for b in [{'findings':[]},{'findings':list(reversed(good['findings']))},{**good,'accept':True}]: rejects(lambda:validate(json.dumps(b)))
rejects(lambda:validate('{"findings":[],"findings":'+json.dumps(good['findings'])+'}'))
with tempfile.TemporaryDirectory() as d:
    root=P(d); p=root/'input/application/src/index.html';p.parent.mkdir(parents=True);p.write_bytes(b'contract fixture');p.chmod(0o400);expected={'application/src/index.html':{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}}
    verify(root,expected);p.chmod(0o600);rejects(lambda:verify(root,expected));p.write_bytes(b'changed');p.chmod(0o400);rejects(lambda:verify(root,expected))
print('PASS deterministic review schema, duplicate key rejection and exact read-only copy integrity; no inference')

# Exact historical submission (user-supplied tool argument only); no inference or replay.
fixture=P(__file__).resolve().parents[2]/'tests/fixtures/alpha7e-rejected-review.json'
actual=fixture.read_text(); assert [len(f['evidence']) for f in json.loads(actual)['findings']]==[512,519,478,714,728]
assert validate(actual)==actual.encode()
E=m['EVIDENCE']; contract=E['validate']; v2={'schemaVersion':'2.0','findings':[dict(f,summary='UI summary',sourceReferences=[{'path':'application/src/index.html','lineStart':1,'lineEnd':1}],testReferences=['R01_health']) for f in good['findings']],'observations':[]}
lines={'application/src/index.html':1}; checks={'R01_health'}
# Full evidence beyond the former per-field and frame limits; summary length affects rendering only.
v2['findings'][0]['evidence']='Detailed evidence ü. '*5000;v2['findings'][0]['summary']='summary '*80
encoded=json.dumps(v2,ensure_ascii=False);assert len(encoded.encode())>65536;assert contract(encoded,lines,checks)==encoded.encode()
for field,value in [('sourceReferences',[{'path':'../../secrets','lineStart':1,'lineEnd':1}]),('sourceReferences',[{'path':'application/src/index.html','lineStart':1,'lineEnd':2}]),('testReferences',['invented-test']),('evidence',''),('verdict','approved')]:
    bad=json.loads(encoded);bad['findings'][0][field]=value;rejects(lambda:contract(json.dumps(bad,ensure_ascii=False),lines,checks))
bad=json.loads(encoded);bad['findings'][0]['evidence']='ü'*140000;rejects(lambda:contract(json.dumps(bad,ensure_ascii=False),lines,checks))
with tempfile.TemporaryDirectory() as d:
    p=P(d);raw=actual.encode();E['archive_provider_response'](p,1,raw);f=p/'provider-response-1.json';assert f.read_bytes()==raw and f.stat().st_mode&0o777==0o600
    try:E['archive_provider_response'](p,1,b'changed')
    except FileExistsError:pass
    else:raise AssertionError('Audit overwrite permitted')
    assert f.read_bytes()==raw
print('PASS actual rejected review regression, long Unicode evidence, checked references, aggregate limit, exclusive private audit archive; no inference')

# Controller-authorized ancestry contract: no inference, no response fixtures.
id=lambda n:f'{n*8}-{n*4}-{n*4}-{n*4}-{n*12}'
exclude=m['excluded_review_sessions']; i={'baseline':{'classification':'proposal_only','parentId':id('3')},'implementationSessionId':id('8'),'implementationId':id('1')}
assert exclude(i)==[id('8')]
i['baseline']['classification']='correction_only';rejects(lambda:exclude(i))
i['reviewLineage']={'version':'1.0','producerKind':'correction','producerRunId':id('1'),'parentCandidateId':id('3'),'producerSessionId':id('8'),'excludedSessionIds':[id('8'),id('6'),id('7')],'originalImplementationId':id('5'),'originalValidationId':id('4'),'correctionPreparationFingerprint':'a'*64,'correctionCheckpointHashes':['a'*64,'b'*64,'c'*64]}
assert exclude(i)==[id('8'),id('6'),id('7')]
for field,value in [('producerKind','implementation'),('parentCandidateId',id('9')),('excludedSessionIds',[id('8'),id('8'),id('7')]),('correctionCheckpointHashes',[]),('originalValidationId',id('1'))]:
    bad=json.loads(json.dumps(i));bad['reviewLineage'][field]=value;rejects(lambda:exclude(bad))
print('PASS independent correction review ancestry and prior-session exclusion; no inference')

# Test direct structured arguments, exact raw bytes carried into the legacy MCP source field.
wire=json.dumps(v2,ensure_ascii=False,indent=2); assert m['provider_review_args'](wire)=={'source':wire}
rejects(lambda:m['provider_review_args'](json.dumps({'source':wire})))
rejects(lambda:m['provider_review_args'](wire.replace('"schemaVersion": "2.0"','"schemaVersion": "2.0", "schemaVersion": "2.0"')))
assert m['PROVIDER']['review_schema']()['properties']['findings']['minItems']==5
print('PASS direct structured review arguments preserve exact bytes and reject wrapper/duplicate fields; no inference')
