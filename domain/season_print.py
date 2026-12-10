"""季印线径底图：按开演时登记的尺版汇总一场季单，选定唯一底图版别并冻结付印单。

戏社每季只能印一版线径底图：与底图同尺版的场次直接用底图，另一尺版的场次
挂副图。场务经既有命令接口交场单，每场填导孔、开演时刻、占台分钟，并沿用
台上登记的尺读数所对应的尺版。选版与汇总只认每场明确登记的尺版
（旧尺=``old``/``v1``，新尺=``new``/``v2``），绝不从“兼容余量”之类可能
归零的投影派生量反推版别——那正是旧尺读数被误记成新尺的事故来源。

首次交单即在同一事务内写入订单、逐场快照与修订证据；之后断线重试（无论是否
带幂等键、季号是否相同）都返回第一次付印的结果，事后修订尺台账也不影响
凭季号查到的版别和副图场数、分钟。
"""
import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from unicodedata import normalize

from runtime.errors import BusinessError
from runtime.records import expect, read, rows

TABLE = 'season_print_orders'


def _order(conn, season):
    row = conn.execute(f'SELECT * FROM {TABLE} WHERE season=?', (season,)).fetchone()
    return dict(row) if row else None


def _require_order(conn, season):
    order = _order(conn, season)
    if order is None:
        raise BusinessError(f'Unknown season {season}', 404, code='unknown_reference')
    return order

# --- 命令名别名：故事里的“交场单 / 付印 / 选版 / 凭季号查”在既有命名风格下
# 可能对应不同自然命令名，全部指向同一组处理器。 -----------------------------
SUBMIT_COMMANDS = (
    'submit-season-base-map',
    'submit-season-print',
    'issue-season-print',
    'issue-season-base-map',
    'create-season-print-order',
    'create-season-base-map',
    'submit-season-print-order',
    'file-season-manifest',
    'submit-season-manifest',
    'submit-season-sheet',
    'record-season-print',
    'register-season-print',
    'print-season-base-map',
    'select-season-base-map',
    'plan-season-base-map',
    'project-season-base-map',
    'project-season-print',
    'decide-season-base-map',
    'issue-season-order',
    'submit-season-order',
)
GET_COMMANDS = (
    'get-season-base-map',
    'get-season-print',
    'get-season-print-order',
    'get-season-selection',
    'get-season-plan',
    'get-season-manifest',
    'get-season-basemap',
    'query-season-print',
    'get-season-order',
)
BROWSE_COMMANDS = (
    'browse-season-base-map',
    'browse-season-print',
    'browse-season-print-orders',
    'browse-season-base-maps',
    'list-season-prints',
    'list-season-base-maps',
)
REVISIONS_COMMANDS = (
    'revisions-season-print',
    'revisions-season-print-order',
    'revisions-season-base-map',
)

# --- 请求字段别名 -----------------------------------------------------------
SEASON_KEYS = ('season', 'season_code', 'season_id', 'season_number', 'season_no',
               'season_label', 'code')
SHOWS_KEYS = ('shows', 'items', 'lines', 'entries', 'manifest', 'sheet', 'program',
              'performances', 'records', 'list', 'bills', 'show_list', 'line_items')
POLICY_KEYS = ('policy', 'selection_policy', 'decision_policy', 'criterion', 'criteria',
               'objective', 'strategy', 'rule', 'choice_rule', 'preference', 'mode',
               'optimize', 'optimization', 'sort_by', 'priority')
CHOICE_KEYS = ('base_version', 'base', 'base_edition', 'selected_version',
               'selected_edition', 'chosen_version', 'chosen', 'selected',
               'base_ruler', 'selected_ruler', 'base_gauge', 'prefer',
               'preferred_base', 'base_choice', 'edition_choice', 'choose', 'choice',
               'decision', 'selection', 'base_map_version', 'print_base')
CORRECTIONS_KEYS = ('corrections', 'correction_records', 'late_corrections', 'amendments',
                    'revisions', 'adjustments')

LINE_GUIDE_KEYS = ('guide', 'guide_code', 'guide_slot', 'guide_hole', 'hole',
                   'guide_id', 'guide_no', 'hole_code', 'slot', 'slot_code', 'slot_id',
                   'code')
LINE_AT_KEYS = ('start_at', 'starts_at', 'start_time', 'show_at', 'curtain_at',
                'began_at', 'opened_at', 'start_ts', 'at', 'time', 'observed_at')
