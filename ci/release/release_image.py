"""Publish an explicitly approved, successful Jenkins candidate without rebuilding."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path('/home/cooper/piper-tictactoe-ci')
CONTROLLER = 'piper-tictactoe-ci-jenkins-1'
SOURCE_JOB = 'piper-agent-check'
RELEASE_JOB = 'piper-image-release'
CHECKS = ('simulation_healthy', 'three_web_pages', 'ros_camera_message',
          'application_camera_advances', 'drawing', 'cancellation_and_recovery',
          'game_and_detection', 'cleanup')
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')


def command(args, timeout=30):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'Command failed: {args[0:3]}: {result.stderr.strip()[:400]}')
    return result.stdout.strip()


@contextmanager
def locked(name):
    (ROOT/'state').mkdir(exist_ok=True)
    with (ROOT/'state'/name).open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def image_info(reference):
    result = subprocess.run(['docker', 'image', 'inspect', reference],
                            capture_output=True, text=True, timeout=20)
    if result.returncode:
        if 'No such image' in result.stderr:
            return None
        raise RuntimeError('Unable to inspect local image')
    return json.loads(result.stdout)[0]


def source_report(build):
    base = f'/var/jenkins_home/jobs/{SOURCE_JOB}/builds/{build}'
    def read(path):
        return command(['docker', 'exec', CONTROLLER, 'cat', base+'/'+path])
    tree = ET.fromstring(read('build.xml'))
    if tree.findtext('result') != 'SUCCESS':
        raise ValueError('Source Jenkins build is not SUCCESS')
    log = re.sub(r'\x1b\[8m.*?\x1b\[0m', '', read('log'), flags=re.S)
    pattern = rf'^Evidence: .*/generated/ci-results/(piper-ci-b{build}-[0-9a-f]{{10}})$'
    projects = set(re.findall(pattern, log, flags=re.M))
    if len(projects) != 1:
        raise ValueError('Cannot identify one integration report from this build log')
    project = projects.pop()
    raw = read(f'archive/generated/ci-results/{project}/summary.json')
    return json.loads(raw), hashlib.sha256(raw.encode()).hexdigest()


def validate_report(report, build):
    if (report.get('result') != 'PASS' or str(report.get('build')) != str(build)
            or not re.fullmatch(rf'piper-ci-b{build}-[0-9a-f]{{10}}', report.get('project', ''))
            or not SHA.fullmatch(report.get('revision', ''))):
        raise ValueError('Integration report does not identify a passing source build')
    if not all(report.get('checks', {}).get(key) is True for key in CHECKS):
        raise ValueError('Full integration acceptance is incomplete')
    for component in ('application', 'simulation'):
        if (report.get(component+'_tag') != f'piper-ci/{component}:build-{build}'
                or report.get(component+'_source_dirty', 'false') != 'false'
                or not DIGEST.fullmatch(report.get(component+'_image', ''))):
            raise ValueError('Report uses a dirty or overridden candidate')


def make_plan(report, summary_hash, build, component, request):
    if component not in ('application', 'simulation') or build < 1 or request < 1:
        raise ValueError('Invalid release selection')
    validate_report(report, build)
    revision = report['revision']
    return dict(schema=1, source_job=SOURCE_JOB, release_job=RELEASE_JOB,
                source_build=build, component=component, request=request,
                revision=revision, image_id=report[component+'_image'],
                source_tag=report[component+'_tag'], project=report['project'],
                summary_hash=summary_hash,
                pin=f'piper-release/{component}:source-{build}-{revision[:12]}-request-{request}',
                target=f'cooper992/piper-tictactoe-{component}:build-{build}-{revision[:12]}')


def verify_image(info, plan):
    if info is None or info.get('Id') != plan['image_id']:
        raise ValueError('Candidate image is missing or changed')
    labels = info['Config'].get('Labels') or {}
    if (labels.get('piper.ci.job') != SOURCE_JOB
            or labels.get('org.opencontainers.image.revision') != plan['revision']
            or labels.get('piper.ci.source-dirty', 'false') != 'false'
            or (info.get('Os'), info.get('Architecture')) != ('linux', 'amd64')):
        raise ValueError('Candidate ownership, revision or platform mismatch')


def manifest_details(body, digest, fetch):
    """Resolve one runnable Linux/amd64 image, retaining OCI index identity."""
    if not DIGEST.fullmatch(digest or '') or 'sha256:'+hashlib.sha256(body).hexdigest() != digest:
        raise ValueError('Registry manifest content digest mismatch')
    manifest = json.loads(body)
    media = manifest.get('mediaType')
    indexes = ('application/vnd.oci.image.index.v1+json',
               'application/vnd.docker.distribution.manifest.list.v2+json')
    images = ('application/vnd.oci.image.manifest.v1+json',
              'application/vnd.docker.distribution.manifest.v2+json')
    platform_digest = digest
    if media in indexes:
        entries = manifest.get('manifests', [])
        runnable = [item for item in entries if item.get('annotations', {}).get(
            'vnd.docker.reference.type') != 'attestation-manifest']
        if len(runnable) != 1 or runnable[0].get('platform', {}).get('os') != 'linux' or runnable[0].get('platform', {}).get('architecture') != 'amd64':
            raise ValueError('Index must contain exactly one runnable Linux/amd64 image')
        platform_digest = runnable[0].get('digest', '')
        if not DIGEST.fullmatch(platform_digest):
            raise ValueError('Invalid platform manifest digest')
        child_body, child_digest = fetch(platform_digest)
        if child_digest != platform_digest or 'sha256:'+hashlib.sha256(child_body).hexdigest() != platform_digest:
            raise ValueError('Platform manifest content digest mismatch')
        manifest = json.loads(child_body)
        if manifest.get('mediaType') not in images:
            raise ValueError('Unsupported nested platform manifest')
    elif media not in images:
        raise ValueError('Unsupported registry manifest media type')
    config = manifest.get('config', {}).get('digest', '')
    if not DIGEST.fullmatch(config):
        raise ValueError('Invalid image configuration digest')
    # Engine's containerd image store can expose the index/manifest descriptor
    # as .Id; classic image stores expose the image configuration digest.
    return {'image_id': digest if media in indexes else config,
            'config_digest': config, 'manifest_digest': digest,
            'platform_manifest_digest': platform_digest, 'media_type': media}


def registry_manifest(target):
    repository, tag = target.split(':', 1)
    if not re.fullmatch(r'cooper992/piper-tictactoe-(application|simulation)', repository):
        raise ValueError('Registry destination is not allowlisted')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(
        {'http': 'http://127.0.0.1:21809', 'https': 'http://127.0.0.1:21809'}))
    query = urllib.parse.urlencode({'service': 'registry.docker.io',
                                    'scope': f'repository:{repository}:pull'})
    with opener.open('https://auth.docker.io/token?'+query, timeout=25) as response:
        token = json.load(response)['token']
    def fetch(reference, allow_missing=False):
        request = urllib.request.Request(
            f'https://registry-1.docker.io/v2/{repository}/manifests/{urllib.parse.quote(reference, safe=":")}',
            headers={'Authorization': 'Bearer '+token,
                     'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'})
        try:
            with opener.open(request, timeout=25) as response:
                return response.read(), response.headers.get('Docker-Content-Digest', '')
        except urllib.error.HTTPError as error:
            if error.code == 404 and allow_missing:
                return None
            raise RuntimeError(f'Registry lookup failed with HTTP {error.code}') from None
    root = fetch(tag, allow_missing=True)
    return None if root is None else manifest_details(*root, fetch)


def check_remote(remote, plan):
    if remote is not None and plan['image_id'] not in {remote.get('image_id'), remote.get('config_digest'), remote.get('manifest_digest')}:
        raise ValueError('Remote tag already exists with a different image; refusing overwrite')


def load_plan(path, expected_hash=None):
    raw = path.read_bytes()
    if expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError('Release plan changed after approval')
    plan = json.loads(raw)
    report, digest = source_report(int(plan['source_build']))
    expected = make_plan(report, digest, int(plan['source_build']),
                         plan['component'], int(plan['request']))
    if plan != expected:
        raise ValueError('Release plan no longer matches successful build evidence')
    return plan


def prepare(args):
    report, digest = source_report(args.build)
    plan = make_plan(report, digest, args.build, args.component, args.request)
    check_remote(registry_manifest(plan['target']), plan)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    if args.plan.exists():
        raise ValueError('This release request already has a plan')
    with locked('retention.lock'):
        verify_image(image_info(plan['source_tag']), plan)
        existing = image_info(plan['pin'])
        if existing is not None:
            verify_image(existing, plan)
        else:
            command(['docker', 'image', 'tag', plan['image_id'], plan['pin']])
        args.plan.write_text(json.dumps(plan, indent=2)+'\n')
    summary = (f"Publish {plan['component']} from successful CI build #{args.build}?\n"
               f"Commit: {plan['revision']}\nImage: {plan['image_id']}\n"
               f"Docker Hub: {plan['target']}\n"
               "This publishes the tested image, then automatically commits/pushes deployment references and README/Overview versions to GitHub main and synchronizes both Docker Hub Overviews. Existing version tags and running containers are unchanged.")
    args.plan.with_suffix('.txt').write_text(summary+'\n')
    print(summary)


def publish(args):
    if os.environ.get('PIPER_RELEASE_APPROVED') != 'yes':
        raise ValueError('Jenkins approval gate has not completed')
    if not re.fullmatch(r'[0-9a-f]{64}', args.expected_hash or ''):
        raise ValueError('Missing approved plan hash')
    plan = load_plan(args.plan, args.expected_hash)
    username = os.environ.get('DOCKERHUB_USER')
    secret = os.environ.get('DOCKERHUB_TOKEN')
    if username != 'cooper992' or not secret:
        raise ValueError('Docker Hub Jenkins credential is missing or has the wrong username')
    result = dict(source_build=plan['source_build'], target=plan['target'],
                  image_id=plan['image_id'], revision=plan['revision'], result='FAIL')
    output = args.plan.parent/'publication.json'
    try:
        with locked('publication.lock'):
            verify_image(image_info(plan['pin']), plan)
            remote = registry_manifest(plan['target'])
            check_remote(remote, plan)
            if remote is None:
                local = image_info(plan['target'])
                if local is not None:
                    verify_image(local, plan)
                child_env = {k:v for k,v in os.environ.items() if k != 'DOCKERHUB_TOKEN'}
                with tempfile.TemporaryDirectory(prefix='piper-release-auth-') as auth:
                    login = subprocess.run(['docker', '--config', auth, 'login', 'docker.io',
                                            '--username', username, '--password-stdin'],
                                           input=secret+'\n', capture_output=True, text=True,
                                           env=child_env, timeout=60)
                    if login.returncode:
                        raise RuntimeError('Docker Hub login failed; credential output suppressed')
                    command(['docker', 'image', 'tag', plan['image_id'], plan['target']])
                    pushed = subprocess.run(['docker', '--config', auth, 'push', plan['target']],
                                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            env=child_env, timeout=900)
                    print(pushed.stdout, flush=True)
                    if pushed.returncode:
                        raise RuntimeError('Docker Hub push failed')
                remote = registry_manifest(plan['target'])
                if remote is None:
                    raise RuntimeError('Published tag is missing from registry')
                check_remote(remote, plan)
            result.update(result='PASS', manifest_digest=remote['manifest_digest'],
                          config_digest=remote.get('config_digest'),
                          platform_manifest_digest=remote.get('platform_manifest_digest'))
            print(json.dumps(result, indent=2), flush=True)
    except BaseException as error:
        result['error_type'] = type(error).__name__
        raise
    finally:
        output.write_text(json.dumps(result, indent=2)+'\n')


def cleanup(args):
    if not args.plan.exists():
        return
    plan = load_plan(args.plan)
    existing = image_info(plan['pin'])
    if existing is not None:
        verify_image(existing, plan)
        command(['docker', 'image', 'rm', plan['pin']])
    print('Release pin removed; candidate and published tags retained')


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    p = commands.add_parser('prepare')
    p.add_argument('--build', type=int, required=True)
    p.add_argument('--component', choices=('application', 'simulation'), required=True)
    p.add_argument('--request', type=int, required=True)
    p.add_argument('--plan', type=Path, required=True)
    p.set_defaults(func=prepare)
    p = commands.add_parser('publish')
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--expected-hash', required=True)
    p.set_defaults(func=publish)
    p = commands.add_parser('cleanup')
    p.add_argument('--plan', type=Path, required=True)
    p.set_defaults(func=cleanup)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit('Release interrupted')))
    args.func(args)


if __name__ == '__main__':
    main()
