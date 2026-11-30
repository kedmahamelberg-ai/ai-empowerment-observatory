import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from rebind_relationship_revision import rebind, plan_rebind
from public_directional_release import validate_directional_release
from test_public_signal_audit import fixture


class RevisionRebind(unittest.TestCase):
    def test_history_metadata_changes_preserve_readings_and_review_status(self):
        original, reading = fixture()
        updated = copy.deepcopy(original)
        updated['content_sha256'] = 'new-metadata-revision'
        for row in updated['evidence']:
            row['original_event_ids'] = [row['event_id']]
            row['possible_duplicate_record'] = False
        result = rebind(original, updated, reading)
        validate_directional_release(updated, result)
        for before, after in zip(reading['evidence'], result['evidence']):
            self.assertEqual(before['axes'], after['axes'])
            self.assertEqual(before.get('reviewed'), after.get('reviewed'))
        self.assertEqual(result['source_revision_rebind']['previous_source_release_sha256'], original['content_sha256'])

    def test_changed_source_or_membership_or_unknown_input_cannot_be_rebound(self):
        for field, value in [('sources', []), ('event_id', 'foreign-event'),
                             ('classification', {'ai_relevant': False}),
                             ('new_reading_input', 'changed')]:
            with self.subTest(field=field):
                original, reading = fixture()
                updated = copy.deepcopy(original)
                updated['content_sha256'] = 'new'
                updated['evidence'][0][field] = value
                with self.assertRaises(ValueError):
                    rebind(original, updated, reading)

    def test_invalid_prior_reading_cannot_be_rebound(self):
        original, reading = fixture()
        reading['source_release_sha256'] = 'unrelated'
        with self.assertRaises(ValueError):
            rebind(original, original, reading)

    def test_paired_write_plan_is_side_effect_free_and_preserves_current_review(self):
        original, reading = fixture()
        updated = copy.deepcopy(original); updated['content_sha256'] = 'new'
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); base = root/'data/symbiosis'; (base/'weekly').mkdir(parents=True)
            weekly = base/'weekly'/(original['release_id']+'.json')
            weekly.write_text(json.dumps(reading))
            current = base/'current.json'; distinct = copy.deepcopy(reading)
            distinct['evidence'][0]['reviewed'] = True
            current.write_text(json.dumps(distinct))
            before = current.read_text()
            writes = plan_rebind(root, original, updated)
            self.assertEqual(current.read_text(), before)
            self.assertEqual(len(writes), 2)
            self.assertTrue(writes[1][1]['evidence'][0]['reviewed'])