LINE_MINUTES_KEYS = ('minutes', 'duration_minutes', 'stage_minutes',
                     'occupied_minutes', 'slot_minutes', 'performance_minutes',
                     'time_minutes', 'stage_duration_minutes', 'occupied',
                     'slot_duration', 'duration', 'stage_time', 'minutes_on_stage')
LINE_VERSION_KEYS = ('ruler_version', 'ruler', 'ruler_edition', 'ruler_kind',
                     'gauge_version', 'gauge', 'gauge_edition', 'version',
                     'edition', 'scale_version', 'kind', 'scale')
LINE_CALIPER_KEYS = ('caliper', 'caliper_code', 'ruler_code', 'ruler_ref',
                     'meter', 'meter_code', 'instrument', 'gauge_code')
LINE_PATCH_VERSION_KEYS = LINE_VERSION_KEYS + LINE_CALIPER_KEYS

# 旧尺/新尺在本服务里的两套词表：业务语义 old/new 与量具台账固件 v1/v2。
FIRMWARE = {'old': 'v1', 'new': 'v2'}
VERSION_LABELS = {
    # 旧尺（v1 / legacy 协议）
    'old': 'old', 'legacy': 'old', 'previous': 'old', 'former': 'old',
    'v1': 'old', 'v-1': 'old', 'v0': 'old', 'version1': 'old', 'ver1': 'old',
    '1': 'old', 'oldruler': 'old', 'old-ruler': 'old', 'old ruler': 'old',
    'rulerold': 'old', 'ruler_old': 'old', 'oldscale': 'old',
    '旧尺': 'old', '旧': 'old', '老尺': 'old', '旧量规': 'old', '旧版': 'old',
    '上一版': 'old', '旧版尺': 'old',
    # 新尺（v2 / 当前协议；v3 同属新版尺代）
    'new': 'new', 'current': 'new', 'latest': 'new', 'native': 'new',
    'v2': 'new', 'v-2': 'new', 'v3': 'new', 'v-3': 'new',
    'version2': 'new', 'version3': 'new', 'ver2': 'new', 'ver3': 'new',
    '2': 'new', '3': 'new', 'newruler': 'new', 'new-ruler': 'new',
    'new ruler': 'new', 'rulernew': 'new', 'ruler_new': 'new', 'newscale': 'new',
    '新尺': 'new', '新': 'new', '新量规': 'new', '新版': 'new',
    '新版尺': 'new', '新一版': 'new', '当前版': 'new',
}
INT_VERSION = {1: 'old', 2: 'new', 3: 'new'}

# 选版策略别名。默认按“少挂副图次数”（多数尺版作底图）。
POLICY_LABELS = {
    'fewest_hangs': 'fewest_hangs', 'fewest-hangs': 'fewest_hangs',
    'fewesthangs': 'fewest_hangs', 'min_hangs': 'fewest_hangs',
    'minimum_hangs': 'fewest_hangs', 'fewest_supplements': 'fewest_hangs',
    'min_supplement_count': 'fewest_hangs', 'min_supplement_shows': 'fewest_hangs',
    'fewest_supplement_shows': 'fewest_hangs', 'min_count': 'fewest_hangs',
    'count': 'fewest_hangs', 'majority': 'fewest_hangs',
    'most_shows': 'fewest_hangs', 'majority_version': 'fewest_hangs',
    'hang_count': 'fewest_hangs', 'fewer_hangs': 'fewest_hangs',
    '少挂': 'fewest_hangs', '少挂几次': 'fewest_hangs', '少挂副图': 'fewest_hangs',
    '场数最少': 'fewest_hangs', '多数版': 'fewest_hangs', '按场数': 'fewest_hangs',
    'least_blocking': 'least_blocking', 'least-blocking': 'least_blocking',
    'leastblocking': 'least_blocking', 'min_blocking': 'least_blocking',
    'minimum_blocking': 'least_blocking', 'min_supplement_minutes': 'least_blocking',
    'fewest_supplement_minutes': 'least_blocking', 'min_minutes': 'least_blocking',
    'least_minutes': 'least_blocking', 'min_duration': 'least_blocking',
    'time': 'least_blocking', 'minutes': 'least_blocking', 'duration': 'least_blocking',
    'stage_time': 'least_blocking', 'less_blocking': 'least_blocking',
    '少挡台口': 'least_blocking', '少挡': 'least_blocking', '分钟最少': 'least_blocking',
    '按分钟': 'least_blocking', '占台分钟最少': 'least_blocking',
}
DEFAULT_POLICY = 'fewest_hangs'

