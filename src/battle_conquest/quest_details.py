"""Additive quest measurements, separate from the historical seven counters.

The random observations from #953 and Frontline observation from #1050
establish standard economies; #1052 adds the observed random premium factor 150.
Missing inputs omit a measure; no client clock or zero substitutes for them.
"""
import copy
import json
import time

from battle_conquest.quest_economy import integer, premium_credits, xp_metrics
from battle_conquest.quest_economy_v2 import metrics as economy_metrics

MODES = ('random', 'ranked', 'onslaught', 'stronghold', 'frontline', 'other')
METRICS = ('xp_base', 'xp_total', 'xp_wg', 'credits_gross', 'credits_net',
           'shots', 'hits', 'piercings', 'explosion_hits', 'credits_gross_premium',
           'credits_total', 'credits_net_base', 'credits_net_premium',
           'free_xp_base', 'free_xp_premium', 'free_xp_total')
ECONOMY = ('originalCredits', 'subtotalCredits', 'credits', 'factualCredits', 'petSystemCredits',
           'autoLoadCost', 'autoEquipCost', 'autoEquipBoostersCost', 'autoRepairCost',
           'appliedPremiumCreditsFactor100', 'appliedPremiumXPFactor100',
           'boosterCredits', 'orderCredits', 'eventCredits', 'achievementCredits',
           'premSquadCredits', 'referral20Credits', 'wotPlusCredits', 'wotPlusProBoostCredits',
           'originalXP', 'subtotalXP', 'xp', 'factualXP', 'premiumVehicleXP', 'dailyXPFactor10',
           'additionalXPFactor10', 'igrXPFactor10', 'achievementXP', 'squadXP',
           'referral20XP', 'playerRankXP', 'xpPenalty', 'originalXPPenalty',
           'creditsContributionIn', 'creditsContributionOut', 'creditsPenalty',
           'boosterXP', 'boosterXPFactor100', 'orderXP', 'eventXP', 'appliedPremiumTmenXPFactor100',
           'shots', 'directHits', 'piercings', 'explosionHits', 'kills', 'spotted',
           'damageDealt', 'damageReceived', 'damageBlockedByArmor', 'damageAssistedRadio',
           'damageAssistedTrack', 'damageAssistedStun', 'stunNum', 'deathReason',
           'isPremium', 'boosterCreditsFactor100', 'originalFreeXP', 'subtotalFreeXP',
           'freeXP', 'factualFreeXP', 'boosterFreeXP', 'boosterFreeXPFactor100',
           'eventFreeXP', 'orderFreeXP', 'achievementFreeXP', 'wotPlusFreeXP',
           'wotPlusProBoostFreeXP')


def capabilities(events=None):
    from battle_conquest.modes import supported_event_submodes
    result = {'schema': 1, 'fields': ['started_at', 'vehicles', 'economy', 'economy_version'] + list(METRICS),
            'modes': list(MODES),
            'verified_scenarios': ['random_single_standard', 'first_win', 'pet_bonus',
                                   'frontline_multi_standard', 'random_single_premium_150', 'negative_net',
                                   'random_single_premium_bonuses', 'free_xp_reserve_200',
                                   'clan_credit_reserve_30'],
            'assumed_scenarios': ['credit_reserve_50']}
    submodes = supported_event_submodes()
    if events is not None:
        submodes = sorted(set(submodes + events.supported()))
    if submodes:
        result['event_submodes'] = submodes
    return result


def header(events=None):
    return json.dumps(capabilities(events), separators=(',', ':'))


def quest_mode(bonus, constants=None):
    if not integer(bonus) or bonus < 1:
        return None
    if constants is None:
        from constants import ARENA_BONUS_TYPE as constants
    # Keep the historical classification intact. Training/tournament variants
    # sharing an old family are not an eligible challenge mode.
    names = {'random': ('REGULAR', 'RANDOM_NP2', 'EPIC_RANDOM'),
             'ranked': ('RANKED',), 'onslaught': ('COMP7', 'COMP7_LIGHT'),
             'stronghold': ('SORTIE_2', 'FORT_BATTLE_2'), 'frontline': ('EPIC_BATTLE',)}
    for mode, candidates in names.items():
        if bonus in [getattr(constants, name) for name in candidates if hasattr(constants, name)]:
            return mode
    from battle_conquest.modes import mode_of
    return 'other' if mode_of(bonus, constants) == 'other' else None


def fill(known, incoming):
    out = copy.deepcopy(known) if isinstance(known, dict) else {}
    for key, value in incoming.items():
        if value is None:
            continue
        if key not in out or out[key] is None:
            out[key] = copy.deepcopy(value)
        elif key in ('metrics', 'economy') and isinstance(value, dict) and isinstance(out[key], dict):
            out[key] = fill(out[key], value)
    return out


def observations(vehicle):
    economy = {}
    costs = {'autoLoadCost': 2, 'autoEquipCost': 3, 'autoEquipBoostersCost': 3}
    for key in ECONOMY:
        value = vehicle.get(key)
        if key == 'isPremium':
            if isinstance(value, bool):
                economy[key] = value
        elif key in costs:
            if isinstance(value, (list, tuple)) and len(value) == costs[key] and all(integer(v) for v in value):
                economy[key] = list(value)
        elif integer(value, signed=True):
            economy[key] = value
    return economy


