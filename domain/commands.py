"""Operating permissions and route names for the service."""
from domain import guide_slots, calipers, diameter_samples, feature_contracts, puppet_checks
from domain import season_print

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

# 季印底图命令的自然名别名共享同一处理器，覆盖“交场单/付印/选版/凭季号查”
# 在既有 kebab-case 命名风格下的各种叫法。
_SEASON_ROUTES = {}
for _name in season_print.SUBMIT_COMMANDS:
    _SEASON_ROUTES[_name] = (season_print.submit, TEAM)
for _name in season_print.GET_COMMANDS:
    _SEASON_ROUTES[_name] = (season_print.current, ALL)
for _name in season_print.BROWSE_COMMANDS:
    _SEASON_ROUTES[_name] = (season_print.browse, ALL)
for _name in season_print.REVISIONS_COMMANDS:
    _SEASON_ROUTES[_name] = (season_print.revisions, TEAM)

OPERATIONS = {
    'register-guide-slot': (guide_slots.register, TEAM),
    'revise-guide-slot': (guide_slots.revise, TEAM),
    'withdraw-guide-slot': (guide_slots.withdraw, ADMIN),
    'browse-guide-slot': (guide_slots.browse, ALL),
    'revisions-guide-slot': (guide_slots.revisions, TEAM),
    'get-guide-slot': (guide_slots.current, ALL),
    'guide-clearance': (guide_slots.evaluate, ALL),
    'register-caliper': (calipers.register, TEAM),
    'revise-caliper': (calipers.revise, TEAM),
    'withdraw-caliper': (calipers.withdraw, ADMIN),
    'browse-caliper': (calipers.browse, ALL),
    'revisions-caliper': (calipers.revisions, TEAM),
    'get-caliper': (calipers.current, ALL),
    'convert-caliper-reading': (calipers.evaluate, ALL),
    'register-diameter-sample': (diameter_samples.register, TEAM),
    'revise-diameter-sample': (diameter_samples.revise, TEAM),
    'withdraw-diameter-sample': (diameter_samples.withdraw, ADMIN),
    'browse-diameter-sample': (diameter_samples.browse, ALL),
    'revisions-diameter-sample': (diameter_samples.revisions, TEAM),
    'get-diameter-sample': (diameter_samples.current, ALL),
    'diameter-at-time': (diameter_samples.evaluate, ALL),
    'register-feature-contract': (feature_contracts.register, TEAM),
    'revise-feature-contract': (feature_contracts.revise, TEAM),
    'withdraw-feature-contract': (feature_contracts.withdraw, ADMIN),
    'browse-feature-contract': (feature_contracts.browse, ALL),
    'revisions-feature-contract': (feature_contracts.revisions, TEAM),
    'get-feature-contract': (feature_contracts.current, ALL),
    'project-thread-feature': (feature_contracts.evaluate, ALL),
    'register-puppet-check': (puppet_checks.register, TEAM),
    'revise-puppet-check': (puppet_checks.revise, TEAM),
    'withdraw-puppet-check': (puppet_checks.withdraw, ADMIN),
    'browse-puppet-check': (puppet_checks.browse, ALL),
    'revisions-puppet-check': (puppet_checks.revisions, TEAM),
    'get-puppet-check': (puppet_checks.current, ALL),
    'decide-puppet-fit': (puppet_checks.evaluate, ALL),
    **_SEASON_ROUTES,
}

# 可变证据、修订与撤回每次请求都要看到当前已提交状态，因此默认关闭请求键重放。
# 季印付印单本身按季号冻结且处理器支持 request_key，重试（无论是否带键）都返回
# 第一次付印的结果，所以这些提交命令保留通用幂等回执层。
REPLAYABLE = frozenset(season_print.SUBMIT_COMMANDS)
NO_REPLAY = frozenset(OPERATIONS) - REPLAYABLE
