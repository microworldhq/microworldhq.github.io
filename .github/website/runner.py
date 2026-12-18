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
    return publisher.manifest(out)
def smoke(path):
    run('node',str(SITE/'.github/website/smoke.cjs'),str(path),cwd=SITE)
def collect():
    import catalog
    with contextlib.redirect_stdout(io.StringIO()):
        proof=catalog.collect()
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
def publish(folder,diff,files,items,head,token):
    check(git('rev-parse','HEAD')==head==fetch_head(token) and not git('status','--porcelain'))
    check(all(n not in ('CNAME','.nojekyll','robots.txt','site.webmanifest') and not n.startswith('.') and
              re.fullmatch(r'[A-Za-z0-9_./-]+',n) and '..' not in n and (SITE/n).resolve()==SITE/n for n in diff))
    for n in diff:
        check(sha((folder/n).read_bytes())==files[n])
        (SITE/n).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(folder/n,SITE/n)
    write(SITE/STATE,dict(items=items,files=files))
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
def run_site(root,config,token,head,event):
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
    if event=='workflow_dispatch':
        step('Validate public evidence sources without disclosing video details')
        vid=next(iter(old))
        public_page=catalog.get('https://www.youtube.com/watch?v='+vid)
        print('Watch metadata',[(key,key in public_page) for key in ('videoDetails','playerMicroformatRenderer','itemprop="duration"','itemprop="regionsAllowed"','og:video:url','itemprop="datePublished"','itemprop="isFamilyFriendly"','itemprop="unlisted"','LOGIN_REQUIRED')],flush=True)
        try:
            embed=json.loads(catalog.get('https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D'+vid+'&format=json'))
            print('Public embed matches',catalog.normal(embed['title'])==catalog.normal(old[vid]['title']),flush=True)
        except Exception:print('Public embed unavailable',flush=True)
        step('Test the current site before checking new releases')
        smoke(current)
    step('Check public YouTube channel and playable uploads')
    proof=collect()
    items=proof['items']
    new=scope.new_items(old,items)
    print('Public items',len(items),'New',len(new),'Open checks',len(proof['issues']),flush=True)
    if proof['issues']:print('::warning::Some scheduled entries need review. No uncertain item will be published.')
    write(inputs/'verified.json',proof)
    if not new and event=='schedule':
        check(not proof['issues'])
        step('Already up to date')
        return
    step('Rebuild and review the full website')
    out=root/'builds'/'site'
    out.parent.mkdir()
    data=make(inputs,out)
    approved.check_output(out,items)
    assets=read(inputs/'assets.json')
    check(all(data[n]==v for n,v in assets.items() if n in data))
    diff=[]
    if new:
        with contextlib.redirect_stdout(io.StringIO()):
            diff=scope.listing_diff(current,out,{v:items[v] for v in new})
    else:check(data==files)
    step('Test links, artwork, diagrams and search on phone and desktop')
    smoke(out)
    check(data==make(inputs,out.parent/'repeat'))
    if event=='workflow_dispatch':
        if os.environ.get('CHECK_PAGES')=='true':
            check(not diff and not new)
            request_build(token,head,files)
        step('Manual verification complete. No site changes')
        return
    check(event=='schedule' and new and diff)
    step('Repeat public status checks and release the verified change')
    check(collect()['items']==items and timedelta(0)<=catalog.now()-datetime.fromisoformat(proof['checked'])<timedelta(minutes=30))
    publish(out,diff,data,items,head,token)
    smoke(ORIGIN)
    step('Deployment and live website checks passed')
def main():
    check(not sys.flags.optimize and os.environ['GITHUB_REPOSITORY']==REPO and os.environ['GITHUB_REF']=='refs/heads/main')
    token=os.environ.pop('WEBSITE_TOKEN')
    event=os.environ['GITHUB_EVENT_NAME']
    check(event in ('schedule','workflow_dispatch'))
    head=os.environ['GITHUB_SHA']
    check(git('rev-parse','HEAD')==head and not git('status','--porcelain'))
    step('Verify approved website inputs')
    with TemporaryDirectory() as temp:run_site(Path(temp),read(SITE/'.github/website/config.json'),token,head,event)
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
            if f in ('runner.py','catalog.py','scope.py','approved.py'):lines.append(f+'#'+str(trace.tb_lineno))
            trace=trace.tb_next
        print('::error::Website check held. '+kind+' '+' '.join(lines)+((' HTTP '+str(exc.code)) if isinstance(exc,HTTPError) else ''))
        sys.exit(1)
