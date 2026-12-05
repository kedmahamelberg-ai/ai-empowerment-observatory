import importlib.util,pathlib,tempfile,unittest
spec=importlib.util.spec_from_file_location('consent',pathlib.Path(__file__).resolve().parents[1]/'scripts/publish_consent_assets.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ConsentAssetPublicationTests(unittest.TestCase):
 def test_data_and_articles_remain_byte_identical(self):
  with tempfile.TemporaryDirectory() as folder:
   root=pathlib.Path(folder);src=root/'src';site=root/'site'
   for base in [src,site]:
    for path,text in [('index.html','<script src="/analytics.js"></script>'),('analytics.js','old'),('privacy/index.html','old'),('data/brief/current.json','{"id":"approved"}'),('story/a/index.html','approved article')]:
     f=base/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text)
   (src/'analytics.js').write_text('new consent');(src/'privacy/index.html').write_text('new notice')
   result=m.overlay(src,site)
   self.assertEqual(result['changed_assets'],['analytics.js','privacy/index.html']);self.assertEqual((site/'story/a/index.html').read_text(),'approved article')
   self.assertEqual((site/'data/brief/current.json').read_text(),'{"id":"approved"}')
 def test_only_exact_consent_paths_take_the_static_path(self):
  self.assertTrue(m.only_consent_assets(['analytics.js','privacy/index.html']))
  self.assertTrue(m.only_consent_assets(['analytics.js','tests/google-consent.test.cjs','scripts/publish_consent_assets.py','tests/test_consent_asset_publication.py','.github/workflows/repository-integrity.yml','ops/page-view-tracking.md']))
  self.assertFalse(m.only_consent_assets(['analytics.js','data/brief/current.json']))
  self.assertFalse(m.only_consent_assets([]))
 def test_incomplete_artifact_is_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   with self.assertRaises(RuntimeError):m.overlay(pathlib.Path(folder),pathlib.Path(folder))
 def test_reconstruction_rejects_an_altered_article(self):
  with tempfile.TemporaryDirectory() as folder:
   site=pathlib.Path(folder);(site/'index.html').write_text('approved')
   receipt={'files':m.hashes(site)}
   m.verify_reconstruction(site,receipt)
   (site/'index.html').write_text('altered')
   with self.assertRaises(RuntimeError):m.verify_reconstruction(site,receipt)
 def test_manifest_records_the_source_snapshot_for_future_expired_artifacts(self):
  from unittest.mock import patch
  import json,os
  with tempfile.TemporaryDirectory() as folder:
   site=pathlib.Path(folder);p=site/'data/brief/current.json';p.parent.mkdir(parents=True);p.write_text('{}')
   with patch.dict(os.environ,{'GITHUB_RUN_ID':'123'}):m.record(site,'a'*40)
   receipt=json.loads((site/m.RECEIPT).read_text());self.assertEqual(receipt['run_id'],123)
   self.assertEqual(receipt['source_commit'],'a'*40);self.assertNotIn(m.RECEIPT,receipt['files'])
 def test_baseline_uses_the_latest_successful_deployment_not_an_older_artifact(self):
  from unittest.mock import patch
  def api(path):
   if 'deployments?' in path:return [{'id':3},{'id':2},{'id':1}]
   if '/3/' in path:return [{'state':'failure'}]
   if '/2/' in path:return [{'state':'success','log_url':'https://github.com/owner/repo/actions/runs/222/job/9'}]
   raise AssertionError('Older deployment must not be used')
  with patch.object(m,'api',side_effect=api):self.assertEqual(m.latest_deployed_run('owner/repo',999),222)
