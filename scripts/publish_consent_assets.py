"""Overlay consent assets on the most recent successfully deployed Pages artifact.

No article, classification or derived-data generation occurs on this path.
"""
import hashlib,json,os,pathlib,subprocess,tarfile,tempfile
ASSETS=('analytics.js','privacy/index.html')
WORKFLOW='.github/workflows/publish-observatory-release.yml'
UI_PATHS=frozenset((*ASSETS,WORKFLOW,'scripts/publish_consent_assets.py','tests/test_consent_asset_publication.py'))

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

def main():
    import sys
    root=pathlib.Path(__file__).resolve().parents[1]
    if len(sys.argv)>1 and sys.argv[1]=='--detect':
        before=os.environ.get('PUSH_BEFORE','');after=os.environ['GITHUB_SHA']
        paths=subprocess.check_output(['git','diff','--name-only',before,after],text=True).splitlines() if before and set(before)!={'0'} else []
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('consent_only='+str(only_consent_assets(paths)).lower()+'\n')
        return
    repo=os.environ['GITHUB_REPOSITORY'];current=int(os.environ['GITHUB_RUN_ID'])
    runs=api(f'repos/{repo}/actions/workflows/publish-observatory-release.yml/runs?branch=main&status=completed&per_page=100')['workflow_runs']
    run_id=None
    for run in runs:
        if run['id']==current:continue
        jobs=api(f'repos/{repo}/actions/runs/{run["id"]}/jobs?per_page=100')['jobs']
        if not any(j['name']=='deploy' and j['conclusion']=='success' for j in jobs):continue
        artifacts=api(f'repos/{repo}/actions/runs/{run["id"]}/artifacts')['artifacts']
        if any(a['name']=='github-pages' and not a['expired'] for a in artifacts):
            run_id=run['id'];break
    if run_id is None:raise RuntimeError('No unexpired, successfully deployed Pages artifact is available')
    target=root/'_site';target.mkdir(exist_ok=True)
    if any(target.iterdir()):raise RuntimeError('Consent artifact output must start empty')
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(['gh','run','download',str(run_id),'--repo',repo,'--name','github-pages','--dir',folder],check=True)
        with tarfile.open(pathlib.Path(folder)/'artifact.tar') as archive:archive.extractall(target,filter='data')
    result=overlay(root,target)
    print(json.dumps({'base_deployed_run':run_id,**result}))

if __name__=='__main__':main()
