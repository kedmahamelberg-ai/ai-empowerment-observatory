"""Overlay consent assets on the most recent successfully deployed Pages artifact.

No article, classification or derived-data generation occurs on this path.
"""
import hashlib,json,os,pathlib,re,shutil,subprocess,tarfile,tempfile,urllib.request,urllib.error
ASSETS=('analytics.js','privacy/index.html')
WORKFLOW='.github/workflows/publish-observatory-release.yml'
UI_PATHS=frozenset((*ASSETS,WORKFLOW,'scripts/publish_consent_assets.py','tests/test_consent_asset_publication.py','tests/google-consent.test.cjs','.github/workflows/repository-integrity.yml','ops/page-view-tracking.md','config/consent-published-baseline.json'))
RECEIPT='deployment-manifest.json'
PUBLIC='https://observatory.hamelberg-ai.com/'

def only_consent_assets(paths):
    return bool(paths) and set(paths)<=UI_PATHS

def hashes(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}

def overlay(source,target):
    before=hashes(target)
    if 'data/brief/current.json' not in before or 'index.html' not in before:
        raise RuntimeError('Previously deployed artifact lacks its public release')
    if 'analytics.js' not in (target/'index.html').read_text():
        raise RuntimeError('Previously deployed pages do not load analytics.js')
    for path in ASSETS:
        destination=target/path
        if path not in before:raise RuntimeError('Consent asset is absent from previous deployment: '+path)
        destination.write_bytes((source/path).read_bytes())
    after=hashes(target)
    changed={p for p in set(before)|set(after) if before.get(p)!=after.get(p)}
    if not changed<=set(ASSETS):raise RuntimeError('Consent publication changed content outside its allowed assets')
    for path,digest in before.items():
        if path not in ASSETS and after.get(path)!=digest:raise RuntimeError('Deployed content changed: '+path)
    return {'preserved_files':len(before)-len(ASSETS),'changed_assets':sorted(changed),
            'brief_export_sha256':after['data/brief/current.json']}

def api(path):
    return json.loads(subprocess.check_output(['gh','api',path],text=True))

def latest_deployed_run(repo,current):
    deployments=api(f'repos/{repo}/deployments?environment=github-pages&per_page=100')
    for deployment in deployments:
        statuses=api(f'repos/{repo}/deployments/{deployment["id"]}/statuses')
        if not statuses or statuses[0]['state']!='success':continue
        match=re.fullmatch(r'https://github\.com/'+re.escape(repo)+r'/actions/runs/(\d+)/job/\d+',statuses[0].get('log_url',''))
        if not match:raise RuntimeError('Successful Pages deployment lacks its GitHub run receipt')
        run_id=int(match.group(1))
        if run_id!=current:return run_id
    raise RuntimeError('No successful Pages deployment is available')

def verify_reconstruction(target,receipt):
    actual=hashes(target)
    expected=receipt['files']
    ignored=set(ASSETS)|{RECEIPT}
    if {p:h for p,h in actual.items() if p not in ignored}!={p:h for p,h in expected.items() if p not in ignored}:
        raise RuntimeError('Rebuilt publication does not match the previously deployed file manifest')

def record(target,source_commit):
    receipt={'run_id':int(os.environ['GITHUB_RUN_ID']),'source_commit':source_commit,
             'brief_export_sha256':hashlib.sha256((target/'data/brief/current.json').read_bytes()).hexdigest(),
             'files':{p:h for p,h in hashes(target).items() if p!=RECEIPT}}
    (target/RECEIPT).write_text(json.dumps(receipt,sort_keys=True)+'\n')

def reconstruct(root,target,run_id,repo):
    # Pages artifacts expire. A public file manifest lets an exact, previously
    # validated source build be reconstructed without collection or models.
    try:
        with urllib.request.urlopen(PUBLIC+RECEIPT,timeout=30) as response:receipt=json.load(response)
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        receipt=json.loads((root/'config/consent-published-baseline.json').read_text())
    if receipt['run_id']!=run_id or not re.fullmatch(r'[0-9a-f]{40}',receipt['source_commit']):
        raise RuntimeError('Published manifest does not identify the latest successful deployment')
    with urllib.request.urlopen(PUBLIC+'data/brief/current.json',timeout=30) as response:live=response.read()
    if hashlib.sha256(live).hexdigest()!=receipt['brief_export_sha256']:
        raise RuntimeError('Public export does not match the validated publication manifest')
    with tempfile.TemporaryDirectory() as folder:
        folder=pathlib.Path(folder);archive=folder/'source.tar.gz'
        with archive.open('wb') as output:
            subprocess.run(['gh','api',f'repos/{repo}/tarball/{receipt["source_commit"]}'],stdout=output,check=True)
        source=folder/'source';source.mkdir()
        with tarfile.open(archive) as tar:tar.extractall(source,filter='data')
        checkout=next(source.iterdir())
        subprocess.run(['python',str(checkout/'scripts/build_public_site.py')],cwd=checkout,check=True,stdout=subprocess.DEVNULL)
        verify_reconstruction(checkout/'_site',receipt)
        shutil.copytree(checkout/'_site',target,dirs_exist_ok=True)
    return receipt['source_commit']

def main():
    import sys
    root=pathlib.Path(__file__).resolve().parents[1]
    if len(sys.argv)>1 and sys.argv[1]=='--record':
        record(root/'_site',subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip())
        return
    if len(sys.argv)>1 and sys.argv[1]=='--detect':
        before=os.environ.get('PUSH_BEFORE','');after=os.environ['GITHUB_SHA']
        paths=subprocess.check_output(['git','diff','--name-only',before,after],text=True).splitlines() if before and set(before)!={'0'} else []
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('consent_only='+str(only_consent_assets(paths)).lower()+'\n')
        return
    repo=os.environ['GITHUB_REPOSITORY'];current=int(os.environ['GITHUB_RUN_ID'])
    run_id=latest_deployed_run(repo,current)
    artifacts=api(f'repos/{repo}/actions/runs/{run_id}/artifacts')['artifacts']
    available=any(a['name']=='github-pages' and not a['expired'] for a in artifacts)
    target=root/'_site';target.mkdir(exist_ok=True)
    if any(target.iterdir()):raise RuntimeError('Consent artifact output must start empty')
    if available:
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['gh','run','download',str(run_id),'--repo',repo,'--name','github-pages','--dir',folder],check=True)
            with tarfile.open(pathlib.Path(folder)/'artifact.tar') as archive:archive.extractall(target,filter='data')
        receipt_path=target/RECEIPT
        if receipt_path.exists():source_commit=json.loads(receipt_path.read_text())['source_commit']
        else:
            baseline=json.loads((root/'config/consent-published-baseline.json').read_text())
            if baseline['run_id']!=run_id:raise RuntimeError('Previous Pages artifact lacks its reconstruction manifest')
            source_commit=baseline['source_commit']
    else:source_commit=reconstruct(root,target,run_id,repo)
    result=overlay(root,target)
    record(target,source_commit)
    print(json.dumps({'base_deployed_run':run_id,**result}))

if __name__=='__main__':main()
