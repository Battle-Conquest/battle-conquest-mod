"""Duplicate captures, owner-scoped enrichment and disk failure recovery."""
import copy
import os
import shutil
import tempfile
from contextlib import contextmanager

from checks.battle_fixtures import ACCOUNT, Bonus, owned, results
from checks.common import check
from checks.owner_isolation import fixture, raw, OTHER
from checks.report_sender import HERE, _answer, _sender


@contextmanager
def _disk_full():
    from battle_conquest import report_queue

    def unavailable(*args):
        raise IOError('temporary disk failure')

    save = report_queue.save_json
    report_queue.save_json = unavailable
    try:
        yield
    finally:
        report_queue.save_json = save


def check_duplicate_queue_writes():
    from battle_conquest import report_queue as module
    from battle_conquest.battle_report import report_of

    directory = tempfile.mkdtemp()
    store = os.path.join(directory, 'queue')
    save = module.save_json
    writes = []

    def counted(path, payload):
        writes.append(path)
        save(path, payload)

    try:
        reports = [owned(report_of(results(arenaUniqueID=i), constants=Bonus))
                   for i in range(1, module.LIMIT + 1)]
        save(store, {'schema': module.SCHEMA, 'reports': reports})
        queue = module.Queue(store)
        module.save_json = counted
        last = reports[-1]
        check('eleven identical captures at capacity need no writes and remain duplicates',
              not any(queue.add(copy.deepcopy(last)) for _ in range(11))
              and not writes and queue.all() == reports)

        # Enriching quest evidence also reopens the list of destinations owed.
        richer = dict(copy.deepcopy(last), sent=[])
        richer['quest_details'].setdefault('metrics', {})['shots'] = 0
        check('new quest evidence is persisted once and keeps the previous complete copy',
              not queue.add(richer) and not queue.add(copy.deepcopy(richer))
              and writes == [store] and module.Queue(store).all()[-1] == richer
              and module.Queue(store + '.bak').all() == reports)

        queue.all()[0]['event_rule_id'] = 42
        check('a duplicate also flushes outstanding in-place changes to another report',
              not queue.add(richer) and len(writes) == 2
              and module.Queue(store).all()[0]['event_rule_id'] == 42)
    finally:
        module.save_json = save
        shutil.rmtree(directory)


def check_duplicate_queue_recovery():
    from battle_conquest import report_queue as module
    from battle_conquest.local_store import load_json, save_json

    directory = tempfile.mkdtemp()
    store = os.path.join(directory, 'queue')
    try:
        report = owned({'arena_unique_id': '91', 'mode': 'ranked'})
        save_json(store + '.bak', {'schema': module.SCHEMA, 'reports': [report]})
        queue = module.Queue(store)
        check('a duplicate restores the missing primary file after reading the backup',
              not queue.add(report) and os.path.isfile(store) and load_json(store)['reports'] == [report])

        save_json(store, {'schema': 1, 'reports': [report]})
        queue = module.Queue(store)
        isolated = copy.deepcopy(queue.all()[0])
        check('a duplicate completes migration without releasing a quarantined report',
              not queue.add(isolated) and load_json(store)['schema'] == module.SCHEMA
              and load_json(store)['reports'] == [isolated] and module.Queue(store).isolated() == 1)
    finally:
        shutil.rmtree(directory)


def check_owner_capture_write_failure():
    from battle_conquest import report_queue as module
    player, places, queue, session, reports, sender = fixture()
    # B is already durable; the next write fails while capturing A in the
    # same arena. Losing A cannot be repaired by rereading the old queue file.
    reports.capture(raw(OTHER), constants=Bonus)
    captured = []
    reports.on_capture(lambda report: captured.append(report['account']))
    with _disk_full():
        check('a temporary write failure still retains the newly captured battle',
              reports.capture(raw(), constants=Bonus)
              and sorted(r['account'] for r in queue.all()) == sorted([ACCOUNT, OTHER]))
        check('retained capture can still wake the ordinary delivery path', captured == [ACCOUNT])
        check('the previous complete disk copy remains readable during failure',
              [r['account'] for r in module.Queue(store=queue._store).all()] == [OTHER])
    check('a durable duplicate for B retries the failed capture for A in the same arena',
          not reports.capture(raw(OTHER), constants=Bonus)
          and queue.captured(('eu', ACCOUNT, 91))
          and module.Queue(queue._store).all() == queue.all())
    reports.capture(raw(arena=92), constants=Bonus)
    restored = module.Queue(store=queue._store)
    check('the next successful write includes the retained battle, not only the newest one',
          sorted((r['account'], r['arena_unique_id']) for r in restored.all()) ==
          sorted([(OTHER, '91'), (ACCOUNT, '91'), (ACCOUNT, '92')]))
    sender.drain()
    check('recovered captures leave only with their owner matching proof',
          session.sent[0]['body']['account']['id'] == int(ACCOUNT)
          and len(session.sent[0]['body']['battles']) == 2)
    _answer(session, 200, {'results': [{'index': 0, 'status': 'accepted'},
                                     {'index': 1, 'status': 'accepted'}]})
    check('recovering A does not settle B same-arena report',
          len(queue.all()) == 1 and queue.all()[0]['account'] == OTHER)


