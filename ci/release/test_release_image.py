"""Release acceptance and refusal paths; registry writes use a recording stub."""
import argparse
from contextlib import nullcontext, redirect_stdout
import io
from types import SimpleNamespace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import release_image as release

REV = '1'*40
ID = 'sha256:'+'2'*64
DIGEST = 'sha256:'+'3'*64

def report():
    result = dict(result='PASS', build='13', project='piper-ci-b13-0123456789', revision=REV,
                  checks={key:True for key in release.CHECKS})
    for name in ('simulation','application'):
        result.update({name+'_tag':f'piper-ci/{name}:build-13', name+'_image':ID,
                       name+'_source_dirty':'false'})
    return result

def plan():
    return release.make_plan(report(), '4'*64, 13, 'application', 1)

def image():
    return dict(Id=ID, Os='linux', Architecture='amd64', Config={'Labels':{
        'piper.ci.job':release.SOURCE_JOB, 'org.opencontainers.image.revision':REV}})

class ReleaseChecks(unittest.TestCase):
    def test_complete_report_and_owned_image(self):
        data=plan()
        release.verify_image(image(), data)
        self.assertEqual(data['target'], 'cooper992/piper-tictactoe-application:build-13-'+REV[:12])

    def test_partial_game_checks_rejected(self):
        data=report(); data['checks']['game_and_detection']=False
        with self.assertRaises(ValueError): release.validate_report(data,13)

    def test_wrong_build_rejected(self):
        with self.assertRaises(ValueError): release.validate_report(report(),14)

    def test_dirty_override_rejected(self):
        data=report();data['application_source_dirty']='true'
        with self.assertRaises(ValueError): release.validate_report(data,13)
        data=report();data['application_tag']='piper-ci/application:custom'
        with self.assertRaises(ValueError): release.validate_report(data,13)

    def test_changed_image_and_revision_rejected(self):
        data=image();data['Id']='sha256:'+'5'*64
        with self.assertRaises(ValueError): release.verify_image(data,plan())
        data=image();data['Config']['Labels']['org.opencontainers.image.revision']='6'*40
        with self.assertRaises(ValueError): release.verify_image(data,plan())

    def test_existing_remote_different_image_rejected(self):
        with self.assertRaises(ValueError): release.check_remote({'image_id':'sha256:'+'7'*64},plan())
        release.check_remote({'image_id':ID},plan())

    def test_missing_approval_never_invokes_docker(self):
        with patch.dict(os.environ,{},clear=True),patch.object(release,'command') as command:
            with self.assertRaises(ValueError): release.publish(argparse.Namespace())
            command.assert_not_called()

    def test_plan_hash_change_rejected_before_metadata_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'plan.json'; path.write_text(json.dumps(plan()))
            with patch.object(release,'source_report') as source:
                with self.assertRaises(ValueError): release.load_plan(path,'0'*64)
                source.assert_not_called()

    def test_only_exact_archived_plan_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'plan.json'; path.write_text(json.dumps(plan()))
            with patch.object(release,'source_report',return_value=(report(),'4'*64)):
                self.assertEqual(release.load_plan(path)['image_id'],ID)
                data=plan();data['target']='another-user/repository:latest';path.write_text(json.dumps(data))
                with self.assertRaises(ValueError): release.load_plan(path)

    def test_registry_failure_does_not_pin_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            args=argparse.Namespace(build=13,component='application',request=1,plan=Path(directory)/'plan.json')
            with patch.object(release,'source_report',return_value=(report(),'4'*64)), \
                 patch.object(release,'registry_manifest',side_effect=TimeoutError), \
                 patch.object(release,'command') as command:
                with self.assertRaises(TimeoutError): release.prepare(args)
                command.assert_not_called()
                self.assertFalse(args.plan.exists())

