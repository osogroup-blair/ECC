#!/usr/bin/env python3
"""Fresh deterministic browser/API verification of the registered qualification application.
No inference imports, credentials, source writes or model dispatch. Linux local only.
"""
import argparse, hashlib, json, os, pathlib, signal, subprocess, tempfile, time, sys, stat, ctypes
P=pathlib.Path
CHECKS=['R01_health','R02_accessible_form','R03_trimmed_update','R03_blank_preserves_result','R04_clear_and_no_reload','R05_repeat_update','R05_health_after']
def need(x,m):
    if not x: raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,obj):
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
def die_with_parent():
    parent=os.getppid()
    need(ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)==0,'Could not set parent-death signal')
    if os.getppid()!=parent or parent==1:os._exit(1)
class Interrupted(BaseException):pass
def interrupted(sig,frame):raise Interrupted('Verification interrupted')
def main():
    os.umask(0o077);signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted);signal.signal(signal.SIGALRM,interrupted);signal.alarm(65)
    parent=os.getppid();need(ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGTERM,0,0,0)==0,'Could not set worker parent-death signal');need(parent!=1 and os.getppid()==parent,'Controller no longer present')
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=P,required=True);ap.add_argument('--out',type=P,required=True);ap.add_argument('--chrome',required=True);ap.add_argument('--node',required=True);ap.add_argument('--source-hash',required=True);ap.add_argument('--server-hash',required=True);ap.add_argument('--attempt',required=True);a=ap.parse_args()
    root=a.root.resolve(strict=True);out=a.out.resolve(strict=True);need(root==a.root and out==a.out and stat.S_IMODE(out.stat().st_mode)==0o700,'Unsafe verification directories');source=root/'application/src/index.html';server=root/'application/src/server.mjs';need(sha(source.read_bytes())==a.source_hash and sha(server.read_bytes())==a.server_hash=='c0b4cbc7e2f1f2184e125af09760bc66f5838d7e5c7901e45bd88444a171ceaa','Registered source mismatch')
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory(prefix='ecc-post-',dir='/tmp') as scratch:
        os.environ['TMPDIR']=scratch;tempfile.tempdir=scratch
        with (out/'server.log').open('x') as log:
            proc=subprocess.Popen([a.node,str(server)],cwd=server.parent,env={'PATH':'/usr/bin:/bin','APP_PORT':'0','HOME':scratch,'LANG':'C.UTF-8'},stdout=log,stderr=log,preexec_fn=die_with_parent)
            checks=[];served=None;browser_version=None;port=None;errors=[]
            try:
                end=time.monotonic()+10
                while time.monotonic()<end:
                    need(proc.poll() is None,'Application server exited');text=(out/'server.log').read_text()
                    if text.strip():port=json.loads(text)['port'];break
                    time.sleep(.1)
                need(type(port) is int and 0<port<65536,'Application not ready');url=f'http://127.0.0.1:{port}'
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=a.chrome,headless=True,chromium_sandbox=True,args=['--disable-background-networking','--disable-sync','--no-first-run'],timeout=15000)
                    try:
                        browser_version=browser.version;ctx=browser.new_context(service_workers='block');ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url+'/') else r.abort());page=ctx.new_page();page.set_default_timeout(2500);page.set_default_navigation_timeout(5000);page.on('pageerror',lambda e:errors.append('pageerror'))
                        def check(name,fn):
                            try:fn();checks.append({'name':name,'pass':True})
                            except Exception:checks.append({'name':name,'pass':False})
                        def health():
                            response=ctx.request.get(url+'/api/health',timeout=3000,max_redirects=0);need(response.status==200 and response.json()=={'status':'ok','service':'qualification-app'},'Health')
                        check(CHECKS[0],health);response=page.goto(url+'/');need(response and response.status==200 and response.url==url+'/','Unexpected application response');served=sha(response.body());need(served==a.source_hash,'Served HTML differs from approved registered bytes');msg=page.get_by_label('Message',exact=True);update=page.get_by_role('button',name='Update',exact=True);result=page.locator('#result');error=page.locator('#error');clear=page.get_by_role('button',name='Clear',exact=True)
                        def accessible():expect(msg).to_be_visible();expect(update).to_be_visible();expect(result).to_have_text('No message yet')
                        check(CHECKS[1],accessible)
                        counter=page.get_by_label('Character count',exact=True).or_(page.get_by_label('Characters',exact=True))
                        def count(n):expect(counter).to_be_visible();expect(counter).to_have_text(str(n))
                        def initial():count(0)
                        def live():
                            page.evaluate('window.__eccCounterMarker=123');msg.fill(' A😀 ');count(4);need(page.evaluate('window.__eccCounterMarker')==123,'Reload');msg.press('End');msg.press('KeyB');count(5);expect(result).to_have_text('No message yet')
                        def raw_count():
                            page.evaluate('window.__eccCounterMarker=123');msg.fill(' A😀 ');count(4);update.click();count(4);expect(msg).to_have_value(' A😀 ');expect(result).to_have_text('A😀');need(page.evaluate('window.__eccCounterMarker')==123,'Reload')
                        def reset():
                            page.evaluate('window.__eccCounterMarker=123');msg.fill('previous');update.click();expect(result).to_have_text('previous');msg.fill('   ');update.click();expect(error).to_have_text('Message is required');count(3);clear.click();count(0);expect(msg).to_have_value('');expect(result).to_have_text('No message yet');expect(error).to_have_text('');need(page.evaluate('window.__eccCounterMarker')==123,'Reload')
                        # Reset page between checks; failure of one counter case must not contaminate another.
                        for n,fn in [('R06_initial_zero',initial),('R07_live_count_including_whitespace_and_unicode',live),('R07_update_preserves_raw_input_count',raw_count),('R08_clear_resets_counter',reset)]:
                            page.reload();check(n,fn)
                            if n=='R07_live_count_including_whitespace_and_unicode':page.screenshot(path=str(out/'counter.png'),timeout=5000)
                        new_checks=checks[2:];checks=checks[:2];page.reload();expect(msg).to_have_value('')
                        def update_test():msg.fill('  Post promotion reviewer  ');update.click();expect(result).to_have_text('Post promotion reviewer');expect(error).to_have_text('')
                        check(CHECKS[2],update_test)
                        def blank():msg.fill('   ');update.click();expect(error).to_have_text('Message is required');expect(result).to_have_text('Post promotion reviewer')
                        check(CHECKS[3],blank);page.screenshot(path=str(out/'before-clear.png'),timeout=5000)
                        def clear_test():
                            page.evaluate('window.__eccNavigationMarker = 42');msg.fill('unsaved');clear.click();expect(msg).to_have_value('');expect(result).to_have_text('No message yet');expect(error).to_have_text('');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload');clear.click();expect(result).to_have_text('No message yet');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload')
                        check(CHECKS[4],clear_test);page.screenshot(path=str(out/'after-clear.png'),timeout=5000)
                        def repeat():msg.fill('  Validation regression  ');update.click();expect(result).to_have_text('Validation regression');expect(error).to_have_text('');clear.focus();page.keyboard.press('Enter');expect(msg).to_have_value('');expect(result).to_have_text('No message yet');expect(error).to_have_text('');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload');msg.fill('Third validation message');update.click();expect(result).to_have_text('Third validation message')
                        check(CHECKS[5],repeat);check(CHECKS[6],health);page.screenshot(path=str(out/'final.png'),timeout=5000);ctx.close()
                    finally:browser.close()
            finally:
                if proc.poll() is None:proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                log.flush();os.fsync(log.fileno())
            need(proc.poll() is not None,'Server cleanup failed')
        need(sha(source.read_bytes())==a.source_hash and sha(server.read_bytes())==a.server_hash,'Registered source changed during checks')
        for n in ['before-clear.png','after-clear.png','final.png','counter.png']:
            with (out/n).open('rb') as f:os.fsync(f.fileno())
        checks=new_checks+checks
        failed=[c['name'] for c in checks if not c['pass']]
        write(out/'report.json',{'schemaVersion':'1.0','attempt':a.attempt,'sourceSha256':a.source_hash,'serverSha256':a.server_hash,'servedSha256':served,'checks':checks,'failed':failed,'browserErrors':len(errors),'browserVersion':browser_version,'browserSandbox':True,'serverStopped':True,'accepted':not failed and not errors,'productionAccepted':False,'inferenceRequests':0})
    signal.alarm(0)
if __name__=='__main__':
    try:main()
    except (Exception,Interrupted) as e:print('Verification blocked:',type(e).__name__,str(e)[:3000],file=sys.stderr);sys.exit(1)