def check_owner_enrichment_write_failure():
    from battle_conquest import report_queue as module
    player, places, queue, session, reports, sender = fixture()
    report = owned({'arena_unique_id': '91', 'mode': 'ranked',
                    'metrics': {'xp': 10}, 'quest_details': {'metrics': {'shots': 1}}})
    queue.add(report)
    enriched = copy.deepcopy(report)
    enriched['quest_details']['metrics']['hits'] = 1
    with _disk_full():
        check('a duplicate stays a duplicate when its enrichment cannot yet be persisted',
              not queue.add(enriched) and len(queue.all()) == 1)
        check('new optional evidence is retained in memory despite the disk failure',
              queue.all()[0]['quest_details']['metrics'] == {'shots': 1, 'hits': 1})
    check('the unchanged enrichment retries the failed write before settling recovery',
          not queue.captured(('eu', ACCOUNT, 91)) and not queue.add(enriched)
          and queue.captured(('eu', ACCOUNT, 91)))
    restored = module.Queue(store=queue._store)
    check('a later successful write persists the retained evidence without changing historical counters',
          restored.all()[0]['quest_details']['metrics'] == {'shots': 1, 'hits': 1}
          and restored.all()[0]['metrics'] == {'xp': 10})


def check_queue_upgrade():
    from battle_conquest.battle_report import report_of
    from battle_conquest.local_store import load_json, save_json
    from battle_conquest.report_queue import Queue
    from battle_conquest.report_wire import wire

    directory = tempfile.mkdtemp()
    try:
        store = os.path.join(directory, 'queue')
        pending = owned(report_of(results(arenaUniqueID=91), constants=Bonus))
        check('new captures contain no local table data', 'history_observations' not in pending)
        other = owned(dict(pending, sent=[HERE], accepted_by=[HERE]), OTHER)
        isolated = {'arena_unique_id': '92', 'quarantine': 'legacy owner is unverified'}
        reports = [pending, other, isolated]
        legacy = {'schema': 2, 'history': {'old': [{'arena': '90', 'mode': 'ranked'}]},
                  'reports': [dict(r, history_observations={'fields': {'xp': 42}}) for r in reports]}
        save_json(store, legacy)
        queue = Queue(store)
        check('upgrading preserves the backlog, other accounts and quarantine',
              queue.all() == reports and queue.isolated() == 1 and load_json(store) == legacy)
        with _disk_full():
            check('an unsuccessful upgrade keeps the old file recoverable',
                  not queue.add(copy.deepcopy(pending)) and load_json(store) == legacy)
        check('the next duplicate retries cleanup and preserves the previous file',
              not queue.add(copy.deepcopy(pending)) and load_json(store + '.bak') == legacy
              and load_json(store) == {'schema': 2, 'reports': reports})

        session, sender = _sender(Queue(store), refused=os.path.join(directory, 'refused.json'))
        sender.drain()
        check('only the outstanding battle is sent with its quest evidence',
              len(session.sent) == 1 and session.sent[0]['body']['battles'] == [wire(pending)])
        _answer(session, 200, {'results': [{'index': 0, 'status': 'accepted'}]})
        check('a confirmation leaves only other owners and isolated reports on disk',
              load_json(store) == {'schema': 2, 'reports': [other, isolated]})
    finally:
        shutil.rmtree(directory)
