"""Exercise discovery and publication through the live linking and capture paths."""
import json
import sys

from checks.battle_fixtures import ACCOUNT, Bonus, results
from checks.common import check
from checks.owner_isolation import fixture, OTHER
from checks.results_request import _Message
from checks.site_link import _Response, _Session


class ClientTypes(Bonus):
    GRINCH = 106
    EVENT = 700
    ALIAS = 700


class Transport(_Session):
    def fetch(self, url, answer, headers=None, timeout=None, **options):
        self.sent.append(dict(options, headers=headers, url=url, answer=answer))


def snapshot(*rules):
    return _Response(200, {'modes': ['other'], 'event_modes': {'schema': 1, 'rules': list(rules)}})


def check_dynamic_events():
    constants = type(sys)('constants')
    constants.ARENA_BONUS_TYPE = ClientTypes
    helpers = type(sys)('helpers')
    helpers.getClientVersion = lambda: 'v.test'
    previous = dict((name, sys.modules.get(name)) for name in ('constants', 'helpers'))
    try:
        sys.modules.update(constants=constants, helpers=helpers)
        _check_discovery()
        _check_missing_response()
        _check_startup()
        _check_pending_migration()
        _check_rules()
    finally:
        for name, value in previous.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


def _check_discovery():
    from battle_conquest.battle_reports import BattleReports
    from battle_conquest.results_request import Requests
    from battle_conquest.site_link import SiteLink
    player, places, queue, _, _, _ = fixture()
    session = Transport()
    site = SiteLink(session, places, player)
    reports = BattleReports(session, queue, places, player, events=site.events)
    context = {'region': 'eu', 'id': ACCOUNT}
    requests = Requests(session, reports.arrived, taking=lambda: False, context=lambda: context,
                        events=site.events)
    site.verify()
    requests._announced(None, _Message(2, {'arenaUniqueID': 123, 'bonusType': 700}))
    check('an early announcement waits for verified discovery support', len(session.sent) == 1)
    session.sent.pop()['answer'](snapshot())
    signal = session.sent.pop()
    check('announcement discovery works without eligibility or opening a result',
          signal['method'] == 'POST' and signal['url'].endswith('/api/mod/event-mode-observations')
          and signal['headers']['X-Mod-Secret'] == places.current.secret
          and json.loads(signal['post_data']) == {'schema': 1, 'bonus_type': 700, 'region': 'eu',
                                                 'symbols': ['ALIAS', 'EVENT'], 'client_version': 'v.test'})
    signal['answer'](_Response(200, {'schema': 1, 'ok': True}))
    reports.arrived(results(common={'bonusType': 700}))
    reports.arrived(results(common={'bonusType': 106}, arenaUniqueID=2))
    check('results deduplicate the announcement and keep Winter Raid', not session.sent
          and queue.all()[-1]['event_submode'] == 'winter_raid')
    site.events.observe({'bonusType': 705}, context)
    failure = session.sent.pop()['answer']
    places.set_enabled(False)
    failure(_Response(503))
    places.set_enabled(True)
    site.events.observe({'bonusType': 705}, context)
    check('a transient failure during pause does not consume the signal for the session',
          len(session.sent) == 1)
    for response in (_Response(200, {'schema': 1, 'ok': False}), _Response(204)):
        session.sent.pop()['answer'](response)
        delay, retry = session.callbacks.pop()
        check('an HTTP success without a positive receipt still backs off', delay >= 10)
        retry()
    session.sent.pop()['answer'](_Response(200, {'schema': 1, 'ok': True}))
    places.current.modes = ['ranked']
    reports.arrived(results(common={'bonusType': 701, 'winnerTeam': None}))
    check('an unreadable score still discovers the raw type from personal results',
          len(session.sent) == 1 and json.loads(session.sent[0]['post_data'])['symbols'] == [])
    session.sent.pop()['answer'](_Response(503))
    delay, retry = session.callbacks.pop()
    check('transient discovery failures back off', delay >= 10)
    retry()
    stale = session.sent.pop()['answer']
    places.set_enabled(False)
    site.events.observe({'bonusType': 702}, context)
    places.set_enabled(True)
    site.events.observe({'bonusType': 703}, dict(context, id=OTHER))
    check('pause and mismatched owner suppress discovery', not session.sent)
    site.events.observe({'bonusType': 702}, context)
    session.sent.pop()['answer'](_Response(429))
    delay, retry = session.callbacks.pop()
    player.account = OTHER
    site._account_changed()
    session.sent.pop()['answer'](_Response(200, {'modes': ['other'], 'account_id': OTHER,
                                                   'event_modes': {'schema': 1, 'rules': []}}))
    site.events.observe({'bonusType': 700}, dict(context, id=OTHER))
    check('one account cannot suppress discovery for another', len(session.sent) == 1)
    session.sent.pop()['answer'](_Response(200, {'schema': 1, 'ok': True}))
    retry()
    stale(_Response(401))
    check('switching links invalidates both callbacks and scheduled retries',
          not session.sent and places.enabled and not places.for_owner(('eu', ACCOUNT)).blocked)
    player.account = ACCOUNT
    site._account_changed()
    session.sent.pop()['answer'](snapshot())
    site.events.observe({'bonusType': 700}, context)
    check('a confirmed discovery survives switching away and back to the same link', not session.sent)
    places.remember('BC', ['other'], 'c' * 64)
    site.verify()
    session.sent.pop()['answer'](snapshot())
    site.events.observe({'bonusType': 700}, context)
    check('a replacement link has its own discovery receipts', len(session.sent) == 1)
    session.sent.pop()['answer'](_Response(401))
    check('discovery suspends only the revoked link', places.current.blocked == 'revoked')


