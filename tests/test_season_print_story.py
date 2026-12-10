"""季印线径底图故事的验收测试：96 场双尺版选版、120ms、重试不重复付印、
付印后尺记录修订不改变凭季号查到的结果，以及付印前更正并入。"""
import gc
import threading
import time

from runtime.dispatch import invoke
from runtime.errors import BusinessError
from runtime.storage import connect
from tests.setup_case import Scenario

OLD_SHOWS, OLD_MINUTES = 64, 5
NEW_SHOWS, NEW_MINUTES = 32, 30
TOTAL_SHOWS = OLD_SHOWS + NEW_SHOWS  # 96
OLD_TOTAL_MINUTES = OLD_SHOWS * OLD_MINUTES  # 320
NEW_TOTAL_MINUTES = NEW_SHOWS * NEW_MINUTES  # 960
BUDGET_MS = 120.0


def story_payload(season='S-2026-Q1', *, policy=None, base_version=None,
                  corrections=None, guide_prefix='HOLE'):
    shows = []
    for i in range(OLD_SHOWS):
        shows.append({
            'guide': f'{guide_prefix}-OLD-{i:03d}',
            'start_at': 1000 + i,
            'minutes': OLD_MINUTES,
            'ruler_version': 'old',
        })
    for i in range(NEW_SHOWS):
        shows.append({
            'guide': f'{guide_prefix}-NEW-{i:03d}',
            'start_at': 2000 + i,
            'minutes': NEW_MINUTES,
            'ruler': 'new',
        })
    body = {'season': season, 'shows': shows}
    if policy is not None:
        body['policy'] = policy
    if base_version is not None:
        body['base_version'] = base_version
    if corrections is not None:
        body['corrections'] = corrections
    return body


