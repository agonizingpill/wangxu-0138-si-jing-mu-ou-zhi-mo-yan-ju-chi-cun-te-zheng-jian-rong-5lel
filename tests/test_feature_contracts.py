"""排练台特征契约的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class FeatureContractsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-feature-contract', {'code': 'FEAT-V2', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-feature-contract', {'code': 'FEAT-V2'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'FEAT-V2', 'epoch': 'v2', 'accepts_legacy': 1, 'max_age': 180, 'extra_error': 0.02, 'fallback': 'manual_gauge', 'owner': '技台 3 组'}
        payload['code'] = ' bad / internal '
        self.rejected('register-feature-contract', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-feature-contract')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-feature-contract', {'code': 'FEAT-V2', 'epoch': 'v2', 'accepts_legacy': 1, 'max_age': 180, 'extra_error': 0.02, 'fallback': 'manual_gauge', 'owner': '技台 3 组'}, 'duplicate_code')
        history = self.call('revisions-feature-contract', {'code': 'FEAT-V2'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'FEAT-V2')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-feature-contract', {'code': 'FEAT-V2', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-feature-contract', {'code': 'FEAT-V2'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-feature-contract', {'code': 'FEAT-V2', 'if_revision': 1})
        self.assertNotIn('FEAT-V2', [row['code'] for row in self.call('browse-feature-contract')['items']])
        changes = self.call('revisions-feature-contract', {'code': 'FEAT-V2'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-feature-contract', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-feature-contract', {'epoch': 'v2'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'FEAT-V2' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-feature-contract', {'code': 'FEAT-V2', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-feature-contract', {'code': 'FEAT-V2'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-feature-contract', {'code': 'FEAT-V2', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-feature-contract', {'code': 'FEAT-V2'})['revisions']), 1)

    def test_legacy_projection_adds_error_not_fake_precision(self):
        result = self.call('project-thread-feature', {'contract': 'FEAT-V2', 'guide': 'SLOT-22', 'at': 300})
        self.assertEqual(result['status'], 'legacy')
        self.assertEqual(result['upper_mm'], 1.99)

    def test_stale_prior_version_falls_back(self):
        result = self.call('project-thread-feature', {'contract': 'FEAT-V2', 'guide': 'SLOT-22', 'at': 381})
        self.assertEqual(result['reason'], 'sample_unavailable')