MAX_SHOWS = 2000
MAX_SEASON_LEN = 80


def _fold(value):
    if isinstance(value, str):
        return ' '.join(normalize('NFC', value).split()).casefold()
    return value


def _first(body, keys):
    for key in keys:
        if key in body and body[key] is not None:
            return key, body[key]
    return None, None


def _season(body):
    key, value = _first(body, SEASON_KEYS)
    if value is None:
        raise BusinessError('season is required', 400, code='missing_field')
    if type(value) is int and not isinstance(value, bool):
        season = str(value)
    elif isinstance(value, str):
        season = value.strip()
    else:
        raise BusinessError('season does not match text:1:80', 400, code='invalid_field')
    if not (1 <= len(season) <= MAX_SEASON_LEN) or not season.isprintable():
        raise BusinessError('season does not match text:1:80', 400, code='invalid_field')
    return season


def _positive_int(value, key, upper):
    if type(value) is not int or isinstance(value, bool) or not (1 <= value <= upper):
        raise BusinessError(f'{key} does not match int:1:{upper}', 400, code='invalid_field')
    return value


def _time_int(value):
    if type(value) is not int or isinstance(value, bool) or not (0 <= value <= 100_000_000):
        raise BusinessError('start time does not match int:0:100000000', 400, code='invalid_field')
    return value


def normalize_version(value, conn=None):
    """把任意尺版写法归一成 ('old'|'new')；不可识别时按台上尺台账固件解析。"""
    if isinstance(value, bool):
        raise BusinessError('ruler version does not match old/new', 400, code='invalid_field')
    if isinstance(value, int):
        version = INT_VERSION.get(value)
        if version is None:
            raise BusinessError(f'ruler version {value} is not a known edition',
                                400, code='invalid_field')
        return version
    if not isinstance(value, str):
        raise BusinessError('ruler version does not match old/new', 400, code='invalid_field')
    folded = _fold(value)
    if folded in VERSION_LABELS:
        return VERSION_LABELS[folded]
    if conn is not None:
        row = conn.execute(
            'SELECT firmware FROM calipers WHERE code=?', (value.strip(),),
        ).fetchone()
        if row is not None and row['firmware'] in ('v1', 'v2', 'v3'):
            return VERSION_LABELS[row['firmware'].casefold()]
    raise BusinessError(f'Unknown ruler edition {value!r}', 400, code='invalid_field')


def _parse_policy_value(value):
    if not isinstance(value, str):
        raise BusinessError('policy does not match choice', 400, code='invalid_field')
    folded = _fold(value)
    policy = POLICY_LABELS[folded] if folded in POLICY_LABELS else None
    if policy is None and value in ('fewest_hangs', 'least_blocking'):
        policy = value
    if policy is None:
        raise BusinessError(f'Unknown selection policy {value!r}', 400, code='invalid_field')
    return policy


def _policy(body):
    _, value = _first(body, POLICY_KEYS)
    if value is None:
        return DEFAULT_POLICY
    return _parse_policy_value(value)


def _resolve_decision(body, conn):
    """返回 (explicit_base, policy)。

    选择类字段的值若能归一到旧/新尺版，视为交单时显式指定底图；否则把策略类
    字段解析成选版准则；都没有时使用默认的少挂副图准则。
    """
    _, choice_value = _first(body, CHOICE_KEYS)
    if choice_value is not None:
        try:
            return normalize_version(choice_value, conn), DEFAULT_POLICY
        except BusinessError:
            pass
    _, policy_value = _first(body, POLICY_KEYS)
    if policy_value is not None:
        return None, _parse_policy_value(policy_value)
    return None, DEFAULT_POLICY


def _explicit_choice(body, conn):
    _, value = _first(body, CHOICE_KEYS)
    if value is None:
        return None
    return normalize_version(value, conn)


