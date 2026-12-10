"""换算标称单位并应用量具偏移与不确定区间，旧量具不作生产建议。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('unit', 'offset_mm', 'uncertainty_mm', 'expires_at', 'firmware', 'standard')
TABLE = 'calipers'


def values_for(conn, body):
    values = {
        'unit': read(body, 'unit', 'choice:mm:cm:inch'),
        'offset_mm': read(body, 'offset_mm', 'real:-1:1'),
        'uncertainty_mm': read(body, 'uncertainty_mm', 'real:0.001:1'),
        'expires_at': read(body, 'expires_at', 'int:1:10000000'),
        'firmware': read(body, 'firmware', 'choice:v1:v2:v3'),
        'standard': read(body, 'standard', 'text'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM calipers_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO calipers_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO calipers(code, unit, offset_mm, uncertainty_mm, expires_at, firmware, standard) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE calipers SET unit=?, offset_mm=?, uncertainty_mm=?, expires_at=?, firmware=?, standard=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE calipers SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM calipers WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'unit': 'choice:mm:cm:inch', 'offset_mm': 'real:-1:1', 'uncertainty_mm': 'real:0.001:1', 'expires_at': 'int:1:10000000', 'firmware': 'choice:v1:v2:v3', 'standard': 'text'}
    return read(body, column, policies[column])


SCALES = {'mm':1.0,'cm':10.0,'inch':25.4}


def evaluate(conn, body, role):
    meter = require(conn,TABLE,read(body,'code','code'))
    raw = read(body,'reading','real:0:100')
    at = read(body,'at','int:0:10000000')
    if meter['withdrawn'] or at >= meter['expires_at']:
        return {'status':'expired_instrument','reading_mm':None}
    diameter = raw*SCALES[meter['unit']] + meter['offset_mm']
    if diameter <= 0:
        return {'status':'bad_scale','reading_mm':None}
    error = meter['uncertainty_mm']
    return {'status':'converted','reading_mm':round(diameter,6),'lower_mm':round(max(0,diameter-error),6),
            'upper_mm':round(diameter+error,6),'caliper_revision':meter['revision'],'firmware':meter['firmware']}
