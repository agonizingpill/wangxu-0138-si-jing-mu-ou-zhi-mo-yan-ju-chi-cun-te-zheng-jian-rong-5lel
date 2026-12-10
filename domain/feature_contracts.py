"""在线双版本投影并给历史数据扩大保守误差区间。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('epoch', 'accepts_legacy', 'max_age', 'extra_error', 'fallback', 'owner')
TABLE = 'feature_contracts'


def values_for(conn, body):
    values = {
        'epoch': read(body, 'epoch', 'choice:v1:v2:v3'),
        'accepts_legacy': read(body, 'accepts_legacy', 'flag'),
        'max_age': read(body, 'max_age', 'int:1:10000'),
        'extra_error': read(body, 'extra_error', 'real:0:1'),
        'fallback': read(body, 'fallback', 'choice:manual_gauge:pause_demo'),
        'owner': read(body, 'owner', 'text'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM feature_contracts_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO feature_contracts_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO feature_contracts(code, epoch, accepts_legacy, max_age, extra_error, fallback, owner) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE feature_contracts SET epoch=?, accepts_legacy=?, max_age=?, extra_error=?, fallback=?, owner=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE feature_contracts SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM feature_contracts WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'epoch': 'choice:v1:v2:v3', 'accepts_legacy': 'flag', 'max_age': 'int:1:10000', 'extra_error': 'real:0:1', 'fallback': 'choice:manual_gauge:pause_demo', 'owner': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.diameter_samples import evaluate as lookup
    contract = require(conn,TABLE,read(body,'contract','code'),live=True)
    sample = lookup(conn,{'guide':read(body,'guide','code'),'at':read(body,'at','int:0:10000000'),
                          'ttl':contract['max_age']},role)
    base = {'contract':contract['epoch'],'contract_revision':contract['revision']}
    if sample['status']!='usable_sample':
        return {**base,'status':contract['fallback'],'reason':'sample_unavailable'}
    source = int(sample['firmware'][1:])
    target = int(contract['epoch'][1:])
    if source != target and (not contract['accepts_legacy'] or source!=target-1):
        return {**base,'status':contract['fallback'],'reason':'incompatible_firmware'}
    pad = contract['extra_error'] if source!=target else 0
    return {**sample,**base,'status':'legacy' if pad else 'native',
            'upper_mm':round(sample['upper_mm']+pad,6),'lower_mm':round(max(0,sample['lower_mm']-pad),6)}