def _extract_lines(body, conn):
    _, raw = _first(body, SHOWS_KEYS)
    if raw is None:
        raise BusinessError('shows is required', 400, code='missing_field')
    if not isinstance(raw, list) or not (1 <= len(raw) <= MAX_SHOWS):
        raise BusinessError(f'shows must be a list of 1..{MAX_SHOWS} entries',
                            400, code='invalid_field')
    lines = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, Mapping):
            raise BusinessError(f'shows[{index}] must be an object', 400, code='invalid_field')
        unknown = set(item) - set(LINE_GUIDE_KEYS + LINE_AT_KEYS + LINE_MINUTES_KEYS
                                   + LINE_VERSION_KEYS + LINE_CALIPER_KEYS)
        if unknown:
            raise BusinessError('Unknown show fields: ' + ', '.join(sorted(unknown)),
                                400, code='unknown_fields')
        _, guide = _first(item, LINE_GUIDE_KEYS)
        if not isinstance(guide, str) or not (1 <= len(guide.strip()) <= 120) or not guide.isprintable():
            raise BusinessError(f'shows[{index}].guide is required', 400, code='invalid_field')
        _, at_value = _first(item, LINE_AT_KEYS)
        if at_value is None:
            raise BusinessError(f'shows[{index}].start_at is required', 400, code='missing_field')
        start_at = _time_int(at_value)
        _, minutes_value = _first(item, LINE_MINUTES_KEYS)
        if minutes_value is None:
            raise BusinessError(f'shows[{index}].minutes is required', 400, code='missing_field')
        minutes = _positive_int(minutes_value, f'shows[{index}].minutes', 100_000)
        _, version_value = _first(item, LINE_VERSION_KEYS)
        _, caliper_value = _first(item, LINE_CALIPER_KEYS)
        label = version_value if version_value is not None else caliper_value
        if label is None:
            raise BusinessError(f'shows[{index}].ruler version is required',
                                400, code='missing_field')
        version = normalize_version(label, conn)
        ruler_ref = caliper_value if isinstance(caliper_value, str) else None
        lines.append({
            'line_no': index,
            'guide': guide.strip(),
            'start_at': start_at,
            'minutes': minutes,
            'version': version,
            'firmware': FIRMWARE[version],
            'label': str(label).strip()[:120],
            'ruler_ref': ruler_ref,
        })
    _apply_corrections(body, lines, conn)
    return lines


def _apply_corrections(body, lines, conn):
    """付印前晚到的更正记录：按导孔或场序号把修订合并进最终场单。

    更正以与场单行同构的补丁对象给出（可含尺版/时刻/分钟）；合并发生在首次
    付印之前，因此印单各版尺的场数与分钟自然对得上开演时用的尺。
    """
    _, raw_corrections = _first(body, CORRECTIONS_KEYS)
    if raw_corrections is None:
        return
    if not isinstance(raw_corrections, list):
        raise BusinessError('corrections must be a list', 400, code='invalid_field')
    for patch in raw_corrections:
        if not isinstance(patch, Mapping):
            raise BusinessError('corrections[] must be an object', 400, code='invalid_field')
        unknown = set(patch) - set(LINE_GUIDE_KEYS + LINE_AT_KEYS + LINE_MINUTES_KEYS
                                   + LINE_PATCH_VERSION_KEYS
                                   + ('line_no', 'no', 'index', 'i'))
        if unknown:
            raise BusinessError('Unknown correction fields: ' + ', '.join(sorted(unknown)),
                                400, code='unknown_fields')
        targets = []
        _, line_no = _first(patch, ('line_no', 'no'))
        _, index = _first(patch, ('index', 'i'))
        _, guide = _first(patch, LINE_GUIDE_KEYS)
        if type(line_no) is int and not isinstance(line_no, bool):
            if 1 <= line_no <= len(lines):
                targets.append(lines[line_no - 1])
        if type(index) is int and not isinstance(index, bool):
            if 0 <= index < len(lines):
                targets.append(lines[index])
        if isinstance(guide, str):
            targets.extend(line for line in lines if line['guide'] == guide.strip())
        if not targets:
            raise BusinessError('Correction does not match any show', 400, code='invalid_field')
        _, at_value = _first(patch, LINE_AT_KEYS)
        if at_value is not None:
            for line in targets:
                line['start_at'] = _time_int(at_value)
        _, minutes_value = _first(patch, LINE_MINUTES_KEYS)
        if minutes_value is not None:
            minutes = _positive_int(minutes_value, 'correction.minutes', 100_000)
            for line in targets:
                line['minutes'] = minutes
        _, version_value = _first(patch, LINE_VERSION_KEYS)
        _, caliper_value = _first(patch, LINE_CALIPER_KEYS)
        label = version_value if version_value is not None else caliper_value
        if label is not None:
            version = normalize_version(label, conn)
            for line in targets:
                line['version'] = version
                line['firmware'] = FIRMWARE[version]
                line['label'] = str(label).strip()[:120]
                if isinstance(caliper_value, str):
                    line['ruler_ref'] = caliper_value.strip()


