"""A weekly reusable publisher cannot request rights its caller did not grant."""
import copy
import unittest
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
LEVEL={'none':0,'read':1,'write':2}

def permission_gaps(parent,child):
    return {name for name,level in child.items()
            if LEVEL[level]>LEVEL[parent.get(name,'none')]}

class ReviewWorkflowPermissions(unittest.TestCase):
    def test_scheduled_article_recovery_grants_each_reusable_child_permissions(self):
        """The observed pre-job startup failure came from this scheduled caller."""
        entry = ROOT / '.github/workflows/recover-article-bodies.yml'
        caller = yaml.load(entry.read_text(), Loader=yaml.BaseLoader)
        checked = []
        for name, job in caller['jobs'].items():
            target = job.get('uses', '')
            if not target.startswith('./.github/workflows/'):
                continue
            child = yaml.load((ROOT / target[2:]).read_text(), Loader=yaml.BaseLoader)
            granted = job.get('permissions', caller.get('permissions', {}))
            self.assertFalse(permission_gaps(granted, child.get('permissions', {})), name)
            checked.append(name)
        self.assertEqual(len(checked), 4)

    def test_article_recovery_keeps_write_scope_and_adds_only_required_reads(self):
        path = ROOT / '.github/workflows/recover-article-bodies.yml'
        caller = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        before = {'contents': 'write', 'pages': 'write', 'id-token': 'write'}
        self.assertEqual({key: value for key, value in caller['permissions'].items()
                          if value == 'write'}, before)
        self.assertEqual({key: value for key, value in caller['permissions'].items()
                          if value == 'read'}, {'actions': 'read', 'deployments': 'read'})

    def test_scheduled_review_grants_every_direct_reusable_workflow_its_required_rights(self):
        entry=ROOT/'.github/workflows/prepare-symbiosis-review.yml'
        caller=yaml.load(entry.read_text(),Loader=yaml.BaseLoader)
        checked=[]
        for name,job in caller['jobs'].items():
            target=job.get('uses','')
            if not target.startswith('./.github/workflows/'):
                continue
            child=yaml.load((ROOT/target[2:]).read_text(),Loader=yaml.BaseLoader)
            granted=job.get('permissions',caller.get('permissions',{}))
            self.assertFalse(permission_gaps(granted,child.get('permissions',{})),name)
            checked.append(name)
        self.assertEqual(len(checked),3)
    def test_prior_missing_read_grants_are_detected_without_expanding_write_access(self):
        caller={'contents':'write','pages':'write','id-token':'write'}
        publisher={**caller,'actions':'read','deployments':'read'}
        self.assertEqual(permission_gaps(caller,publisher),{'actions','deployments'})
        fixed={**caller,'actions':'read','deployments':'read'}
        self.assertFalse(permission_gaps(fixed,publisher))
        self.assertEqual({k:v for k,v in fixed.items() if v=='write'},caller)
