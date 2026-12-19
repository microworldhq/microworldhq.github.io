"""Validate a complete website build, then release additive changes on the default branch."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from tempfile import TemporaryDirectory
import sys,os,re,hashlib,json,time,base64,io,zipfile,shutil,subprocess,contextlib
from datetime import datetime,timezone,timedelta
REPO='microworldhq/microworldhq.github.io'
API='https://api.github.com/repos/'+REPO
ORIGIN='https://microworldhq.com/'
SITE=Path(__file__).resolve().parents[2]
STATE='.github/website/released.json'
def check(ok):
    if not ok:raise ValueError('Validation failed')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def write(p,data):p.write_bytes(json.dumps(data,separators=(',',':'),ensure_ascii=False).encode('utf8'))
def step(name):print('Website · '+name,flush=True)
def git(*args,env=None):
    return subprocess.run(['git','-C',str(SITE),*args],env=env,check=True,capture_output=True,timeout=70).stdout.decode().strip()
class Strict(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def get(url,token=None,method='GET'):
    headers={'User-Agent':'MicroWorldSite','Cache-Control':'no-cache'}
    if token:
        check(url.startswith(API+'/'))
        headers['Authorization']='Bearer '+token
        headers['Accept']='application/vnd.github+json'
    with build_opener(Strict).open(Request(url,headers=headers,method=method),timeout=20) as r:
        check(r.url==url)
        return r.read()
def fetch_head(token):
    return json.loads(get(API+'/git/ref/heads/main',token))['object']['sha']
def run(*cmd,cwd=None):
    return subprocess.run(cmd,check=True,capture_output=True,cwd=cwd,timeout=110)
def site_ok(data,full,commit):
    def match(n):
        try:return sha(get(ORIGIN+n.removesuffix('index.html')+'?site='+commit[:12]))==data[n]
        except Exception:return False
    names=[n for n in data if n not in ('404.html','.nojekyll','CNAME') and (full or n in
        ('index.html','videos/index.html','feed.xml','sitemap.xml','search-index.json','assets/site.css','assets/site.js'))]
    with ThreadPoolExecutor(max_workers=5) as pool:return all(pool.map(match,names))
def unpack(payload,root,expected):
    check(sha(payload)==expected)
    with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
        check(len(bundle.namelist())==len(set(bundle.namelist()))<120)
        for item in bundle.infolist():
            name=item.filename
            check(re.fullmatch(r'[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*',name) and '..' not in name and item.file_size<1000000)
            f=root/name
            f.parent.mkdir(exist_ok=True,parents=True)
            with f.open('xb') as h:h.write(bundle.read(name))
def current_files(current,files):
    tracked={n for n in git('ls-files').splitlines() if not n.startswith('.github/')}
    check(tracked==set(files))
    for n,h in files.items():
        check(re.fullmatch(r'[A-Za-z0-9_./-]+',n) and '..' not in n and (SITE/n).resolve()==SITE/n and sha((SITE/n).read_bytes())==h)
        (current/n).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(SITE/n,current/n)
    write(current.with_suffix('.json'),files)
def make(inputs,out):
    run(sys.executable,'-B','-X','utf8',str(inputs/'build.py'),'--out',str(out),cwd=inputs)
    run(sys.executable,'-B','-X','utf8',str(inputs/'verify.py'),str(out),cwd=inputs)
    import publisher
    files=publisher.manifest(out)
    # Preserve only the reviewed informational documents. No private calendar data belongs here.
    added=read(SITE/STATE)['files']
    for name in ('calendar/index.html','calendar/privacy/index.html','calendar/terms/index.html'):
        data=(SITE/name).read_bytes()
        check(name not in files and sha(data)==added[name] and b'content="noindex,nofollow"' in data)
        target=out/name
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f:f.write(data)
        files[name]=sha(data)
    write(out.with_suffix('.json'),files)
    return publisher.manifest(out)
def smoke(path):
    run('node',str(SITE/'.github/website/smoke.cjs'),str(path),cwd=SITE)
def collect(key):
    import evidence,public_api,catalog
    catalog.feed_key=key
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            proof=evidence.public_check()
    finally:
        catalog.feed_key=None
    if key:
        step('Confirm exact visibility and runtimes with the YouTube Data API')
        public_api.verify_public(proof['items'],key)
    return proof
def request_build(token,commit,files):
    step('Request and verify Pages deployment')
    check(fetch_head(token)==commit)
    get(API+'/pages/builds',token,'POST')
    for i in range(30):
        time.sleep(10)
        info=json.loads(get(API+'/pages/builds/latest',token))
        if info.get('commit')==commit and info['status']=='built' and site_ok(files,True,commit):
            check(fetch_head(token)==commit)
            return
    raise RuntimeError('Deployment not confirmed')
def publish(folder,diff,files,items,head,token,approvals):
    check(git('rev-parse','HEAD')==head==fetch_head(token) and not git('status','--porcelain'))
    check(all(n not in ('CNAME','.nojekyll','robots.txt','site.webmanifest') and not n.startswith('.') and
              re.fullmatch(r'[A-Za-z0-9_./-]+',n) and '..' not in n and (SITE/n).resolve()==SITE/n for n in diff))
    for n in diff:
        check(sha((folder/n).read_bytes())==files[n])
        (SITE/n).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(folder/n,SITE/n)
    write(SITE/STATE,dict(items=items,files=files,approvals=approvals))
    git('add','--',STATE,*diff)
    check(set(git('diff','--cached','--name-only').splitlines())==set(diff)|{STATE})
    git('-c','user.name=MICRO WORLD','-c','user.email=microworldhq@users.noreply.github.com','commit','-m','Update verified Micro World website releases')
    commit=git('rev-parse','HEAD')
    check(git('rev-parse','HEAD^')==head==fetch_head(token))
    basic=base64.b64encode(('x-access-token:'+token).encode()).decode()
    env=dict(os.environ,GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',
             GIT_CONFIG_VALUE_0='AUTHORIZATION: basic '+basic,GIT_TERMINAL_PROMPT='0')
    git('push','https://github.com/'+REPO+'.git','HEAD:refs/heads/main',env=env)
    request_build(token,commit,files)
def run_site(root,config,token,head,event,key,access):
    inputs=root/'runtime'
    encoded=''.join(os.environ.pop('BUNDLE_%02d'%i) for i in range(config['parts']))
    unpack(base64.b64decode(encoded,validate=True),inputs,config['digest'])
    sys.path.insert(0,str(inputs))
    import publisher,approved,scope,catalog
    state=read(SITE/STATE)
    old,files=state['items'],state['files']
    current=root/'current'
    current_files(current,files)
    write(inputs/'published.json',old)
    approved.check_output(current,old)
    check(fetch_head(token)==head)
    step('Check live files')
    check(site_ok(files,False,head))
    step('Check the public channel feed, film and Shorts listings, uploads playlist and embeds')
    if not key:
        print('::warning::Set the restricted MW_YOUTUBE_PUBLIC_API_KEY repository secret to enable release checks.')
        check(event=='workflow_dispatch')
    if event=='workflow_dispatch' and key:
        import channel_feed
        step('Check channel and public uploads through the YouTube Data API')
        check(channel_feed.public_uploads(key))
    check(key and access)
    import bridge
    bridge.calendar(access)
    proof=collect(key)
    items=proof['items']
    new=scope.new_items(old,items)
    print('Public items',len(items),'New',len(new),'Open checks',len(proof['issues']),flush=True)
    if proof['issues']:print('::warning::Some scheduled entries need review. No uncertain item will be published.')
    write(inputs/'verified.json',proof)
    check(key and access)
    import bridge
    prior=state.get('approvals',{})
    step('Check the approved release inbox for verified full films')
    packets,approvals=bridge.select(items,prior,access,probe=event=='workflow_dispatch')
    changes=bool(new or approvals!=prior)
    if not changes and event=='schedule':
        check(not proof['issues'])
        step('Already up to date')
        return
    step('Rebuild and review the full website')
    bridge.prepare(packets,prior)
    out=root/'builds'/'site'
    out.parent.mkdir()
    data=make(inputs,out)
    approved.check_output(out,items)
    assets=read(inputs/'assets.json')
    check(all(data[n]==v for n,v in assets.items() if n in data))
    diff=[]
    if changes:
        with contextlib.redirect_stdout(io.StringIO()):
            diff=scope.listing_diff(current,out,{v:items[v] for v in new})
    else:check(data==files)
    step('Test links, artwork, diagrams and search on phone and desktop')
    smoke(out)
    check(data==make(inputs,out.parent/'repeat'))
    if event=='workflow_dispatch':
        bridge.calendar(access)
        check(collect(key)['items']==items)
        check(bridge.select(items,prior,access,probe=True)[1]==approvals)
        smoke(ORIGIN)
        if os.environ.get('CHECK_PAGES')=='true':
            check(not diff and not changes)
            request_build(token,head,files)
        step('Manual verification complete. No site changes' if key else 'Infrastructure tested only. Publishing held until the API key is present')
        return
    check(event=='schedule' and changes and diff)
    step('Repeat public status checks and release the verified change')
    bridge.calendar(access)
    check(key and collect(key)['items']==items and timedelta(0)<=catalog.now()-datetime.fromisoformat(proof['checked'])<timedelta(minutes=30))
    check(bridge.select(items,prior,access)[1]==approvals)
    publish(out,diff,data,items,head,token,approvals)
    smoke(ORIGIN)
    step('Deployment and live website checks passed')
def main():
    check(not sys.flags.optimize and os.environ['GITHUB_REPOSITORY']==REPO and os.environ['GITHUB_REF']=='refs/heads/main')
    token=os.environ.pop('WEBSITE_TOKEN')
    key=os.environ.pop('YT_PUBLIC_KEY','').strip()
    access=os.environ.pop('RELEASE_INBOX','').strip()
    event=os.environ['GITHUB_EVENT_NAME']
    check(event in ('schedule','workflow_dispatch'))
    head=os.environ['GITHUB_SHA']
    check(git('rev-parse','HEAD')==head and not git('status','--porcelain'))
    step('Verify approved website inputs')
    with TemporaryDirectory() as temp:run_site(Path(temp),read(SITE/'.github/website/config.json'),token,head,event,key,access)
if __name__=='__main__':
    try:main()
    except Exception as exc:
        # Never include private release metadata, network responses or credentials in public logs.
        kind=type(exc).__name__
        if exc.__cause__:
            exc=exc.__cause__
            kind+=' / '+type(exc).__name__
            if isinstance(exc,KeyError) and exc.args[0] in ('videoDetails','microformat','playerMicroformatRenderer','publishDate'):
                kind+=' / missing '+exc.args[0]
            if isinstance(exc,ValueError) and str(exc).startswith('Restricted video '):
                kind+=' / restricted player'
        trace=exc.__traceback__
        lines=[]
        while trace:
            f=Path(trace.tb_frame.f_code.co_filename).name
            if f in ('runner.py','bridge.py','channel_feed.py','catalog.py','scope.py','approved.py','evidence.py','public_api.py'):lines.append(f+'#'+str(trace.tb_lineno))
            trace=trace.tb_next
        print('::error::Website check held. '+kind+' '+' '.join(lines)+((' HTTP '+str(exc.code)) if isinstance(exc,HTTPError) else ''))
        sys.exit(1)
