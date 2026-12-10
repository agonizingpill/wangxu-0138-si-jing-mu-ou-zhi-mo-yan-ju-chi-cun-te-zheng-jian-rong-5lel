"""使用当前投影加上已核对的导孔，在线判定误差带是否完全落入规格。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('guide', 'contract', 'expected_fixture', 'verified_guide', 'minimum_mm', 'witness')
TABLE = 'puppet_checks'


def values_for(conn, body):
    values = {
        'guide': read(body, 'guide', 'code'),
        'contract': read(body, 'contract', 'code'),
        'expected_fixture': read(body, 'expected_fixture', 'code'),
        'verified_guide': read(body, 'verified_guide', 'int:1:1000000'),
        'minimum_mm': read(body, 'minimum_mm', 'real:0.1:20'),
        'witness': read(body, 'witness', 'text'),
    }
    require(conn, 'guide_slots', values['guide'], live=True)
    require(conn, 'feature_contracts', values['contract'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM puppet_checks_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO puppet_checks_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO puppet_checks(code, guide, contract, expected_fixture, verified_guide, minimum_mm, witness) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE puppet_checks SET guide=?, contract=?, expected_fixture=?, verified_guide=?, minimum_mm=?, witness=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE puppet_checks SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM puppet_checks WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'guide': 'code', 'contract': 'code', 'expected_fixture': 'code', 'verified_guide': 'int:1:1000000', 'minimum_mm': 'real:0.1:20', 'witness': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import guide_slots,feature_contracts
    check = require(conn,TABLE,read(body,'code','code'),live=True)
    shape = guide_slots.evaluate(conn,{'code':check['guide']},role)
    model = feature_contracts.evaluate(conn,{'contract':check['contract'],'guide':check['guide'],
                                      'at':read(body,'at','int:0:10000000')},role)
    evidence = {'contract_revision':model['contract_revision'],'model':model['contract']}
    if shape['status']!='available' or shape['guide_revision']!=check['verified_guide']:
        return {'status':'manual_gauge','reason':'guide_changed',**evidence}
    if model['status'] not in ('native','legacy'):
        return {'status':model['status'],'reason':model['reason'],**evidence}
    within = check['minimum_mm'] <= model['lower_mm'] <= model['upper_mm'] <= shape['maximum_mm']
    if not within or model['fixture'] != check['expected_fixture']:
        return {'status':'manual_gauge','reason':'uncertain_fit',**evidence}
    return {'status':'model_fit','range_mm':[model['lower_mm'],model['upper_mm']],
            'age':model['age'],'sample_revision':model['sample_revision'],**evidence}
