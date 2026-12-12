"""Delivery boundaries between reports and their responses."""
from checks.common import check
from checks.report_sender import _queue, _sender, _answer, _took


def check_live_account_before_delivery():
    from battle_conquest.account import Account
    from battle_conquest.report_sender import BATCH, Sender
    from checks.report_sender import (ACCOUNT, OTHER_ACCOUNT, SECRET, _Session,
                                      _places, _destination)

    for changed in (OTHER_ACCOUNT, None):
        session, queue = _Session(), _queue(count=BATCH + 1)
        live = [ACCOUNT]
        player = Account(session, account_id=lambda: live[0])
        player.install()
        sender = Sender(session, player, queue=queue, destinations=_places(_destination()),
                        garage=lambda: True)
        live[0] = changed
        sender._became_player()
        check('an early garage event cannot use a stale login: %r' % changed,
              not session.sent and not sender._busy and len(queue.all()) == BATCH + 1)
        live[0] = ACCOUNT
        sender.drain()
        live[0] = changed
        first = _answer(session, 200, _took(BATCH))
        check('a late receipt settles the first batch but cannot start the next: %r' % changed,
              player.account == ACCOUNT and not session.sent and not sender._busy
              and len(first['body']['battles']) == BATCH and len(queue.all()) == 1)
        player._follow()
        sender.drain()
        check('a missing or different player leaves the final report waiting', not session.sent)
        live[0] = ACCOUNT
        player._follow()
        sender.drain()
        last = _answer(session, 200, _took(1))
        check('the original account resumes just its remaining report',
              last['headers']['X-Mod-Secret'] == SECRET and not queue.all()
              and [row['arena_unique_id'] for row in last['body']['battles']] == [str(BATCH + 1)])


def check_report_sender_responses():
    from battle_conquest.report_sender import BATCH
    from battle_conquest.report_wire import rejections

    for reason in (17, True, ['bounds:xp'], {'code': 'bounds:xp'}, None, ''):
        queue = _queue(count=BATCH + 1)
        session, sender = _sender(queue)
        sender.drain()
        broken = False
        try:
            _answer(session, 200, {'accepted': 0, 'duplicates': 0, 'rejected': BATCH,
                    'results': [{'index': i, 'status': 'rejected', 'reason': reason} for i in range(BATCH)]})
        except (TypeError, ValueError):
            broken = True
        check('a malformed rejection code cannot stall the remaining backlog: %r' % reason,
              not broken and len(session.sent) == 1)
        _answer(session, 200, _took(1))
        check('the sender releases its in-flight gate and settles the final verdicts',
              not sender._busy and not queue.all())
        sender.drain()
        check('a malformed diagnostic never rearms a rejected battle', not session.sent)
    codes = rejections({'results': [None, {'status': 'accepted', 'reason': 'ignored'},
            {'status': 'rejected', 'reason': 'bounds:xp', 'message': 'private details'},
            {'status': 'rejected', 'reason': 'bounds:xp'}, {'status': 'rejected', 'reason': {'code': 'nested'}}]})
    check('diagnostic codes stay distinct strings and never expose messages or structured values', codes == ['bounds:xp', 'unknown'])