def frontline_credits(vehicles):
    """Only the no-bonus per-vehicle correspondence observed in #1050.

    The received observation has no isPremium flag: the explicit factor and
    equal earnings establish the supported case, without inventing that flag.
    """
    bonuses = ('petSystemCredits', 'boosterCredits', 'orderCredits', 'eventCredits',
               'achievementCredits', 'premSquadCredits', 'referral20Credits',
               'wotPlusCredits', 'wotPlusProBoostCredits')
    costs = ('autoLoadCost', 'autoEquipCost', 'autoEquipBoostersCost')
    gross, net, complete_costs = 0, 0, True
    for vehicle in vehicles:
        economy = observations(vehicle)
        base = economy.get('originalCredits')
        premium = vehicle.get('isPremium')
        if ((premium is not None and premium is not False)
                or economy.get('appliedPremiumCreditsFactor100') != 100
                or not all(economy.get(key) == 0 for key in bonuses)
                or not integer(base) or economy.get('credits') != base
                or economy.get('factualCredits') != base):
            return {}
        gross += base
        if all(key in economy for key in costs) and integer(economy.get('autoRepairCost')):
            # Credit slots are actual debits; other currencies and inventory
            # replacement values are not expenses. Keep each vehicle's loss.
            net += base - economy['autoRepairCost'] - sum(economy[key][0] for key in costs)
        else:
            complete_costs = False
    metrics = {}
    if integer(gross):
        metrics['credits_gross'] = gross
    if complete_costs and integer(net, signed=True):
        metrics['credits_net'] = net
    return metrics


def details_of(results, constants=None):
    common, personal = results.get('common', {}), results.get('personal', {})
    mode = quest_mode(common.get('bonusType'), constants)
    if mode is None:
        return None
    out = {'mode': mode}
    start, duration = common.get('arenaCreateTime'), common.get('duration')
    if integer(start, 4102444799) and integer(duration, 86400):
        out['started_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(start))
    entries = [value for key, value in personal.items() if key != 'avatar']
    vehicles = [value for value in entries if isinstance(value, dict)]
    complete = len(entries) == len(vehicles)
    tanks = [value.get('typeCompDescr') for value in vehicles]
    if complete and tanks and len(tanks) <= 64 and all(integer(tank, 4294967295) and tank > 0 for tank in tanks):
        out['vehicles'] = sorted(set(tanks))
    raw_vehicles = []
    for vehicle in vehicles[:64]:
        entry = {'fields': observations(vehicle)}
        tank = vehicle.get('typeCompDescr')
        if integer(tank, 4294967295) and tank > 0:
            entry['tank_id'] = tank
        raw_vehicles.append(entry)
    if raw_vehicles:
        out['vehicle_observations'] = raw_vehicles
    if (mode == 'frontline' and complete and len(vehicles) > 1
            and len(out.get('vehicles', [])) == len(vehicles)):
        metrics = frontline_credits(vehicles)
        if metrics:
            out['metrics'] = metrics
    if not complete or len(vehicles) != 1:
        return out
    vehicle = vehicles[0]
    metrics = {}
    for ours, theirs in (('shots', 'shots'), ('hits', 'directHits'),
                         ('piercings', 'piercings'), ('explosion_hits', 'explosionHits')):
        value = vehicle.get(theirs)
        if integer(value, 1000000):
            metrics[ours] = value
    metrics.update(xp_metrics(vehicle, mode))
    economy = observations(vehicle)
    costs = ('autoLoadCost', 'autoEquipCost', 'autoEquipBoostersCost')
    if economy:
        out['economy'] = economy
    # Do not generalise the observed credit formula to untested contexts.
    no_extra = ('boosterCredits', 'orderCredits', 'eventCredits', 'achievementCredits',
                'premSquadCredits', 'referral20Credits', 'wotPlusCredits', 'wotPlusProBoostCredits')
    standard = (mode == 'random' and vehicle.get('isPremium') is False
                and economy.get('appliedPremiumCreditsFactor100') == 100
                and all(economy.get(key) == 0 for key in no_extra))
    gross, earned, pet = (economy.get(key) for key in ('originalCredits', 'credits', 'petSystemCredits'))
    if (standard and all(integer(value) for value in (gross, earned, pet))
            and earned == gross + pet and economy.get('factualCredits') == earned):
        metrics['credits_gross'] = gross
        if all(key in economy for key in costs) and integer(economy.get('autoRepairCost')):
            # The first slot alone is credits. Never sum across currencies,
            # and never charge the theoretical value of consumed inventory.
            net = earned - economy['autoRepairCost'] - sum(economy[key][0] for key in costs)
            if integer(net, signed=True):
                metrics['credits_net'] = net
    metrics.update(premium_credits(vehicle, economy, mode))
    # The v2 server requires a complete single-vehicle identity. Keep the
    # established v1 proof when an old cached result lacks that identity.
    identified = len(out.get('vehicles', [])) == 1
    if mode == 'random' and identified and vehicle.get('appliedPremiumXPFactor100') == 150:
        # v2 makes the server recompute the same explicit, pre-deferred units.
        # Unsupported families remain absent rather than keeping old guesses.
        for key in ('xp_base', 'xp_wg', 'xp_total', 'credits_gross', 'credits_net'):
            metrics.pop(key, None)
        metrics.update(economy_metrics(vehicle, mode))
        out['economy_version'] = 2
    elif mode == 'random' and identified:
        normalized = economy_metrics(vehicle, mode)
        if normalized:
            # Legacy standard XP remains in the canonical v2 helper.
            metrics.update(normalized)
            out['economy_version'] = 2
    if metrics:
        out['metrics'] = metrics
    return out