class PublicationFlowChecks(unittest.TestCase):
    def run_publication(self, directory, remote_after, login_result=0):
        args=argparse.Namespace(plan=Path(directory)/'release-plan.json',expected_hash='a'*64)
        calls=[]
        def docker(args, **kwargs):
            calls.append((args,kwargs))
            return SimpleNamespace(returncode=login_result if 'login' in args else 0,
                                   stdout='stub progress',stderr='')
        output=io.StringIO()
        with patch.dict(os.environ, {'PIPER_RELEASE_APPROVED':'yes','DOCKERHUB_USER':'cooper992',
                                    'DOCKERHUB_TOKEN':'TEST_ONLY_NOT_A_CREDENTIAL'}), \
             patch.object(release,'load_plan',return_value=plan()), \
             patch.object(release,'locked',side_effect=lambda *_: nullcontext()), \
             patch.object(release,'image_info',side_effect=[image(),None]), \
             patch.object(release,'registry_manifest',side_effect=[None,remote_after]), \
             patch.object(release,'command') as command, \
             patch.object(release.subprocess,'run',side_effect=docker), redirect_stdout(output):
            try:
                release.publish(args)
            except (ValueError,RuntimeError):
                pass
        self.assertNotIn('TEST_ONLY_NOT_A_CREDENTIAL',output.getvalue())
        for argv,kwargs in calls:
            self.assertNotIn('TEST_ONLY_NOT_A_CREDENTIAL',' '.join(argv))
            self.assertNotIn('DOCKERHUB_TOKEN',kwargs['env'])
            self.assertFalse(Path(argv[2]).exists(), 'Temporary Docker auth directory remains')
        return json.loads((Path(directory)/'publication.json').read_text()),calls

    def test_pushed_image_must_match_remote_config(self):
        with tempfile.TemporaryDirectory() as directory:
            result,calls=self.run_publication(directory,{'image_id':ID,'manifest_digest':DIGEST})
            self.assertEqual(result['result'],'PASS')
            self.assertEqual(result['manifest_digest'],DIGEST)
            self.assertEqual(len(calls),2)
            self.assertIn('--password-stdin',calls[0][0])

    def test_failed_login_cleans_auth_and_never_pushes(self):
        with tempfile.TemporaryDirectory() as directory:
            result,calls=self.run_publication(directory,None,login_result=1)
            self.assertEqual(result['result'],'FAIL')
            self.assertEqual(len(calls),1)

    def test_wrong_remote_after_push_remains_failed(self):
        with tempfile.TemporaryDirectory() as directory:
            result,calls=self.run_publication(directory,{'image_id':'sha256:'+'9'*64,'manifest_digest':DIGEST})
            self.assertEqual(result['result'],'FAIL')

class ManifestChecks(unittest.TestCase):
    def fixtures(self, platform=None):
        child=json.dumps({'schemaVersion':2,'mediaType':'application/vnd.oci.image.manifest.v1+json',
                          'config':{'digest':ID}}).encode()
        child_id='sha256:'+hashlib.sha256(child).hexdigest()
        root={'schemaVersion':2,'mediaType':'application/vnd.oci.image.index.v1+json','manifests':[
            {'digest':child_id,'platform':platform or {'os':'linux','architecture':'amd64'}},
            {'digest':DIGEST,'platform':{'os':'unknown','architecture':'unknown'},
             'annotations':{'vnd.docker.reference.type':'attestation-manifest'}}]}
        body=json.dumps(root).encode()
        root_id='sha256:'+hashlib.sha256(body).hexdigest()
        return body,root_id,child,child_id

    def test_oci_index_with_attestation_preserves_descriptor_id(self):
        body,root_id,child,child_id=self.fixtures()
        data=release.manifest_details(body,root_id,lambda reference:(child,child_id))
        self.assertEqual(data['image_id'],root_id)
        self.assertEqual(data['config_digest'],ID)
        self.assertEqual(data['platform_manifest_digest'],child_id)
        candidate=plan();candidate['image_id']=root_id
        release.check_remote(data,candidate)
        release.check_remote(data,plan())  # Classic store identifies the same config.

    def test_classic_manifest_uses_configuration_identity(self):
        _,_,child,child_id=self.fixtures()
        data=release.manifest_details(child,child_id,lambda _: self.fail('Unexpected nested fetch'))
        self.assertEqual(data['image_id'],ID)

    def test_wrong_architecture_is_rejected(self):
        body,root_id,child,child_id=self.fixtures({'os':'linux','architecture':'arm64'})
        with self.assertRaises(ValueError):
            release.manifest_details(body,root_id,lambda reference:(child,child_id))

    def test_digest_mismatch_is_rejected(self):
        body,root_id,child,child_id=self.fixtures()
        with self.assertRaises(ValueError):
            release.manifest_details(body,DIGEST,lambda reference:(child,child_id))
        with self.assertRaises(ValueError):
            release.manifest_details(body,root_id,lambda reference:(child+b'corrupt',child_id))

if __name__ == '__main__': unittest.main()
