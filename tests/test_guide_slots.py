"""纸偶导孔的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class GuideSlotsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-guide-slot', {'code': 'SLOT-22', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-guide-slot', {'code': 'SLOT-22'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'SLOT-22', 'puppet': 'RAINBIRD', 'opening_mm': 2.2, 'depth_mm': 4.3, 'margin_mm': 0.1, 'assembly': 'paper-model', 'reference': '桌面纸偶悬线盒蓝图'}
        payload['code'] = ' bad / internal '
        self.rejected('register-guide-slot', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-guide-slot')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-guide-slot', {'code': 'SLOT-22', 'puppet': 'RAINBIRD', 'opening_mm': 2.2, 'depth_mm': 4.3, 'margin_mm': 0.1, 'assembly': 'paper-model', 'reference': '桌面纸偶悬线盒蓝图'}, 'duplicate_code')
        history = self.call('revisions-guide-slot', {'code': 'SLOT-22'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'SLOT-22')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-guide-slot', {'code': 'SLOT-22', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-guide-slot', {'code': 'SLOT-22'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-guide-slot', {'code': 'SLOT-22', 'if_revision': 1})
        self.assertNotIn('SLOT-22', [row['code'] for row in self.call('browse-guide-slot')['items']])
        changes = self.call('revisions-guide-slot', {'code': 'SLOT-22'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-guide-slot', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-guide-slot', {'puppet': 'RAINBIRD'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'SLOT-22' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-guide-slot', {'code': 'SLOT-22', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-guide-slot', {'code': 'SLOT-22'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-guide-slot', {'code': 'SLOT-22', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-guide-slot', {'code': 'SLOT-22'})['revisions']), 1)

    def test_edge_margin_is_doubled(self):
        result = self.call('guide-clearance', {'code': 'SLOT-22'})
        self.assertEqual(result['maximum_mm'], 2.0)

    def test_unknown_model_id(self):
        self.rejected('guide-clearance', {'code': 'SLOT-00'}, 'unknown_reference')