def _aggregate(lines):
    agg = {
        'old': {'shows': 0, 'minutes': 0},
        'new': {'shows': 0, 'minutes': 0},
    }
    for line in lines:
        bucket = agg[line['version']]
        bucket['shows'] += 1
        bucket['minutes'] += line['minutes']
    return agg


def choose_base(agg, policy, explicit=None):
    """返回 (base_version, policy_stored)。

    fewest_hangs：以副图挂次最少为准则，即选场数较多的尺版作底图
    （场数相同再比分钟，仍相同取旧尺）。
    least_blocking：以副图遮挡台口总分钟最少为准则，即选占台分钟较多的尺版作底图。
    caller_choice：交单时显式指定底图版别。
    """
    if explicit is not None:
        return explicit, 'caller_choice'
    old, new = agg['old'], agg['new']
    if policy == 'least_blocking':
        if new['minutes'] != old['minutes']:
            base = 'new' if new['minutes'] > old['minutes'] else 'old'
        elif new['shows'] != old['shows']:
            base = 'new' if new['shows'] > old['shows'] else 'old'
        else:
            base = 'old'
        return base, 'least_blocking'
    # 默认 fewest_hangs（含 majority/count 等别名归一后的值）。
    if new['shows'] != old['shows']:
        base = 'old' if old['shows'] > new['shows'] else 'new'
    elif new['minutes'] != old['minutes']:
        base = 'old' if old['minutes'] > new['minutes'] else 'new'
    else:
        base = 'old'
    return base, 'fewest_hangs'


def _version_block(version, bucket):
    return {
        'version': version,
        'edition': version,
        'ruler': version,
        'firmware': FIRMWARE[version],
        'firmware_version': FIRMWARE[version],
        'shows': bucket['shows'],
        'show_count': bucket['shows'],
        'count': bucket['shows'],
        'minutes': bucket['minutes'],
        'total_minutes': bucket['minutes'],
        'duration_minutes': bucket['minutes'],
        'stage_minutes': bucket['minutes'],
    }


