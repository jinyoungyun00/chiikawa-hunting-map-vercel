"""토스페이먼츠 테스트 결제 서버 함수 (Vercel Python Function, 표준 라이브러리만 사용)

GET  /api/toss                 결제창을 띄울 때 쓰는 클라이언트 키
POST /api/toss?action=confirm  결제 승인   {paymentKey, orderId, amount}
POST /api/toss?action=cancel   전액 취소   {paymentKey, cancelReason}

시크릿 키는 환경변수 TOSS_SECRET_KEY 로만 받고 브라우저에 내려보내지 않는다.
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlsplit

TOSS_API = "https://api.tosspayments.com/v1/payments"


class TossError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def keys():
    client = os.environ.get("TOSS_CLIENT_KEY", "").strip()
    secret = os.environ.get("TOSS_SECRET_KEY", "").strip()
    if not client or not secret:
        raise TossError(503, "TOSS_KEY_MISSING", "토스페이먼츠 테스트 키가 서버에 설정되지 않았습니다.")
    # 실습용 사이트이므로 라이브 키로는 절대 동작하지 않게 막는다.
    if not client.startswith("test_ck_") or not secret.startswith("test_sk_"):
        raise TossError(503, "TOSS_TEST_KEY_ONLY", "API 개별 연동용 테스트 키(test_ck_, test_sk_)만 사용할 수 있습니다.")
    return client, secret


def call(method, path, body=None, idempotency_key=None):
    _, secret = keys()
    headers = {
        "Authorization": "Basic " + base64.b64encode(f"{secret}:".encode()).decode(),
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(TOSS_API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e)
        except ValueError:
            err = {}
        raise TossError(e.code, err.get("code", "TOSS_ERROR"), err.get("message", "토스페이먼츠 요청에 실패했습니다."))
    except (OSError, ValueError):
        raise TossError(502, "TOSS_UNREACHABLE", "토스페이먼츠 서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.")


def text(body, name, maxlen):
    v = body.get(name)
    if not isinstance(v, str) or not v.strip() or len(v) > maxlen:
        raise TossError(400, "INVALID_REQUEST", f"{name} 값이 올바르지 않습니다.")
    return v.strip()


def public(p):
    """화면에 필요한 항목만 골라 돌려준다."""
    cancels = p.get("cancels") or []
    return {
        "paymentKey": p.get("paymentKey"),
        "orderId": p.get("orderId"),
        "status": p.get("status"),
        "totalAmount": p.get("totalAmount"),
        "method": p.get("method"),
        "easyPay": (p.get("easyPay") or {}).get("provider"),
        "approvedAt": p.get("approvedAt"),
        "cancelId": cancels[-1].get("transactionKey") if cancels else None,
        "canceledAt": cancels[-1].get("canceledAt") if cancels else None,
    }


def confirm(body):
    key, order_id = text(body, "paymentKey", 200), text(body, "orderId", 64)
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise TossError(400, "INVALID_REQUEST", "amount 값이 올바르지 않습니다.")
    if not re.fullmatch(r"[A-Za-z0-9_=-]{6,64}", order_id):
        raise TossError(400, "INVALID_REQUEST", "orderId 값이 올바르지 않습니다.")
    try:
        return public(call("POST", "/confirm", {"paymentKey": key, "orderId": order_id, "amount": amount}, f"confirm-{order_id}"))
    except TossError as e:
        # 승인은 됐는데 응답을 못 받고 새로고침한 경우: 실제 결제 내역을 조회해 확정한다.
        if e.code != "ALREADY_PROCESSED_PAYMENT":
            raise
        p = call("GET", "/" + quote(key, safe=""))
        if p.get("orderId") != order_id:
            raise
        return public(p)


def cancel(body):
    key, reason = text(body, "paymentKey", 200), text(body, "cancelReason", 200)
    path = "/" + quote(key, safe="")
    try:
        return public(call("POST", path + "/cancel", {"cancelReason": reason}))
    except TossError as e:
        if e.code != "ALREADY_CANCELED_PAYMENT":
            raise
        return public(call("GET", path))


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.run(lambda: {"clientKey": keys()[0]})

    def do_POST(self):
        self.run(self.post)

    def post(self):
        action = parse_qs(urlsplit(self.path).query).get("action", [""])[0]
        fn = {"confirm": confirm, "cancel": cancel}.get(action)
        if not fn:
            raise TossError(404, "NOT_FOUND", "존재하지 않는 API입니다.")
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise TossError(415, "INVALID_REQUEST", "JSON 요청만 받습니다.")
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= 10_000:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            raise TossError(400, "INVALID_JSON", "JSON 형식이 올바르지 않습니다.")
        return fn(body)

    def run(self, fn):
        try:
            status, data = 200, fn()
        except TossError as e:
            status, data = e.status, {"error": {"code": e.code, "message": e.message}}
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
