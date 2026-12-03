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
  self.assertFalse(m.only_consent_assets(['analytics.js','data/brief/current.json']))
  self.assertFalse(m.only_consent_assets([]))
 def test_incomplete_artifact_is_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   with self.assertRaises(RuntimeError):m.overlay(pathlib.Path(folder),pathlib.Path(folder))
