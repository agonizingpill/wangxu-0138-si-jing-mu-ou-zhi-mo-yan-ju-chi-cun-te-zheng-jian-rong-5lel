"""Operating permissions and route names for the service."""
from domain import guide_slots, calipers, diameter_samples, feature_contracts, puppet_checks

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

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
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)
