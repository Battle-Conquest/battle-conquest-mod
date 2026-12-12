"""Local display data for battles acknowledged by the destination."""
import calendar
import sys
import time

from battle_conquest.modes import MODES
from battle_conquest.quest_economy import integer

LIMIT = 10
_START = '_battle_conquest_game_started_at'
_UTC = '%Y-%m-%dT%H:%M:%SZ'
_COSTS = {'autoLoadCost': 2, 'autoEquipCost': 3, 'autoEquipBoostersCost': 3}
_FACTORS = ('appliedPremiumCreditsFactor100', 'boosterCreditsFactor100',
            'appliedPremiumXPFactor100', 'dailyXPFactor10', 'boosterXPFactor100',
            'additionalXPFactor10', 'boosterFreeXPFactor100')

# Order in the tooltip follows the results screen: base, bonuses and expenses.
DETAILS = {
    'credits_net': (
        ('originalCredits', 'Gross credits'), ('subtotalCredits', 'Premium subtotal'),
        ('credits', 'Credits earned'), ('credits_net_base', 'Net credits without premium'),
        ('credits_net_premium', 'Net credits with premium'),
        ('appliedPremiumCreditsFactor100', 'Premium multiplier'),
        ('boosterCredits', 'Credit reserve'), ('boosterCreditsFactor100', 'Reserve bonus'),
        ('eventCredits', 'Event bonus'), ('orderCredits', 'Clan reserve'),
        ('achievementCredits', 'Achievement bonus'), ('petSystemCredits', 'Pet bonus'),
        ('premSquadCredits', 'Platoon bonus'), ('referral20Credits', 'Referral bonus'),
        ('wotPlusCredits', 'WoT Plus bonus'), ('wotPlusProBoostCredits', 'WoT Plus Pro bonus'),
        ('creditsContributionIn', 'Credits received from allies'),
        ('creditsContributionOut', 'Credits paid to allies'), ('creditsPenalty', 'Penalty'),
        ('autoRepairCost', 'Repairs'), ('autoLoadCost', 'Ammunition'),
        ('autoEquipCost', 'Consumables'), ('autoEquipBoostersCost', 'Directive resupply'),
    ),
    'xp_total': (
        ('originalXP', 'Base XP'), ('subtotalXP', 'Premium subtotal'),
        ('appliedPremiumXPFactor100', 'Premium multiplier'), ('dailyXPFactor10', 'Daily multiplier'),
        ('boosterXP', 'XP reserve'), ('boosterXPFactor100', 'Reserve bonus'),
        ('eventXP', 'Event bonus'), ('orderXP', 'Clan reserve'),
        ('achievementXP', 'Achievement bonus'), ('premiumVehicleXP', 'Premium vehicle bonus'),
        ('squadXP', 'Platoon bonus'), ('referral20XP', 'Referral bonus'),
        ('playerRankXP', 'Rank bonus'), ('xpPenalty', 'Penalty'),
    ),
    'free_xp_total': (
        ('originalFreeXP', 'Base free XP'), ('subtotalFreeXP', 'Premium subtotal'),
        ('boosterFreeXP', 'Free XP reserve'), ('boosterFreeXPFactor100', 'Reserve bonus'),
        ('dailyXPFactor10', 'Daily multiplier'), ('eventFreeXP', 'Event bonus'),
        ('orderFreeXP', 'Clan reserve'), ('achievementFreeXP', 'Achievement bonus'),
        ('wotPlusFreeXP', 'WoT Plus bonus'), ('wotPlusProBoostFreeXP', 'WoT Plus Pro bonus'),
    ),
}
_AMOUNTS = ('damageDealt', 'kills', 'xp', 'freeXP')
_NET_VARIANTS = ('credits_net_base', 'credits_net_premium')
_DETAIL_FIELDS = set(key for details in DETAILS.values() for key, _ in details)
_OBSERVED = sorted((set(_AMOUNTS + _FACTORS) | _DETAIL_FIELDS) - set(_NET_VARIANTS))
_VALUES = ('xp_total', 'free_xp_total', 'credits_net', 'damage_dealt', 'frags')


def game_started_at():
    # Only an integer survives the reloader. No module objects or callbacks
    # should stay reachable through this process-wide marker.
    return sys.__dict__.setdefault(_START, int(time.time()))


def _read_timestamp(value):
    try:
        return calendar.timegm(time.strptime(value, _UTC))
    except (TypeError, ValueError, OverflowError):
        return None


def _time(value):
    return isinstance(value, (int, long)) and not isinstance(value, bool) and 0 < value <= 4102444799


def _dict(value):
    return value if isinstance(value, dict) else {}


