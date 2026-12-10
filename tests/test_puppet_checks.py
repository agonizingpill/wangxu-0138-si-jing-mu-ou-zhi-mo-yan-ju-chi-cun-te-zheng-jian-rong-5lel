"""排练适配判据的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PuppetChecksTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-puppet-check', {'code': 'FIT-RAIN', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-puppet-check', {'code': 'FIT-RAIN'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'FIT-RAIN', 'guide': 'SLOT-22', 'contract': 'FEAT-V2', 'expected_fixture': 'blue-thread', 'verified_guide': 1, 'minimum_mm': 1.8, 'witness': '纸偶演练 12 号签'}
        payload['code'] = ' bad / internal '
        self.rejected('register-puppet-check', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-puppet-check')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-puppet-check', {'code': 'FIT-RAIN', 'guide': 'SLOT-22', 'contract': 'FEAT-V2', 'expected_fixture': 'blue-thread', 'verified_guide': 1, 'minimum_mm': 1.8, 'witness': '纸偶演练 12 号签'}, 'duplicate_code')
        history = self.call('revisions-puppet-check', {'code': 'FIT-RAIN'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'FIT-RAIN')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-puppet-check', {'code': 'FIT-RAIN', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-puppet-check', {'code': 'FIT-RAIN'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-puppet-check', {'code': 'FIT-RAIN', 'if_revision': 1})
        self.assertNotIn('FIT-RAIN', [row['code'] for row in self.call('browse-puppet-check')['items']])
        changes = self.call('revisions-puppet-check', {'code': 'FIT-RAIN'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-puppet-check', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-puppet-check', {'guide': 'SLOT-22'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'FIT-RAIN' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-puppet-check', {'code': 'FIT-RAIN', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-puppet-check', {'code': 'FIT-RAIN'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-puppet-check', {'code': 'FIT-RAIN', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-puppet-check', {'code': 'FIT-RAIN'})['revisions']), 1)

    def test_caliper_revision_invalidates_measurement_without_renumbering_sample(self):
        self.call('revise-caliper',{'code':'C-11','if_revision':1,'offset_mm':0.03})
        result = self.call('decide-puppet-fit',{'code':'FIT-RAIN','at':300})
        self.assertEqual(result['status'],'manual_gauge')
        self.assertEqual(result['reason'],'sample_unavailable')

    def test_direct_fit_abstains_if_uncertainty_crosses_edge(self):
        self.call('revise-feature-contract',{'code':'FEAT-V2','if_revision':1,'extra_error':0.08})
        result = self.call('decide-puppet-fit',{'code':'FIT-RAIN','at':300})
        self.assertEqual(result['reason'],'uncertain_fit')

    def test_guide_geometry_revision_reopens_fit_instruction(self):
        self.call('revise-guide-slot', {'code':'SLOT-22','if_revision':1,'opening_mm':2.6})
        updated = self.call('decide-puppet-fit', {'code':'FIT-RAIN','at':300})
        self.assertEqual(updated['reason'], 'guide_changed')
        self.assertEqual(self.call('guide-clearance', {'code':'SLOT-22'})['guide_revision'], 2)

    def test_one_version_backward_policy_does_not_accept_two(self):
        self.call('revise-feature-contract', {'code':'FEAT-V2','if_revision':1,'epoch':'v3'})
        result = self.call('project-thread-feature', {'contract':'FEAT-V2','guide':'SLOT-22','at':300})
        self.assertEqual(result['status'], 'manual_gauge')
        self.assertEqual(result['reason'], 'incompatible_firmware')

    def test_exact_age_boundary_is_inclusive(self):
        fit = self.call('decide-puppet-fit', {'code':'FIT-RAIN','at':380})
        expired = self.call('decide-puppet-fit', {'code':'FIT-RAIN','at':381})
        self.assertEqual(fit['age'], 180)
        self.assertEqual(expired['reason'], 'sample_unavailable')

    def test_clearance_honors_model_error_range(self):
        result = self.call('decide-puppet-fit', {'code': 'FIT-RAIN', 'at': 300})
        self.assertEqual(result['status'], 'model_fit')
        self.assertEqual(result['range_mm'], [1.91, 1.99])
