"""线径读数列的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class DiameterSamplesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-diameter-sample', {'code': 'D-15', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-diameter-sample', {'code': 'D-15'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'D-15', 'guide': 'SLOT-22', 'caliper': 'C-11', 'reading': 0.194, 'observed': 200, 'fixture': 'blue-thread', 'confidence': 0.95, 'meter_seen': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-diameter-sample', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-diameter-sample')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-diameter-sample', {'code': 'D-15', 'guide': 'SLOT-22', 'caliper': 'C-11', 'reading': 0.194, 'observed': 200, 'fixture': 'blue-thread', 'confidence': 0.95, 'meter_seen': 1}, 'duplicate_code')
        history = self.call('revisions-diameter-sample', {'code': 'D-15'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'D-15')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-diameter-sample', {'code': 'D-15', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-diameter-sample', {'code': 'D-15'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-diameter-sample', {'code': 'D-15', 'if_revision': 1})
        self.assertNotIn('D-15', [row['code'] for row in self.call('browse-diameter-sample')['items']])
        changes = self.call('revisions-diameter-sample', {'code': 'D-15'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-diameter-sample', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-diameter-sample', {'guide': 'SLOT-22'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'D-15' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-diameter-sample', {'code': 'D-15', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-diameter-sample', {'code': 'D-15'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-diameter-sample', {'code': 'D-15', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-diameter-sample', {'code': 'D-15'})['revisions']), 1)

    def test_observed_before_query(self):
        result = self.call('diameter-at-time', {'guide': 'SLOT-22', 'at': 199, 'ttl': 160})
        self.assertEqual(result['status'], 'no_fresh_sample')

    def test_quality_and_age_present(self):
        result = self.call('diameter-at-time', {'guide': 'SLOT-22', 'at': 310, 'ttl': 140})
        self.assertEqual(result['status'], 'usable_sample')
        self.assertEqual(result['age'], 110)