def _check_missing_response():
    from battle_conquest import config
    from battle_conquest.site_link import SiteLink
    player, places, _, _, _, _ = fixture()
    session = Transport()
    site = SiteLink(session, places, player)
    context = {'region': 'eu', 'id': ACCOUNT}
    site.verify()
    session.sent.pop()['answer'](snapshot())
    site.events.observe({'bonusType': 700}, context)
    signal = session.sent.pop()
    delay, expire = session.callbacks.pop()
    check('the discovery deadline lets the transport time out first', delay > config.API_TIMEOUT)
    expire()
    delay, retry = session.callbacks.pop()
    check('a missing callback backs off before retrying', delay >= 10 and not session.sent)
    retry()
    second = session.sent.pop()
    check('discovery retries the same technical signal', signal['post_data'] == second['post_data'])
    second['answer'](_Response(200, {'schema': 1, 'ok': True}))
    session.callbacks.pop()[1]()
    signal['answer'](_Response(401))
    site.events.observe({'bonusType': 700}, context)
    check('a late response cannot revoke a confirmed link or restart retries',
          not places.current.blocked and not session.callbacks and not session.sent)

    site.events.observe({'bonusType': 701}, context)
    session.sent.pop()['answer'](_Response(503))
    retry = session.callbacks.pop()[1]
    numeric = dict(id=43, revision=9, symbol=None, slug='number', client_version='v.test', bonus_type=701)
    site.events.refresh({'event_modes': {'schema': 1, 'rules': [numeric]}})
    retry()
    check('publication cancels the outstanding retry', not session.sent)
    site.events.refresh({'event_modes': {'schema': 1, 'rules': []}})
    site.events.observe({'bonusType': 701}, context)
    check('after withdrawal an unconfirmed type can be signalled again', len(session.sent) == 1)


def _check_startup():
    from battle_conquest.battle_reports import BattleReports
    from battle_conquest.report_queue import Queue
    from battle_conquest.report_sender import Sender
    from battle_conquest.site_link import SiteLink
    symbolic = dict(id=42, revision=2, symbol='EVENT', slug='test_event')
    for scenario in ('published', 'timeout', 'older', 'failed'):
        player, places, queue, _, _, _ = fixture()
        session = Transport()
        site = SiteLink(session, places, player)
        reports = BattleReports(session, queue, places, player, events=site.events)
        sender = Sender(session, player, queue, places, garage=lambda: True, events=site.events)
        site.install()
        reports.arrived(results(common={'bonusType': 700}, arenaUniqueID=700))
        session.callbacks.pop(0)[1]()
        answer = session.sent.pop()['answer']
        sender.drain()
        check('an early Other report is durable but waits for /me',
              not session.sent and queue.captured(('eu', ACCOUNT, 700)))
        if scenario == 'published':
            answer(snapshot(symbolic))
            stored = Queue(store=queue._store).all()[0]
            check('startup rule survives a queue reload', stored.get('event_rule_id') == 42
                  and stored.get('event_rule_revision') == 2)
        elif scenario == 'failed':
            answer(_Response(503))
        elif scenario == 'timeout':
            session.callbacks.pop()[1]()
        else:
            answer(_Response(200, {'modes': ['other']}))
        sender.drain()
        row = json.loads(session.sent.pop()['post_data'])['battles'][0]
        check('startup releases the right report after ' + scenario,
              row.get('event_submode') == ('test_event' if scenario == 'published' else None)
              and row.get('event_rule_id') == (42 if scenario == 'published' else None)
              and row.get('event_rule_revision') == (2 if scenario == 'published' else None))


