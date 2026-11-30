"""Reuse a validated reading only when a restatement changes history metadata."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
from public_directional_release import validate_directional_release
from release_common import stable_hash, write_json


def reading_inputs(release):
    def row(value):
        value = copy.deepcopy(value)
        value.pop('possible_duplicate_record', None)
        value.pop('novelty_status', None)
        eid = value.get('event_id')
        if 'article_id' in value:
            value.setdefault('original_event_id', eid)
        elif eid:
            value.setdefault('original_event_ids', [eid])
        for field in ('member_article_ids', 'original_event_ids'):
            if field in value:
                value[field] = sorted(value[field])
        return value
    def rows(values):
        return sorted((row(value) for value in values), key=lambda value: stable_hash(value))
    return {
        **{key: release.get(key) for key in ('release_id', 'period_start', 'period_end')},
        'evidence': rows(release.get('evidence', [])),
        'units': {key: rows(values) for key, values in (release.get('units') or {}).items()},
    }


def rebind(original, updated, relationship):
    if not relationship.get('directional_summary'):
        raise ValueError('Only a complete, validated directional reading can be rebound')
    validate_directional_release(original, relationship)
    if reading_inputs(original) != reading_inputs(updated):
        raise ValueError('Source, event membership, classification or other reading inputs changed')
    result = copy.deepcopy(relationship)
    result['source_release_sha256'] = updated['content_sha256']
    events = {row['event_id']: row for row in updated['evidence']}
    for row in result['evidence']:
        row['novelty_status'] = events[row['event_id']].get('novelty_status')
    result['source_revision_rebind'] = {
        'policy': 'unchanged_reading_inputs_v1',
        'previous_source_release_sha256': original['content_sha256'],
        'source_release_sha256': updated['content_sha256'],
        'reading_inputs_sha256': stable_hash(reading_inputs(updated)),
        'reason': 'History metadata changed; source inputs and existing readings are unchanged.',
    }
    validate_directional_release(updated, result)
    result['content_sha256'] = stable_hash({key: value for key, value in result.items() if key != 'content_sha256'})
    return result


def plan_rebind(root, original, updated):
    """Prepare paired writes without altering either artifact on a failed check."""
    path = root / 'data/symbiosis/weekly' / (updated['release_id'] + '.json')
    if not path.exists():
        return []
    payload = json.loads(path.read_text())
    if payload.get('source_release_sha256') == updated['content_sha256']:
        return []
    result = rebind(original, updated, payload)
    writes = [(path, result)]
    current = root / 'data/symbiosis/current.json'
    if current.exists():
        live = json.loads(current.read_text())
        if live.get('release_id') == updated['release_id']:
            # Never replace a different accepted current reading with the weekly one.
            writes.append((current, rebind(original, updated, live)))
    return writes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release-id')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    current = json.loads((root / 'data/releases/current.json').read_text())
    rid = args.release_id or current['release_id']
    updated = json.loads((root / 'data/releases/weekly' / (rid + '.json')).read_text())
    relationship = json.loads((root / 'data/symbiosis/weekly' / (rid + '.json')).read_text())
    if relationship['source_release_sha256'] == updated['content_sha256']:
        print('Relationship revision already matches ' + rid)
        return
    originals = [json.loads(path.read_text()) for path in
                 (root / 'data/releases/weekly/archive' / rid).glob('revision-*.json')]
    matches = [value for value in originals if value.get('content_sha256') == relationship['source_release_sha256']]
    if len(matches) != 1:
        raise ValueError('Cannot identify the exact original release revision')
    writes = plan_rebind(root, matches[0], updated)
    for path, payload in writes:
        write_json(path, payload)
    print('Rebound ' + rid + ' with unchanged reading inputs; no model calls.')


if __name__ == '__main__':
    main()
