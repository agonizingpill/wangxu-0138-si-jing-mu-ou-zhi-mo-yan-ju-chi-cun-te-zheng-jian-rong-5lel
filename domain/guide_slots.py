"""把孔径误差扣成可通过线径，缩放读取时保留实际型号。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('puppet', 'opening_mm', 'depth_mm', 'margin_mm', 'assembly', 'reference')
TABLE = 'guide_slots'


def values_for(conn, body):
    values = {
        'puppet': read(body, 'puppet', 'code'),
        'opening_mm': read(body, 'opening_mm', 'real:0.1:20'),
        'depth_mm': read(body, 'depth_mm', 'real:0.1:30'),
        'margin_mm': read(body, 'margin_mm', 'real:0.01:2'),
        'assembly': read(body, 'assembly', 'choice:paper-model:felt-model'),
        'reference': read(body, 'reference', 'text'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM guide_slots_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO guide_slots_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO guide_slots(code, puppet, opening_mm, depth_mm, margin_mm, assembly, reference) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE guide_slots SET puppet=?, opening_mm=?, depth_mm=?, margin_mm=?, assembly=?, reference=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE guide_slots SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM guide_slots WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'puppet': 'code', 'opening_mm': 'real:0.1:20', 'depth_mm': 'real:0.1:30', 'margin_mm': 'real:0.01:2', 'assembly': 'choice:paper-model:felt-model', 'reference': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    guide = require(conn,TABLE,read(body,'code','code'),live=True)
    clearance = round(guide['opening_mm']-2*guide['margin_mm'],6)
    if clearance <= 0:
        return {'status':'unusable','maximum_mm':None}
    return {'status':'available','maximum_mm':clearance,'guide_revision':guide['revision'],
            'puppet':guide['puppet'],'assembly':guide['assembly']}
