from common.crypto_utils import jws_verify
from common.request_sig import verify_request_sig
from consent_service.status_list import StatusList, check_index
from pep.types import Deny


def token_checks(token, req, now, ctx):
    try:
        c = jws_verify(token, ctx.trusted_keys)
    except Exception as exc:
        raise Deny("sig") from exc
    if c["aud"] != ctx.processor_id:
        raise Deny("aud")
    if not c["nbf"] - 30 <= now <= c["exp"] + 30 or c["nbf"] > c["exp"]:
        raise Deny("time")
    if c["sub"] != req.path_pid:
        raise Deny("subject")
    return c


def scope_checks(c, req):
    if req.purpose != c["purpose"]:
        raise Deny("purpose")
    if not req.fields or not set(req.fields) <= set(c["data_categories"]):
        raise Deny("fields")


def hardened_check(token, req, now, ctx):
    try:
        c = token_checks(token, req, now, ctx)
        if not verify_request_sig(c["cnf"]["x"], req.method, req.path, req.query, req.body, token, req.nonce, req.ts, req.sig):
            raise Deny("pop")
        if not req.nonce or len(req.nonce) > 128 or abs(now - req.ts) > 60 or ctx.nonces.seen_or_add(req.nonce):
            raise Deny("replay")
        if c["status"]["list_id"] != ctx.status.list_id:
            raise Deny("status_list")
        check_index(c["status"]["index"])
        view = ctx.status.get(now)
        if view is not None and StatusList.is_revoked(view.bits, c["status"]["index"]):
            raise Deny("revoked")
        scope_checks(c, req)
        return c
    except Deny:
        raise
    except Exception as exc:
        raise Deny("error") from exc