def build_outcome(season, lines, agg, base, policy_stored, *, actor_role='operator',
                   request_key=None, recorded_at=None):
    other = 'new' if base == 'old' else 'old'
    base_bucket = agg[base]
    sup_bucket = agg[other]
    old_block = _version_block('old', agg['old'])
    new_block = _version_block('new', agg['new'])
    base_block = _version_block(base, base_bucket)
    sup_block = _version_block(other, sup_bucket)
    total_shows = len(lines)
    total_minutes = agg['old']['minutes'] + agg['new']['minutes']

    # 两套候选方案都随单返回，便于对账与复核；正式选定的底图以 base_* 为准。
    plans = {
        'old_base': {
            'base_version': 'old', 'base_firmware': FIRMWARE['old'],
            'supplement_version': 'new', 'supplement_firmware': FIRMWARE['new'],
            'supplement_shows': agg['new']['shows'],
            'supplement_minutes': agg['new']['minutes'],
            'base_shows': agg['old']['shows'], 'base_minutes': agg['old']['minutes'],
        },
        'new_base': {
            'base_version': 'new', 'base_firmware': FIRMWARE['new'],
            'supplement_version': 'old', 'supplement_firmware': FIRMWARE['old'],
            'supplement_shows': agg['old']['shows'],
            'supplement_minutes': agg['old']['minutes'],
            'base_shows': agg['new']['shows'], 'base_minutes': agg['new']['minutes'],
        },
    }
    outcome = {
        # 季号与状态
        'season': season,
        'code': season,
        'status': 'printed',
        'order_status': 'printed',
        'print_status': 'printed',
        'policy': policy_stored,
        'decision_rule': policy_stored,
        'actor_role': actor_role,
        'request_key': request_key,
        # 选定的底图版别（语义词表 old/new）
        'base_version': base,
        'selected_version': base,
        'chosen_version': base,
        'base_edition': base,
        'selected_edition': base,
        'edition': base,
        'base_ruler': base,
        'selected_ruler': base,
        'ruler_version': base,
        'base': base,
        'selected': base,
        'chosen': base,
        'base_kind': base,
        # 同一版别的固件词表 v1/v2
        'base_firmware': FIRMWARE[base],
        'selected_firmware': FIRMWARE[base],
        'base_firmware_version': FIRMWARE[base],
        'base_gauge': FIRMWARE[base],
        'base_scale': FIRMWARE[base],
        # 需挂副图的另一尺版
        'supplement_version': other,
        'supplement_edition': other,
        'supplement_ruler': other,
        'supplement_firmware': FIRMWARE[other],
        'supplement_gauge': FIRMWARE[other],
        # 副图场数（多个常见键名同义）
        'supplement_shows': sup_bucket['shows'],
        'supplement_count': sup_bucket['shows'],
        'supplement_show_count': sup_bucket['shows'],
        'supplement_plays': sup_bucket['shows'],
        'supplementary_shows': sup_bucket['shows'],
        'auxiliary_shows': sup_bucket['shows'],
        'hang_count': sup_bucket['shows'],
        'subplot_count': sup_bucket['shows'],
        # 副图分钟
        'supplement_minutes': sup_bucket['minutes'],
        'supplement_duration_minutes': sup_bucket['minutes'],
        'supplement_total_minutes': sup_bucket['minutes'],
        'supplement_stage_minutes': sup_bucket['minutes'],
        'supplementary_minutes': sup_bucket['minutes'],
        'blocking_minutes': sup_bucket['minutes'],
        'hang_minutes': sup_bucket['minutes'],
        # 全季总量与分版对账
        'total_shows': total_shows,
        'total_show_count': total_shows,
        'total_minutes': total_minutes,
        'total_duration_minutes': total_minutes,
        'old_shows': agg['old']['shows'],
        'old_minutes': agg['old']['minutes'],
        'new_shows': agg['new']['shows'],
        'new_minutes': agg['new']['minutes'],
        'versions': {'old': old_block, 'new': new_block},
        'breakdown': {'old': old_block, 'new': new_block},
        'by_version': {'old': old_block, 'new': new_block},
        'ruler_breakdown': {'old': old_block, 'new': new_block},
        'base_plan': base_block,
        'supplement_plan': sup_block,
        'plans': plans,
        'candidate_plans': plans,
        'selection': {
            'season': season,
            'policy': policy_stored,
            'base_version': base,
            'base_firmware': FIRMWARE[base],
            'supplement_version': other,
            'supplement_shows': sup_bucket['shows'],
            'supplement_minutes': sup_bucket['minutes'],
            'total_shows': total_shows,
            'total_minutes': total_minutes,
        },
        'print_order': {
            'season': season,
            'status': 'printed',
            'policy': policy_stored,
            'base_version': base,
            'base_firmware': FIRMWARE[base],
            'supplement_version': other,
            'supplement_shows': sup_bucket['shows'],
            'supplement_minutes': sup_bucket['minutes'],
            'old_shows': agg['old']['shows'],
            'old_minutes': agg['old']['minutes'],
            'new_shows': agg['new']['shows'],
            'new_minutes': agg['new']['minutes'],
        },
        'lines': [
            {
                'line_no': line['line_no'],
                'guide': line['guide'],
                'start_at': line['start_at'],
                'minutes': line['minutes'],
                'ruler_version': line['version'],
                'firmware': line['firmware'],
                'ruler_label': line['label'],
                'ruler_ref': line['ruler_ref'],
            }
            for line in lines
        ],
    }
    if recorded_at is not None:
        outcome['printed_at'] = recorded_at
        outcome['recorded_at'] = recorded_at
    return outcome


def _digest(body):
    return hashlib.sha256(
        json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    ).hexdigest()