def _check_pending_migration():
    from battle_conquest.battle_reports import BattleReports
    from battle_conquest.destinations import Destination, Destinations
    from battle_conquest.site_link import SiteLink
    for legacy_first in (True, False):
        player, places, queue, _, _, _ = fixture()
        places.legacy = Destination(places.url, enabled=True, secret='c' * 64)
        places.save()
        places = Destinations(('other',), store=places._store, account=player)
        session = Transport()
        site = SiteLink(session, places, player)
        reports = BattleReports(session, queue, places, player, events=site.events)
        site.install()
        session.callbacks.pop(0)[1]()
        reports.arrived(results(common={'bonusType': 700}))
        requests = dict((item['headers']['X-Mod-Secret'], item['answer']) for item in session.sent)
        check('pending migration cannot delay the active lookup', len(requests) == 2)
        old = requests[places.legacy.secret]
        if legacy_first:
            old(_Response(503))
            check('migration failure leaves the active lookup pending', site.events.waiting(queue.all()[0]))
        requests[places.current.secret](snapshot(dict(id=42, revision=2, symbol='EVENT', slug='test_event')))
        if not legacy_first:
            old(snapshot(dict(id=99, revision=1, symbol='EVENT', slug='obsolete')))
        check('only the current key can classify the first result during migration',
              queue.all()[0].get('event_rule_id') == 42 and site.events.supported() == ['test_event'])
        check('migration is retained for retry or resolved independently',
              (places.legacy is not None) == legacy_first)


def _check_rules():
    from battle_conquest.battle_reports import BattleReports
    from battle_conquest.report_sender import Sender
    from battle_conquest.site_link import SiteLink
    player, places, queue, _, _, _ = fixture()
    session = Transport()
    site = SiteLink(session, places, player)
    reports = BattleReports(session, queue, places, player, events=site.events)
    sender = Sender(session, player, queue, places, events=site.events)
    symbolic = dict(id=42, revision=2, symbol='EVENT', slug='test_event', client_version='older', bonus_type=999)
    numeric = dict(id=43, revision=9, symbol=None, slug='number', client_version='v.test', bonus_type=701)
    site.verify()
    session.sent.pop()['answer'](snapshot(symbolic, numeric, dict(symbolic, symbol='RANKED'),
                                         dict(numeric, client_version='older', slug='wrong')))
    session.callbacks.pop()[1]()
    request = session.sent.pop()
    check('the next /me immediately advertises only local matches',
          json.loads(request['headers']['X-Mod-Capabilities'])['event_submodes']
          == ['number', 'test_event', 'winter_raid'])
    request['answer'](snapshot(symbolic, numeric))
    check('stable capabilities do not trigger another poll', not session.callbacks)
    for value, rule in [(700, symbolic), (701, numeric)]:
        reports.arrived(results(common={'bonusType': value}, arenaUniqueID=value))
        payload = json.loads(sender.payload(queue.all()))
        row = payload['battles'][-1]
        check('an active event reaches the queue and schema-1 batch',
              row['event_submode'] == rule['slug'] and row['event_rule_id'] == rule['id']
              and row['event_rule_revision'] == rule['revision']
              and rule['slug'] in payload['client']['capabilities']['event_submodes'] and not session.sent)
    site.verify()
    session.sent.pop()['answer'](snapshot(dict(symbolic, revision=4), numeric))
    reports.arrived(results(common={'bonusType': 700}, arenaUniqueID=702))
    check('a new revision applies only to subsequent battles even when the slug is unchanged',
          queue.all()[-1]['event_rule_revision'] == 4 and queue.all()[0]['event_rule_revision'] == 2)
    site.verify()
    stale = session.sent.pop()['answer']
    site.verify()
    session.sent.pop()['answer'](snapshot(symbolic, dict(symbolic, id=44, symbol='ALIAS', slug='conflict')))
    stale(snapshot(symbolic))
    reports.arrived(results(common={'bonusType': 700}, arenaUniqueID=710))
    check('conflicting rules stay generic and stale snapshots cannot restore them',
          not site.events.supported() and 'event_submode' not in queue.all()[-1])
    site.verify()
    session.sent.pop()['answer'](snapshot())
    reports.arrived(results(common={'bonusType': 701}, arenaUniqueID=711))
    check('withdrawal preserves saved reports and stops identifying new battles',
          'event_rule_id' not in queue.all()[-1] and queue.all()[0]['event_rule_id'] == 42)
    site.verify()
    session.sent.pop()['answer'](_Response(200, {'modes': ['other']}))
    session.sent[:] = []
    reports.arrived(results(common={'bonusType': 709}, arenaUniqueID=712))
    check('an older site gets ordinary reports only', not session.sent and queue.all()[-1]['mode'] == 'other')