def _observed(vehicles):
    fields = {}
    if not vehicles:
        return fields
    before_deferred_reward = all(vehicle.get('additionalXPFactor10') in (None, 10)
                                 for vehicle in vehicles)
    for key in _OBSERVED:
        if key in ('xp', 'freeXP') and not before_deferred_reward:
            continue
        values = [vehicle.get(key) for vehicle in vehicles]
        if key in _COSTS:
            values = [value[0] if isinstance(value, (tuple, list)) and len(value) == _COSTS[key]
                      and integer(value[0]) else None
                      for value in values]
        if not all(integer(value, signed=True) for value in values):
            continue
        if key in _FACTORS:
            if len(set(values)) == 1:
                fields[key] = values[0]
        else:
            fields[key] = sum(values)
    return fields


def observations(common, vehicles):
    started_at = common.get('arenaCreateTime')
    if isinstance(started_at, float) and 0 < started_at <= 4102444799:
        started_at = int(started_at)
    return {'started_at': started_at if _time(started_at) else None, 'fields': _observed(vehicles)}


def merge_observations(known, incoming):
    known = _dict(known)
    fields = dict(_dict(incoming.get('fields')))
    fields.update(_dict(known.get('fields')))
    return {'started_at': known.get('started_at') or incoming.get('started_at'), 'fields': fields}


def _legacy_observations(details):
    vehicles = details.get('vehicle_observations')
    if isinstance(vehicles, list) and vehicles:
        return _observed([_dict(_dict(vehicle).get('fields')) for vehicle in vehicles])
    return _observed([_dict(details.get('economy'))])


def _normalized(fields, metrics):
    for metric, field in (('credits_gross', 'originalCredits'), ('xp_base', 'originalXP'),
                          ('free_xp_base', 'originalFreeXP')):
        value = metrics.get(metric)
        if field not in fields and integer(value):
            fields[field] = value
    for metric in _NET_VARIANTS:
        if integer(metrics.get(metric), signed=True):
            fields[metric] = metrics[metric]
    values = {}
    for metric, key in (('xp_total', 'xp'), ('free_xp_total', 'freeXP')):
        value = metrics.get(metric)
        if not integer(value) and fields.get('additionalXPFactor10') in (None, 10):
            value = fields.get(key)
        if integer(value):
            values[metric] = value
    for metric, key in (('damage_dealt', 'damageDealt'), ('frags', 'kills')):
        if integer(fields.get(key)):
            values[metric] = fields[key]
    net = metrics.get('credits_net')
    if integer(net, signed=True):
        values['credits_net'] = net
    return values


def snapshot(report):
    local = _dict(report.get('history_observations'))
    details = _dict(report.get('quest_details'))
    fields = _legacy_observations(details)
    fields.update(_dict(local.get('fields')))
    started_at = local.get('started_at') or _read_timestamp(details.get('started_at'))
    finished_at = _read_timestamp(report.get('finished_at'))
    return {
        'arena': report['arena_unique_id'], 'mode': report.get('mode'),
        'started_at': started_at,
        'finished_at': finished_at if started_at or not local else None,
        'values': _normalized(fields, _dict(details.get('metrics'))),
        'details': dict((key, fields[key]) for key in _DETAIL_FIELDS if key in fields),
    }


def _sort_key(row):
    return (row.get('finished_at') or row.get('started_at') or 0, row['arena'])


def read_rows(rows):
    if not isinstance(rows, list):
        return []
    usable = {}
    for row in rows:
        if not (isinstance(row, dict) and isinstance(row.get('arena'), basestring)
                and row['arena'].isdigit() and row.get('mode') in MODES):
            continue
        row = dict((key, row.get(key)) for key in
                   ('arena', 'mode', 'started_at', 'finished_at', 'values', 'details'))
        for key in ('started_at', 'finished_at'):
            if not _time(row.get(key)):
                row[key] = None
        row['values'] = dict((key, value) for key, value in _dict(row['values']).items()
                             if key in _VALUES and integer(value, signed=key == 'credits_net'))
        row['details'] = dict((key, value) for key, value in _dict(row['details']).items()
                              if key in _DETAIL_FIELDS and integer(value, signed=True))
        usable[row['arena']] = row
    return sorted(usable.values(), key=_sort_key, reverse=True)[:LIMIT]


def remember(rows, reports):
    by_arena = dict((row['arena'], row) for row in rows)
    for report in reports:
        new = snapshot(report)
        old = by_arena.get(new['arena'])
        if old is not None:
            for key in ('started_at', 'finished_at'):
                new[key] = new[key] or old.get(key)
            for key in ('values', 'details'):
                fields = dict(old[key])
                fields.update(new[key])
                new[key] = fields
        by_arena[new['arena']] = new
    return read_rows(by_arena.values())


def scope_key(url, owner):
    return '%s|%s|%s' % (url, owner[0], owner[1])


def in_session(row, started_at):
    start = row.get('started_at')
    return start is not None and start >= started_at
