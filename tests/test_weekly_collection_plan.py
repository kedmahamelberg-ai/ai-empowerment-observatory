import sys
import unittest
import yaml
from datetime import date, datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from plan_weekly_collection import plan
from release_common import date_for_article, previous_complete_week

class WeeklyCollectionPlan(unittest.TestCase):
    def test_next_monday(self):
        result=plan(date(2026,9,7))
        self.assertEqual((result['release_id'],result['period_start'],result['period_end']),('2026-W36','2026-08-31','2026-09-06'))
        self.assertEqual((result['markets'],result['searches']),(5,6))

    def test_year_boundary_and_sunday_do_not_make_partial_weeks(self):
        self.assertEqual(plan(date(2027,1,4))['release_id'],'2026-W53')
        self.assertEqual(plan(date(2026,9,6))['period_end'],'2026-08-30')

    def test_after_midnight_schedule_selects_completed_week_while_utc_is_sunday(self):
        # Cover summer time, winter time, both DST changes, and the ISO year.
        for stamp, release_id in (
            ('2026-10-11T22:17:00+00:00', '2026-W41'),
            ('2026-11-01T23:17:00+00:00', '2026-W44'),
            ('2026-03-29T22:17:00+00:00', '2026-W13'),
            ('2026-10-25T23:17:00+00:00', '2026-W43'),
            ('2027-01-03T23:17:00+00:00', '2026-W53'),
        ):
            with self.subTest(stamp=stamp):
                self.assertEqual(plan(datetime.fromisoformat(stamp))['release_id'], release_id)

    def test_sunday_1600_cutoff_in_both_seasons_and_iso_year(self):
        for stamp, expected in (
            ('2026-12-13T14:59:59+00:00', '2026-W49'),
            ('2026-12-13T15:00:00+00:00', '2026-W50'),
            ('2026-07-12T13:59:59+00:00', '2026-W27'),
            ('2026-07-12T14:00:00+00:00', '2026-W28'),
            ('2026-03-29T14:00:00+00:00', '2026-W13'),
            ('2026-10-25T15:00:00+00:00', '2026-W43'),
            ('2027-01-03T15:00:00+00:00', '2026-W53'),
            ('2026-12-13T23:59:59+01:00', '2026-W50'),
            ('2026-12-14T00:00:00+01:00', '2026-W50'),
        ):
            with self.subTest(stamp=stamp):
                self.assertEqual(plan(datetime.fromisoformat(stamp))['release_id'], expected)

    def test_publication_dates_keep_buffer_articles_outside_week(self):
        period=previous_complete_week(date(2026,9,7))
        for stamp, expected in [('2026-08-30T12:00:00Z',False),('2026-08-31T12:00:00Z',True),('2026-09-06T21:59:59Z',True),('2026-09-06T22:00:00Z',False)]:
            self.assertEqual(period.contains(date_for_article({'published_at':stamp,'first_seen_at':'2026-09-07T01:00:00Z'})),expected)

    def test_weekly_preflight_and_relationship_jobs_share_the_pinned_week(self):
        root=Path(__file__).resolve().parents[1]
        jobs=yaml.safe_load((root/'.github/workflows/weekly-observatory.yml').read_text())['jobs']
        self.assertTrue(any('unittest discover' in s.get('run','') for s in jobs['plan']['steps']))
        self.assertEqual(jobs['collect']['needs'], 'plan')
        for name in ('relationship-release-boundary', 'classify-relationships', 'relationship-signal'):
            self.assertIn('plan', jobs[name]['needs'])
            self.assertEqual(jobs[name]['with']['release_id'], '${{ needs.plan.outputs.release_id }}')

    def test_schedule_and_recovery_use_amsterdam_sunday_afternoon(self):
        root = Path(__file__).resolve().parents[1]
        # BaseLoader preserves the GitHub YAML key "on" as a string.
        pipeline = yaml.load((root / '.github/workflows/weekly-observatory.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(pipeline['on']['schedule'], [
            {'cron': '0 16 * * 0', 'timezone': 'Europe/Amsterdam'},
            {'cron': '7 14,15 * * 0'},
            {'cron': '37 15,16 * * 0'},
        ])
        watchdog = yaml.load((root / '.github/workflows/ensure-weekly-observatory.yml').read_text(), Loader=yaml.BaseLoader)
        schedules = watchdog['on']['schedule']
        self.assertEqual(schedules, [
            {'cron': '17,47 16 * * 0', 'timezone': 'Europe/Amsterdam'},
            {'cron': '17 18,21 * * 0', 'timezone': 'Europe/Amsterdam'},
            {'cron': '23,53 14-22 * * 0'},
            {'cron': '17 2,7,10 * * 1', 'timezone': 'Europe/Amsterdam'},
        ])
