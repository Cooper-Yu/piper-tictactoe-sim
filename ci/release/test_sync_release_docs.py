import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import sync_release_docs as s

class DocsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tree=Path(self.tmp.name)
        for f in ('compose.yaml','compose.windows.yaml','README.md','docs/dockerhub/application.md','docs/dockerhub/simulation.md'):
            p=self.tree/f;p.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(s.SOURCE/f,p)
        self.plan={'component':'application','target':'cooper992/piper-tictactoe-application:build-15-'+('a'*12),'source_build':15,'revision':'a'*40}
    def test_same_release_is_noop(self):
        self.plan.update(source_build=13,revision='1753858018f70040a132902b60cb885f10ca98a4',target='cooper992/piper-tictactoe-application:build-13-1753858018f7')
        before={str(p):p.read_bytes() for p in self.tree.rglob('*') if p.is_file()}
        s.render(self.tree,self.plan)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.tree.rglob('*') if p.is_file()})
    def test_application_updates_both_and_preserves_history(self):
        p=self.tree/'docs/dockerhub/application.md'
        history=p.read_text().split('## Changelog\n')[1]
        refs=s.render(self.tree,self.plan)
        self.assertEqual(refs['application'],self.plan['target'])
        self.assertIn(history,p.read_text())
        self.assertIn('### build-15-aaaaaaaaaaaa',p.read_text())
        once=p.read_text();s.render(self.tree,self.plan);self.assertEqual(once,p.read_text())
    def test_simulation_updates_companion_overview(self):
        self.plan.update(component='simulation',target='cooper992/piper-tictactoe-simulation:build-15-aaaaaaaaaaaa')
        s.render(self.tree,self.plan)
        self.assertIn('`build-15-aaaaaaaaaaaa`',(self.tree/'docs/dockerhub/application.md').read_text())
        text=(self.tree/'docs/dockerhub/simulation.md').read_text()
        self.assertEqual(text.split('## Changelog')[0].count(self.plan['target']),4)
    def test_older_release_rejected(self):
        self.plan['source_build']=12
        with self.assertRaisesRegex(ValueError,'newer'):s.render(self.tree,self.plan)
    def test_compose_disagreement_rejected(self):
        p=self.tree/'compose.windows.yaml';p.write_text(p.read_text().replace('build-13-','build-99-'))
        with self.assertRaisesRegex(ValueError,'disagree'):s.render(self.tree,self.plan)
    def test_missing_managed_field_rejected(self):
        (self.tree/'README.md').write_text('Manual replacement')
        with self.assertRaisesRegex(ValueError,'one managed'):s.render(self.tree,self.plan)
    def test_remote_edit_preserved(self):
        with self.assertRaisesRegex(ValueError,'manual'):s.drift_check('user edit','old','desired')
    def test_retry_after_partial_sync(self):
        s.drift_check('desired','old','desired')
        s.drift_check('old','old','desired')
    def test_failed_publication_cannot_sync(self):
        plan=self.tree/'release-plan.json';plan.write_text('{}')
        self.plan.update(image_id='sha256:abc')
        (self.tree/'publication.json').write_text(json.dumps(dict(self.plan,result='FAIL')))
        args=type('Args',(),dict(plan=plan,expected_hash='a'*64))()
        with patch.object(s.release,'load_plan',return_value=self.plan),patch.object(s,'api') as api:
            with self.assertRaisesRegex(ValueError,'did not pass'):s.sync(args)
            api.assert_not_called()
    def test_publication_target_mismatch_rejected(self):
        plan=self.tree/'release-plan.json';plan.write_text('{}')
        self.plan.update(image_id='sha256:abc')
        (self.tree/'publication.json').write_text(json.dumps(dict(self.plan,target='different',result='PASS')))
        args=type('Args',(),dict(plan=plan,expected_hash='a'*64))()
        with patch.object(s.release,'load_plan',return_value=self.plan),patch.object(s,'api') as api:
            with self.assertRaisesRegex(ValueError,'target'):s.sync(args)
            api.assert_not_called()

if __name__=='__main__':unittest.main()
