"""Synchronize consumer references only after verified publication; resumable on retry."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
import release_image as release

ROOT = release.ROOT
SOURCE = Path('/home/cooper/piper-tictactoe-release/piper-tictactoe-sim')
REMOTE = 'git@github.com:Cooper-Yu/piper-tictactoe-sim.git'
COMPONENTS = ('application', 'simulation')
STATE = ROOT/'state/docs-sync'

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def run(args, cwd=None):
    p = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=90)
    if p.returncode:
        raise RuntimeError('Command failed: '+str(args[:3])+': '+p.stderr[-600:])
    return p.stdout.strip()

def api(component, method='GET', payload=None, token=None):
    url = ('https://hub.docker.com/v2/auth/token' if component == 'auth' else
           f'https://hub.docker.com/v2/repositories/cooper992/piper-tictactoe-{component}/')
    headers = {'Accept':'application/json'}
    if payload is not None:
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer '+token
    req = urllib.request.Request(url, headers=headers, method=method,
        data=None if payload is None else json.dumps(payload).encode())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({
        'http':'http://127.0.0.1:21809','https':'http://127.0.0.1:21809'}))
    try:
        with opener.open(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'Docker Hub {component} {method} returned HTTP {e.code}') from None

def hub_token():
    token = os.environ.get('DOCKERHUB_TOKEN')
    if token:
        if os.environ.get('DOCKERHUB_USER') != 'cooper992':
            raise ValueError('Unexpected Docker Hub account')
    else:
        # Existing interactive Docker credential helper; never log its output.
        config = json.loads((Path.home()/'.docker/config.json').read_text())
        registry = 'https://index.docker.io/v1/'
        helper = config.get('credHelpers',{}).get(registry) or config.get('credsStore')
        if not helper:
            raise RuntimeError('No Docker credential helper')
        p = subprocess.run(['docker-credential-'+helper,'get'],input=registry+'\n',
                           text=True,capture_output=True,timeout=15)
        if p.returncode:
            raise RuntimeError('Docker credential helper unavailable')
        creds = json.loads(p.stdout)
        if creds['Username'] not in ('cooper992','<token>'):
            raise ValueError('Unexpected stored Docker account')
        token = creds['Secret']
    return api('auth','POST',{'identifier':'cooper992','secret':token})['access_token']

def replace_one(pattern, replacement, text):
    result, count = re.subn(pattern, lambda m: replacement, text)
    if count != 1:
        raise ValueError('Expected one managed version field: '+pattern)
    return result

def image_refs(tree):
    refs = {}
    for file in ('compose.yaml','compose.windows.yaml'):
        text = (tree/file).read_text()
        found = {}
        for c in COMPONENTS:
            matches = re.findall(r'image: (cooper992/piper-tictactoe-'+c+r':[^\s]+)',text)
            if len(matches) != 1:
                raise ValueError('Expected one image reference for '+c)
            found[c] = matches[0]
        if refs and refs != found:
            raise ValueError('Windows and WSL image versions disagree')
        refs = found
    return refs

def render(tree, plan):
    refs = image_refs(tree)
    c = plan['component']
    old = refs[c]
    newer = re.search(r':build-(\d+)-', old)
    if newer and int(newer[1]) > plan['source_build']:
        raise ValueError('Refusing to replace a newer default release with an older CI build')
    refs[c] = plan['target']
    tags = {k:v.split(':',1)[1] for k,v in refs.items()}
    for file in ('compose.yaml','compose.windows.yaml'):
        p = tree/file
        p.write_text(p.read_text().replace(old,plan['target']))
    p = tree/'README.md'
    s = replace_one(r'The Compose files select application `[^`]+` and simulation `[^`]+`\.',
        f"The Compose files select application `{tags['application']}` and simulation `{tags['simulation']}`.",p.read_text())
    p.write_text(s)
    for overview in COMPONENTS:
        p = tree/'docs/dockerhub'/f'{overview}.md'
        text = p.read_text()
        if text.count('## Changelog\n') != 1:
            raise ValueError('Expected one Changelog boundary')
        current, history = text.split('## Changelog\n',1)
        for k in COMPONENTS:
            current = re.sub(r'cooper992/piper-tictactoe-'+k+r':[^\s`]+',refs[k],current)
        if overview == 'application':
            current = replace_one(r'The Compose files select application `[^`]+` and simulation\s*`[^`]+`',
                f"The Compose files select application `{tags['application']}` and simulation\n`{tags['simulation']}`",current)
        if overview == c and old != plan['target'] and f"### {tags[c]}\n" not in history:
            entry = (f"\n### {tags[c]}\n\n"
                f"- Published the tested {c} image from CI build {plan['source_build']}.\n"
                f"- Source: [{plan['revision'][:12]}](https://github.com/Cooper-Yu/piper-tictactoe-sim/commit/{plan['revision']}).\n"
                "- Passed startup, camera, drawing, cancellation/recovery, game/detection and cleanup checks.\n")
            history = entry+history
        p.write_text(current+'## Changelog\n'+history)
    return refs

def drift_check(observed, prior, desired):
    if observed not in (prior,desired):
        raise ValueError('Docker Hub Overview has manual changes; review before retrying')

def sync(args):
    report_path = args.plan.parent/'docs-sync.json'
    report = {'result':'FAIL','phase':'validate'}
    try:
        plan = release.load_plan(args.plan,args.expected_hash)
        publication = json.loads(args.plan.with_name('publication.json').read_text())
        for key in ('target','image_id','revision','source_build'):
            if publication.get(key) != plan[key]:
                raise ValueError('Publication evidence differs from approved plan: '+key)
        if publication.get('result') != 'PASS':
            raise ValueError('Image publication did not pass')
        release.check_remote(release.registry_manifest(plan['target']),plan)
        with release.locked('publication.lock'):
            STATE.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='piper-release-docs-') as temp:
                tree = Path(temp)/'repo'
                run(['git','clone','--quiet','--branch','main','--single-branch',REMOTE,str(tree)])
                run(['git','merge-base','--is-ancestor',plan['revision'],'HEAD'],tree)
                refs = render(tree,plan)
                desired = {c:(tree/'docs/dockerhub'/f'{c}.md').read_text() for c in COMPONENTS}
                report['phase'] = 'overview-preflight'
                observed = {}
                for c in COMPONENTS:
                    observed[c] = (api(c).get('full_description') or '').replace('\r\n','\n')
                    baseline = STATE/f'{c}.md'
                    if not baseline.exists():
                        baseline = SOURCE.parent/f'{c}-dockerhub/overview-synced.md'
                    drift_check(observed[c],baseline.read_text(),desired[c])
                # Catch malformed startup YAML before changing public defaults.
                for file in ('compose.yaml','compose.windows.yaml'):
                    run(['docker','compose','-f',file,'config','--quiet'],tree)
                report['phase'] = 'github-push'
                changed = run(['git','status','--porcelain'],tree)
                if changed:
                    run(['git','add','--','compose.yaml','compose.windows.yaml','README.md','docs/dockerhub'],tree)
                    run(['git','commit','-m',f"Release {plan['component']} from tested CI build {plan['source_build']}"],tree)
                    # A concurrent main update rejects the push; never force or overwrite it.
                    run(['git','push','origin','HEAD:main'],tree)
                commit = run(['git','rev-parse','HEAD'],tree)
                remote_head = run(['git','ls-remote','origin','refs/heads/main'],tree).split()[0]
                if commit != remote_head:
                    raise RuntimeError('GitHub main changed during synchronization; retry')
                report.update(github_commit=commit,github_changed=bool(changed),images=refs)
                report['phase'] = 'dockerhub-sync'
                token = None
                for c in COMPONENTS:
                    # Recheck immediately before mutation; preserve remote manual edits.
                    fresh = (api(c).get('full_description') or '').replace('\r\n','\n')
                    drift_check(fresh,observed[c],desired[c])
                    if fresh != desired[c]:
                        if token is None:
                            token = hub_token()
                        api(c,'PATCH',{'full_description':desired[c]},token)
                    verified = (api(c).get('full_description') or '').replace('\r\n','\n')
                    if verified != desired[c]:
                        raise RuntimeError('Docker Hub read-back mismatch: '+c)
                    (STATE/f'{c}.md').write_text(verified)
                    # Keep the existing local publication folders consistent too.
                    legacy = SOURCE.parent/f'{c}-dockerhub'
                    (legacy/'README.md').write_text(verified)
                    (legacy/'overview-synced.md').write_text(verified)
                    report[c+'_overview_sha256'] = sha(verified)
                report.update(result='PASS',phase='complete',checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    except Exception as e:
        report['error'] = str(e)
        raise
    finally:
        report_path.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',required=True,type=Path)
    parser.add_argument('--expected-hash',required=True)
    sync(parser.parse_args())