class SeasonPrintStoryTests(Scenario):
    def test_canonical_96_shows_selects_old_base_with_fewer_hangs(self):
        payload = story_payload()
        started = time.perf_counter()
        result = self.call('submit-season-base-map', payload, role='operator')
        elapsed_ms = (time.perf_counter() - started) * 1000

        self.assertEqual(result['season'], 'S-2026-Q1')
        self.assertEqual(result['status'], 'printed')
        # 默认准则：副图挂次最少 → 64 场旧尺作底图，32 场新尺挂副图。
        self.assertEqual(result['policy'], 'fewest_hangs')
        self.assertEqual(result['base_version'], 'old')
        self.assertEqual(result['base_firmware'], 'v1')
        self.assertEqual(result['selected_version'], 'old')
        self.assertEqual(result['base_edition'], 'old')
        self.assertEqual(result['supplement_version'], 'new')
        self.assertEqual(result['supplement_firmware'], 'v2')
        self.assertEqual(result['supplement_shows'], NEW_SHOWS)
        self.assertEqual(result['supplement_count'], NEW_SHOWS)
        self.assertEqual(result['supplement_minutes'], NEW_TOTAL_MINUTES)
        self.assertEqual(result['supplement_duration_minutes'], NEW_TOTAL_MINUTES)
        # 全季与分版对账：场数和分钟都对得上开演时用的尺。
        self.assertEqual(result['total_shows'], TOTAL_SHOWS)
        self.assertEqual(result['total_minutes'], OLD_TOTAL_MINUTES + NEW_TOTAL_MINUTES)
        self.assertEqual((result['old_shows'], result['old_minutes']),
                         (OLD_SHOWS, OLD_TOTAL_MINUTES))
        self.assertEqual((result['new_shows'], result['new_minutes']),
                         (NEW_SHOWS, NEW_TOTAL_MINUTES))
        self.assertEqual(result['versions']['old']['shows'], OLD_SHOWS)
        self.assertEqual(result['versions']['old']['minutes'], OLD_TOTAL_MINUTES)
        self.assertEqual(result['versions']['new']['firmware'], 'v2')
        self.assertEqual(result['plans']['old_base']['supplement_shows'], 32)
        self.assertEqual(result['plans']['new_base']['supplement_minutes'], OLD_TOTAL_MINUTES)
        self.assertEqual(len(result['lines']), TOTAL_SHOWS)
        self.assertLess(elapsed_ms, BUDGET_MS, f'submission took {elapsed_ms:.1f}ms')

    def test_query_by_season_returns_the_frozen_selection(self):
        first = self.call('submit-season-print', story_payload('S-QUERY'), role='operator')
        by_season = self.call('get-season-print', {'season': 'S-QUERY'}, 'viewer')
        by_code = self.call('get-season-base-map', {'code': 'S-QUERY'}, 'viewer')
        for got in (by_season, by_code):
            self.assertEqual(got['base_version'], first['base_version'])
            self.assertEqual(got['supplement_shows'], first['supplement_shows'])
            self.assertEqual(got['supplement_minutes'], first['supplement_minutes'])
            self.assertEqual(got['old_shows'], 64)
            self.assertEqual(got['new_minutes'], 960)
        history = self.call('revisions-season-print', {'season': 'S-QUERY'}, 'operator')
        self.assertEqual([row['action'] for row in history['revisions']], ['printed'])
        self.assertEqual(history['revisions'][0]['snapshot']['supplement_minutes'], 960)

    def test_retry_without_key_returns_identical_order_and_does_not_reprint(self):
        payload = story_payload('S-RETRY')
        first = self.call('submit-season-base-map', payload, role='operator')
        retry = self.call('submit-season-base-map', dict(payload), role='operator')
        self.assertEqual(first, retry)
        with connect(self.path) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_orders').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_lines').fetchone()[0], 96)
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_revisions').fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT base_version, supplement_shows, supplement_minutes "
                             "FROM season_print_orders").fetchone()[:],
                ('old', 32, 960),
            )

    def test_idempotency_key_replays_first_result_and_rejects_body_change(self):
        payload = story_payload('S-KEY')
        first = invoke('submit-season-base-map', payload, 'operator', self.path,
                       request_key='season-key-1')
        retry = invoke('submit-season-base-map', dict(payload), 'operator', self.path,
                       request_key='season-key-1')
        self.assertEqual(first, retry)
        with self.assertRaises(BusinessError) as raised:
            invoke('submit-season-base-map',
                   {**payload, 'policy': 'least_blocking'},
                   'operator', self.path, request_key='season-key-1')
        self.assertEqual(raised.exception.code, 'business_rule')
        with connect(self.path) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_orders').fetchone()[0], 1)
            # 通用回执重放不写第二次审计事件。
            self.assertEqual(
                conn.execute("SELECT count(*) FROM service_events WHERE operation='submit-season-base-map'")
                .fetchone()[0], 1)

    def test_changed_ruler_records_after_print_do_not_alter_the_order(self):
        self.call('register-caliper', {
            'code': 'C-OLD', 'unit': 'mm', 'offset_mm': 0.0, 'uncertainty_mm': 0.01,
            'expires_at': 100000, 'firmware': 'v1', 'standard': '旧尺台账'}, role='operator')
        self.call('register-caliper', {
            'code': 'C-NEW', 'unit': 'mm', 'offset_mm': 0.0, 'uncertainty_mm': 0.01,
            'expires_at': 100000, 'firmware': 'v2', 'standard': '新尺台账'}, role='operator')
        payload = story_payload('S-FREEZE')
        for line in payload['shows']:
            edition = line.get('ruler_version') or line.get('ruler')
            line['caliper'] = 'C-OLD' if edition == 'old' else 'C-NEW'
        first = self.call('submit-season-base-map', payload, role='operator')

        # 断线期间尺记录被改过：新尺固件改代、旧尺偏移调整、投影兼容余量归零。
        self.call('revise-caliper', {'code': 'C-NEW', 'if_revision': 1, 'firmware': 'v3'},
                  role='operator')
        self.call('revise-caliper', {'code': 'C-OLD', 'if_revision': 1, 'offset_mm': 0.5},
                  role='operator')
        self.call('revise-feature-contract',
                  {'code': 'FEAT-V2', 'if_revision': 1, 'extra_error': 0.0}, role='operator')

        later = self.call('get-season-print', {'season': 'S-FREEZE'}, 'viewer')
        self.assertEqual(later['base_version'], first['base_version'])
        self.assertEqual(later['supplement_shows'], first['supplement_shows'])
        self.assertEqual(later['supplement_minutes'], first['supplement_minutes'])
        self.assertEqual((later['old_shows'], later['new_shows']), (64, 32))
        # 逐场快照仍按付印时的尺版计数，不被台账修订带动。
        with connect(self.path) as conn:
            rows = conn.execute(
                "SELECT ruler_version, count(*), sum(minutes) FROM season_print_lines "
                "WHERE season=? GROUP BY ruler_version ORDER BY ruler_version", ('S-FREEZE',)
            ).fetchall()
            self.assertEqual([tuple(row) for row in rows], [('new', 32, 960), ('old', 64, 320)])

    def test_late_corrections_before_print_are_merged_into_the_sheet(self):
        payload = {
            'season': 'S-CORR',
            'shows': [
                {'guide': 'H1', 'start_at': 1, 'minutes': 5, 'ruler_version': 'old'},
                {'guide': 'H2', 'start_at': 2, 'minutes': 5, 'ruler_version': 'old'},
                {'guide': 'H3', 'start_at': 3, 'minutes': 5, 'ruler_version': 'old'},
                {'guide': 'H4', 'start_at': 4, 'minutes': 5, 'ruler_version': 'old'},
                {'guide': 'H5', 'start_at': 5, 'minutes': 30, 'ruler_version': 'new'},
            ],
            # 付印前晚到的更正：H4 开演时实际用的是新尺。
            'corrections': [{'guide': 'H4', 'ruler_version': 'new'}],
        }
        result = self.call('submit-season-print', payload, role='operator')
        self.assertEqual(result['base_version'], 'old')
        self.assertEqual((result['old_shows'], result['old_minutes']), (3, 15))
        self.assertEqual((result['new_shows'], result['new_minutes']), (2, 35))
        self.assertEqual((result['supplement_shows'], result['supplement_minutes']), (2, 35))
        h4 = next(line for line in result['lines'] if line['guide'] == 'H4')
        self.assertEqual((h4['ruler_version'], h4['firmware']), ('new', 'v2'))

    def test_time_based_policy_and_explicit_choice_flip_the_answer(self):
        time_plan = self.call('submit-season-base-map',
                               story_payload('S-TIME', policy='least_blocking'), role='operator')
        self.assertEqual(time_plan['policy'], 'least_blocking')
        self.assertEqual(time_plan['base_version'], 'new')
        self.assertEqual(time_plan['base_firmware'], 'v2')
        self.assertEqual((time_plan['supplement_shows'], time_plan['supplement_minutes']),
                         (64, 320))

        explicit_new = self.call('submit-season-print',
                                 story_payload('S-CHOICE-NEW', base_version='new'), role='operator')
        self.assertEqual(explicit_new['policy'], 'caller_choice')
        self.assertEqual((explicit_new['base_version'], explicit_new['supplement_shows'],
                          explicit_new['supplement_minutes']), ('new', 64, 320))

        explicit_old = self.call('issue-season-base-map',
                                  story_payload('S-CHOICE-OLD', base_version='v1'), role='operator')
        self.assertEqual(explicit_old['policy'], 'caller_choice')
        self.assertEqual((explicit_old['base_version'], explicit_old['base_firmware'],
                          explicit_old['supplement_shows'], explicit_old['supplement_minutes']),
                         ('old', 'v1', 32, 960))

    def test_viewer_can_query_but_cannot_submit(self):
        payload = story_payload('S-PERM')
        self.assertEqual(self.call('browse-season-print', {}, 'viewer')['items'], [])
        self.rejected('submit-season-base-map', payload, 'forbidden', 'viewer')
        self.call('submit-season-base-map', payload, role='operator')
        got = self.call('get-season-print', {'season': 'S-PERM'}, 'viewer')
        self.assertEqual(got['base_version'], 'old')

    def test_input_and_conflict_errors(self):
        self.rejected('submit-season-base-map', {'shows': []}, 'missing_field')
        self.rejected('submit-season-base-map',
                      {'season': 'S-BAD', 'shows': [{'guide': 'G', 'minutes': 5}]},
                      'missing_field')
        self.rejected('submit-season-base-map',
                      {'season': 'S-BAD', 'shows': [
                          {'guide': 'G', 'start_at': 1, 'minutes': 5, 'ruler': 'waist'}]},
                      'invalid_field')
        self.rejected('submit-season-base-map',
                      {'season': 'S-BAD', 'shows': [
                          {'guide': 'G', 'start_at': 1, 'minutes': 5, 'ruler': 'old'}],
                       'bogus_field': 1},
                      'unknown_fields')
        self.rejected('get-season-print', {'season': 'S-NOPE'}, 'unknown_reference', 'viewer')

        payload = story_payload('S-CONFLICT')
        self.call('submit-season-base-map', payload, role='operator')
        self.rejected('submit-season-base-map',
                      story_payload('S-CONFLICT', policy='least_blocking'),
                      'season_print_exists', 'operator')

    def test_ninety_six_show_submissions_stay_within_120_milliseconds(self):
        # 预热连接与迁移检查；正式计时覆盖完整 dispatch 交单路径（开连接→事务→落库）。
        self.call('submit-season-print', {
            'season': 'S-WARM',
            'shows': [{'guide': 'W1', 'start_at': 0, 'minutes': 1, 'ruler_version': 'old'}],
        }, role='operator')
        latencies = []
        for season in ('S-PERF-1', 'S-PERF-2', 'S-PERF-3'):
            payload = story_payload(season)
            gc.disable()
            try:
                started = time.perf_counter()
                result = self.call('submit-season-base-map', payload, role='operator')
                latencies.append((time.perf_counter() - started) * 1000)
            finally:
                gc.enable()
            self.assertEqual(result['supplement_minutes'], 960)
        worst = max(latencies)
        self.assertLess(worst, BUDGET_MS, f'worst submission {worst:.1f}ms >= 120ms')

    def test_concurrent_retries_same_season_produce_one_order(self):
        payload = story_payload('S-CONC')
        barrier = threading.Barrier(2)
        outcomes = []

        def submit(key):
            barrier.wait()
            try:
                outcomes.append(invoke('submit-season-base-map', payload, 'operator',
                                       self.path, request_key=key))
            except BusinessError as error:
                outcomes.append(error)

        threads = [threading.Thread(target=submit, args=('conc-key-a',)),
                   threading.Thread(target=submit, args=('conc-key-b',))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        successes = [item for item in outcomes if not isinstance(item, BusinessError)]
        self.assertEqual(len(successes), 2)  # 不同键各自走通，但季单只有一份冻结结果
        self.assertEqual(successes[0]['base_version'], successes[1]['base_version'])
        self.assertEqual(successes[0]['supplement_shows'], 32)
        with connect(self.path) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_orders').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM season_print_lines').fetchone()[0], 96)

    def test_alias_fields_integer_season_and_nested_selection(self):
        payload = story_payload(7001)
        payload['criteria'] = 'min_minutes'
        # 用别名键替换部分行字段，验证输入兼容性。
        payload['shows'][0] = {'guide_code': 'ALIAS-1', 'start_time': 5000,
                               'duration_minutes': 7, 'gauge': 'v1'}
        result = self.call('submit-season-print-order', payload, role='operator')
        self.assertEqual(result['season'], '7001')
        self.assertEqual(result['policy'], 'least_blocking')
        self.assertEqual(result['selection']['base_version'], 'new')
        self.assertEqual(result['print_order']['supplement_shows'], 64)
        # 被替换的首行是旧尺 7 分钟：旧版分钟 = 63*5 + 7 = 322。
        self.assertEqual(result['print_order']['supplement_minutes'], 322)
        got = self.call('get-season-order', {'season_number': 7001}, 'viewer')
        self.assertEqual(got['selection']['supplement_minutes'], 322)
        first_line = next(line for line in got['lines'] if line['guide'] == 'ALIAS-1')
        self.assertEqual((first_line['minutes'], first_line['ruler_version']), (7, 'old'))

    def test_browse_lists_orders_with_filters(self):
        self.call('submit-season-base-map', story_payload('S-LIST-1'), role='operator')
        self.call('submit-season-base-map',
                  story_payload('S-LIST-2', policy='least_blocking'), role='operator')
        all_items = self.call('browse-season-print', {'limit': 10}, 'viewer')['items']
        seasons = {item['season'] for item in all_items}
        self.assertIn('S-LIST-1', seasons)
        self.assertIn('S-LIST-2', seasons)
        old_base = self.call('browse-season-base-map',
                             {'base_version': 'old'}, 'viewer')['items']
        self.assertTrue(all(item['base_version'] == 'old' for item in old_base))
        time_base = self.call('browse-season-print', {'policy': 'least_blocking'}, 'viewer')['items']
        self.assertEqual([item['season'] for item in time_base], ['S-LIST-2'])
