"""Own a demonstration stack; every access and attack travels through the real PEP."""
import asyncio
import json
import os
import secrets
import sqlite3
import time
from collections import Counter
from contextlib import closing

import httpx

from common.crypto_utils import b64u_dec, canon, jws_verify, pub_b64, pub_from_b64, sha256_hex
from common.request_sig import signed_headers
from config import PURPOSES, ROOT
from docs.audit_evidence import read_audit
from experiments.bootstrap import World
from experiments.stack import Stack


ATTACKS = {
    'wrong_recipient': ('Recipient binding', ['aud']),
    'wrong_subject': ('Subject binding', ['subject']),
    'tampered_request': ('Request integrity', ['pop']),
    'field_escalation': ('Field scope', ['fields']),
    'stolen_token': ('Holder possession', ['pop']),
    'replay': ('Replay protection', ['replay']),
}


class LabError(Exception):
    def __init__(self, message, status=409):
        self.message, self.status = message, status


class Controller:
    def __init__(self, stack_id=170):
        self.stack_id, self.stack, self.world = stack_id, None, None
        self.lock = asyncio.Lock()
        self.consents, self.actions, self.latest = {}, [], {}
        self.run_id = None

    def require(self):
        if self.stack is None:
            raise LabError('Start the live lab first.')

    async def stop(self):
        world, stack = self.world, self.stack
        self.world, self.stack = None, None
        try:
            if world:
                await world.client.aclose()
        finally:
            if stack:
                await asyncio.to_thread(stack.stop)

    async def start(self, options):
        await self.stop()
        stack = Stack(self.stack_id, mode=options.design, ttl=options.ttl,
                      prop=options.propagation, fail=options.fail_mode)
        try:
            await asyncio.to_thread(stack.start)
            world = World(stack)
            response = await world.client.get(stack.consent_url + '/.well-known/jwks.json')
            response.raise_for_status()
            self.public = pub_from_b64(response.json()['keys']['cs-key-1'])
        except BaseException:
            await asyncio.to_thread(stack.stop)
            raise
        self.stack, self.world = stack, world
        with closing(sqlite3.connect((stack.run_dir / 'delivery/records.db').resolve().as_uri() + '?mode=ro', uri=True)) as conn:
            self.principals = [row[0] for row in conn.execute('SELECT DISTINCT pid FROM records ORDER BY pid')]
        self.consents, self.actions, self.latest = {}, [], {}
        self.run_id = secrets.token_hex(8)
        self.record('lab_started', design=options.design, ttl=options.ttl,
                    propagation=options.propagation, fail_mode=options.fail_mode)
        return self.lab_info()

    def lab_info(self):
        if self.stack is None:
            return None
        cfg = self.stack.settings
        return dict(run_id=self.run_id, run_dir=self.stack.run_dir.relative_to(ROOT).as_posix(),
                    design=cfg.pep_mode, ttl=cfg.cache_ttl, propagation=cfg.propagation,
                    fail_mode=cfg.fail_mode, stack_id=cfg.stack_id, principals=self.principals)

    def record(self, operation, **details):
        self.require()
        row = dict(sequence=len(self.actions) + 1, ts=time.time(), operation=operation, **details)
        path = self.stack.run_dir / 'dashboard_actions.jsonl'
        with path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, allow_nan=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        self.actions.append(row)
        return row

    async def notices(self):
        self.require()
        rows = []
        for purpose in PURPOSES:
            response = await self.world.client.get(self.stack.consent_url + '/notice/' + purpose)
            response.raise_for_status()
            rows.append(response.json())
        return dict(notices=rows)

    def holder(self, purpose):
        return {'delivery': self.world.delivery_client, 'analytics': self.world.analytics_client,
                'order_status': self.world.agent}[purpose]

    async def give(self, request):
        self.require()
        holder = self.holder(request.purpose)
        await self.world.login(request.pid)
        aud, fields = PURPOSES[request.purpose]
        response = await self.world.client.post(self.stack.consent_url + '/consent', json=dict(
            sid=self.world.sessions[request.pid], purpose=request.purpose, aud=aud, categories=fields,
            notice_version=request.notice_version, action='agree', holder_pub=pub_b64(holder.key)))
        response.raise_for_status()
        result = response.json()
        digest = sha256_hex(canon(result['event']))
        if digest != result['event_hash']:
            raise LabError('The consent event hash did not verify.', 502)
        self.public.verify(b64u_dec(result['receipt']), bytes.fromhex(digest))
        jws_verify(result['token'], {'cs-key-1': self.public})
        # Re-consent revokes the earlier event before replacing its locally held token.
        previous = self.consents.get((request.pid, request.purpose))
        if previous and previous['state'] == 'granted':
            await self.world.withdraw(request.pid, purpose=request.purpose)
        holder.tokens[(request.pid, request.purpose)] = result['token']
        self.world.events[(request.pid, request.purpose)] = result['event']['event_id']
        event = result['event']
        receipt = dict(event_id=event['event_id'], event_hash=digest, signature=result['receipt'],
                       notice_version=event['notice']['version'], notice_sha256=event['notice']['sha256'],
                       purpose=event['purpose'], recipient=event['aud'], categories=event['categories'],
                       created_at=event['ts'], verified=True)
        self.consents[(request.pid, request.purpose)] = dict(state='granted', receipt=receipt)
        self.record('consent_given', pid=request.pid, purpose=request.purpose, event_id=event['event_id'],
                    event_hash=digest, receipt_verified=True)
        return dict(receipt=receipt, state='granted')

    async def withdraw(self, request):
        self.require()
        if (request.pid, request.purpose) not in self.consents:
            raise LabError('Give consent for this customer and purpose first.')
        await self.world.login(request.pid)
        result = await self.world.withdraw(request.pid, purpose=request.purpose)
        self.consents[(request.pid, request.purpose)]['state'] = 'withdrawn'
        self.record('consent_withdrawn', pid=request.pid, purpose=request.purpose,
                    event_id=result['event_id'], status_version=result['version'])
        return dict(state='withdrawn', withdrawal=result,
                    explanation='Withdrawal is recorded. Request access to observe processor enforcement.')

    def observed(self, result, pid, purpose, operation='access', **extra):
        reason = result.body.get('error', 'allowed' if result.status == 200 else 'unavailable')
        duration = result.t_recv - result.t_send
        item = dict(status=result.status, reason=reason, elapsed_ms=duration * 1000,
                    pid=pid, purpose=purpose, data=result.body if result.status == 200 else None, **extra)
        if operation == 'access':
            self.latest[(pid, purpose)] = item
        # Released data is visible to the operator but is never put in the action journal.
        self.record(operation, pid=pid, purpose=purpose, status=result.status, reason=reason,
                    elapsed_ms=duration * 1000, **{k: v for k, v in extra.items() if k != 'setup'})
        return item

    async def access(self, request):
        self.require()
        holder = self.holder(request.purpose)
        proc, fields = PURPOSES[request.purpose]
        token = holder.tokens.get((request.pid, request.purpose), '')
        options = {}
        if not token:
            headers = signed_headers(holder.key, 'GET', '/data/' + request.pid,
                                     {'purpose': request.purpose, 'fields': ','.join(fields)}, b'', token)
            headers.pop('Authorization')  # An absent token is not an invalid trailing-space HTTP header.
            options['headers'] = headers
        result = await holder.call(proc, request.pid, request.purpose, fields, token=token, **options)
        return self.observed(result, request.pid, request.purpose)

    async def attack(self, request):
        self.require()
        pid, attack = request.pid, request.attack
        purpose = 'order_status' if attack == 'wrong_recipient' else 'delivery'
        holder = self.holder(purpose)
        token = holder.tokens.get((pid, purpose))
        if not token:
            raise LabError('Give ' + purpose.replace('_', ' ') + ' consent before this attack.')
        args = dict(proc_id='delivery', pid=pid, purpose='delivery', fields=['address'], token=token)
        setup = None
        if attack == 'wrong_recipient':
            args.update(proc_id='analytics', purpose='analytics', fields=['order_history'])
        elif attack == 'wrong_subject':
            args['pid'] = 'P002' if pid != 'P002' else 'P001'
        elif attack == 'field_escalation':
            args['fields'] = ['order_status']  # Stored here, outside the delivery token's field scope.
        elif attack == 'stolen_token':
            args['key'] = self.world.agent.key
        elif attack in {'tampered_request', 'replay'}:
            headers = signed_headers(holder.key, 'GET', '/data/' + pid,
                                     {'purpose': 'delivery', 'fields': 'address'}, b'', token)
            args['headers'] = headers
            if attack == 'tampered_request':
                args['fields'] = ['order_status']
            else:
                setup = await holder.call(**args)
                self.observed(setup, pid, purpose, operation='attack_setup', attack=attack)
        result = await holder.call(**args)
        target, reasons = ATTACKS[attack]
        reason = result.body.get('error', 'allowed' if result.status == 200 else 'unavailable')
        verified = result.status == 403 and reason in reasons and (setup is None or setup.status == 200)
        outcome = ('SUCCEEDED' if result.status == 200 else 'BLOCKED' if result.status in (401, 403)
                   else 'UNAVAILABLE' if result.status is None else 'ERROR')
        return self.observed(result, pid, purpose, operation='attack', attack=attack, target_control=target,
                             target_verified=verified, outcome=outcome,
                             requested_purpose=args['purpose'], requested_processor=args['proc_id'],
                             setup=None if setup is None else dict(status=setup.status,
                                                                   reason=setup.body.get('error', 'allowed')))

    async def service(self, action):
        self.require()
        if action == 'stop':
            await asyncio.to_thread(self.stack.stop_consent)
        elif self.stack.processes['consent'].poll() is not None:
            await asyncio.to_thread(self.stack.start_consent)
        self.record('issuer_' + action)
        return dict(action=action)

    def audit(self, pid=None):
        self.require()
        rows = read_audit({p: self.stack.run_dir / p / 'pep.db' for p in ('delivery', 'analytics')})
        return [r for r in rows if pid is None or r['principal_pid'] == pid][-100:]

    async def state(self, pid):
        lab = self.lab_info()
        if not lab:
            return dict(lab=None, consents={}, services=[], actions=[], latest={}, counters={})
        async def health(name, url):
            try:
                response = await self.world.client.get(url + '/health', timeout=.5)
                healthy = response.status_code == 200
            except httpx.HTTPError:
                healthy = False
            return dict(name=name, healthy=healthy)
        services = await asyncio.gather(health('consent', self.stack.consent_url),
                                      *(health(p, self.stack.url(p)) for p in ('delivery', 'analytics')))
        actions = [a for a in self.actions if a.get('pid') == pid]
        counts = Counter(a.get('status') for a in actions if a['operation'] in {'access', 'attack', 'attack_setup'})
        return dict(lab=lab, services=services,
                    consents={p: self.consents.get((pid, p), {'state': 'not_granted', 'receipt': None}) for p in PURPOSES},
                    actions=actions[-100:], latest={p: self.latest.get((pid, p)) for p in PURPOSES},
                    counters=dict(allowed=counts[200], denied=counts[401] + counts[403],
                                  unavailable=counts[None], requests=sum(counts.values())))

    def export(self):
        self.require()
        return dict(kind='live_dashboard_session', **self.lab_info(), actions=self.actions,
                    receipts=[dict(pid=pid, purpose=purpose, **consent)
                              for (pid, purpose), consent in self.consents.items()], audit=self.audit(),
                    interpretation='Interactive demonstration observations; not campaign repetitions.')