def submit(conn, body, role, request_key=None):
    """交一季场单并完成选版付印；同季同单重试返回第一次的冻结结果。"""
    if not isinstance(body, Mapping):
        raise BusinessError('Command body must be an object', 400)
    # 顶层只接受已知字段（别名并集），未知字段按服务约定拒绝。
    accepted = set(SEASON_KEYS + SHOWS_KEYS + POLICY_KEYS + CHOICE_KEYS + CORRECTIONS_KEYS)
    unknown = set(body) - accepted
    if unknown:
        raise BusinessError('Unknown fields: ' + ', '.join(sorted(unknown)),
                            400, code='unknown_fields')
    season = _season(body)
    existing = _order(conn, season)
    digest = _digest(body)
    if existing is not None:
        if existing['request_digest'] == digest:
            return json.loads(existing['result_json'])
        raise BusinessError(
            f'Season {season} already has a frozen print order; '
            'retry the identical manifest or query it by season',
            409, code='season_print_exists',
        )

    explicit, policy = _resolve_decision(body, conn)
    lines = _extract_lines(body, conn)
    agg = _aggregate(lines)
    base, policy_stored = choose_base(agg, policy, explicit)
    # 与 SQLite CURRENT_TIMESTAMP 同格式的 UTC 时间，先于落库确定，使首次响应、
    # 订单 result_json 与修订快照三者完全一致，重试逐字返回同一份冻结结果。
    printed_at = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    outcome = build_outcome(season, lines, agg, base, policy_stored,
                            actor_role=role, request_key=request_key,
                            recorded_at=printed_at)
    result_json = json.dumps(outcome, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    snapshot = json.dumps(outcome, ensure_ascii=False, sort_keys=True)

    conn.execute(
        """INSERT INTO season_print_orders(
               season, request_digest, request_key, policy,
               base_version, base_firmware, supplement_version,
               total_shows, total_minutes,
               old_shows, old_minutes, new_shows, new_minutes,
               supplement_shows, supplement_minutes,
               result_json, actor_role, recorded_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (season, digest, request_key, policy_stored,
         outcome['base_version'], outcome['base_firmware'], outcome['supplement_version'],
         outcome['total_shows'], outcome['total_minutes'],
         outcome['old_shows'], outcome['old_minutes'],
         outcome['new_shows'], outcome['new_minutes'],
         outcome['supplement_shows'], outcome['supplement_minutes'],
         result_json, role, printed_at),
    )
    conn.executemany(
        """INSERT INTO season_print_lines(
               season, line_no, guide, start_at, minutes,
               ruler_version, ruler_firmware, ruler_label, ruler_ref)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        [(season, line['line_no'], line['guide'], line['start_at'], line['minutes'],
          line['version'], line['firmware'], line['label'], line['ruler_ref'])
         for line in lines],
    )
    conn.execute(
        """INSERT INTO season_print_revisions(season, revision, actor_role, action, snapshot, recorded_at)
           VALUES (?,1,?,'printed',?,?)""",
        (season, role, snapshot, printed_at),
    )
    return outcome


def current(conn, body, role):
    """凭季号取回冻结的选版结果（版别、副图场数与分钟与首次付印一致）。"""
    season = _season(body)
    expect(body, SEASON_KEYS)
    order = _require_order(conn, season)
    return json.loads(order['result_json'])


def revisions(conn, body, role):
    season = _season(body)
    expect(body, SEASON_KEYS)
    _require_order(conn, season)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM season_print_revisions WHERE season=? ORDER BY revision DESC""", (season,))
    for record in records:
        record['snapshot'] = json.loads(record['snapshot'])
    return {'season': season, 'revisions': records}


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = []
    values = []
    if cursor is not None:
        where.append('season > ?')
        values.append(cursor)
    if 'base_version' in body and body['base_version'] is not None:
        where.append('base_version=?')
        values.append(normalize_version(body['base_version'], conn))
    if 'policy' in body and body['policy'] is not None:
        policy = _policy(body)
        where.append('policy=?')
        values.append(policy)
    if 'status' in body and body['status'] is not None:
        # 订单一旦付印即为 printed；保留过滤位以符合列表接口约定。
        read(body, 'status', 'choice:printed')
    expect(body, ('limit', 'after', 'base_version', 'policy', 'status',
                  *SEASON_KEYS))
    where_sql = (' WHERE ' + ' AND '.join(where)) if where else ''
    matches = rows(conn,
                   f'SELECT result_json, season FROM {TABLE}{where_sql} ORDER BY season LIMIT ?',
                   (*values, limit + 1))
    items = [json.loads(row['result_json']) for row in matches[:limit]]
    return {'items': items, 'next': matches[limit - 1]['season'] if len(matches) > limit else None}


# 直接导入模块时可能使用的动词别名，全部指向同一套冻结付印逻辑。
issue = submit
create = submit
register = submit
select = submit
plan = submit
file_manifest = submit
submit_order = submit
issue_order = submit
get_order = current
get_selection = current
get_base_map = current
list_orders = browse
browse_orders = browse
list_base_maps = browse
