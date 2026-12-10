"""量具台账的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class CalipersTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-caliper', {'code': 'C-11', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-caliper', {'code': 'C-11'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'C-11', 'unit': 'cm', 'offset_mm': 0.01, 'uncertainty_mm': 0.02, 'expires_at': 1000, 'firmware': 'v1', 'standard': '教学塑料标准尺'}
        payload['code'] = ' bad / internal '
        self.rejected('register-caliper', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-caliper')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-caliper', {'code': 'C-11', 'unit': 'cm', 'offset_mm': 0.01, 'uncertainty_mm': 0.02, 'expires_at': 1000, 'firmware': 'v1', 'standard': '教学塑料标准尺'}, 'duplicate_code')
        history = self.call('revisions-caliper', {'code': 'C-11'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'C-11')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-caliper', {'code': 'C-11', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-caliper', {'code': 'C-11'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-caliper', {'code': 'C-11', 'if_revision': 1})
        self.assertNotIn('C-11', [row['code'] for row in self.call('browse-caliper')['items']])
        changes = self.call('revisions-caliper', {'code': 'C-11'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-caliper', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-caliper', {'unit': 'cm'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'C-11' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-caliper', {'code': 'C-11', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-caliper', {'code': 'C-11'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-caliper', {'code': 'C-11', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-caliper', {'code': 'C-11'})['revisions']), 1)

    def test_cm_samples_and_offset_become_mm(self):
        result = self.call('convert-caliper-reading', {'code': 'C-11', 'reading': 0.194, 'at': 300})
        self.assertEqual(result['reading_mm'], 1.95)
        self.assertEqual(result['upper_mm'], 1.97)

    def test_expired_instrument_has_no_projection(self):
        result = self.call('convert-caliper-reading', {'code': 'C-11', 'reading': 0.194, 'at': 1000})
        self.assertEqual(result['status'], 'expired_instrument')
