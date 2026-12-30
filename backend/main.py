import os
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Optional

import requests
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

BASE_URL = "https://openapi.imeritz.com:9443"
APP_KEY = os.getenv("MERITZ_APP_KEY", "").strip()
APP_SECRET = os.getenv("MERITZ_APP_SECRET", "").strip()
MAC_OVERRIDE = os.getenv("MERITZ_MAC_ADDRESS", "").strip()

# GitHub Pages origin for this app is allowed by default.
# Set ALLOWED_ORIGINS in Render to a comma-separated list to override/add origins.
_env_origins = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "").split(",") if x.strip()]
ALLOWED_ORIGINS = _env_origins or ["https://gkaycraft-droid.github.io"]

app = FastAPI(title="Meritz Stock Price Bridge", version="1.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)

_token: Optional[str] = None
_token_expires_at = 0.0

# Basic per-IP request throttling for this public, read-only endpoint.
_request_log = defaultdict(deque)
RATE_WINDOW_SECONDS = 60
RATE_LIMIT = 20


def check_rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    q = _request_log[ip]
    while q and now - q[0] > RATE_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="요청이 너무 많습니다. 잠시 후 다시 시도하세요.")
    q.append(now)


def mac_address() -> str:
    if MAC_OVERRIDE:
        return MAC_OVERRIDE.upper().replace(":", "").replace("-", "")
    n = uuid.getnode()
    return "".join(f"{(n >> s) & 0xFF:02X}" for s in range(40, -1, -8))


def get_token() -> str:
    global _token, _token_expires_at
    if not APP_KEY or not APP_SECRET:
        raise HTTPException(
            status_code=503,
            detail="Render 환경변수 MERITZ_APP_KEY / MERITZ_APP_SECRET가 설정되지 않았습니다.",
        )
    if _token and time.time() < _token_expires_at - 60:
        return _token
    try:
        response = requests.post(
            BASE_URL + "/oauth2/token",
            headers={"content-type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "client_credentials",
                "client_id": APP_KEY,
                "client_secret": APP_SECRET,
                "scope": "login",
            },
            timeout=20,
        )
        data = response.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"메리츠 토큰 서버 통신 오류: {exc}")

    if response.status_code != 200 or not isinstance(data, dict) or not data.get("access_token"):
        message = (
            data.get("rsp_sub_msg") or data.get("rsp_msg") or "토큰 발급에 실패했습니다."
            if isinstance(data, dict) else "토큰 응답 형식이 올바르지 않습니다."
        )
        raise HTTPException(status_code=502, detail=f"메리츠 인증 실패: {message}")

    _token = data["access_token"]
    _token_expires_at = time.time() + int(data.get("expires_in", 3600))
    return _token


def get_price(code: str):
    headers = {
        "authorization": f"Bearer {get_token()}",
        "mac_address": mac_address(),
    }
    try:
        response = requests.get(
            BASE_URL + "/market/v1/prices",
            params={"mrkt_div_code": "J", "iscd": code},
            headers=headers,
            timeout=20,
        )
        data = response.json()
    except Exception as exc:
        return None, f"메리츠 서버 통신 오류: {exc}"

    if not isinstance(data, dict):
        return None, "메리츠 시세 응답 형식이 올바르지 않습니다."

    rsp_code = str(data.get("rsp_cd", data.get("rt_cd", "0000")))
    if rsp_code not in ("0000", "0"):
        return None, data.get("rsp_sub_msg") or data.get("rsp_msg") or data.get("msg1") or "메리츠 시세 조회 실패"

    # Accept the documented data object and common output object variants.
    row = data.get("data")
    if not isinstance(row, dict):
        row = data.get("output")
    if not isinstance(row, dict):
        row = data.get("output1")
    if not isinstance(row, dict):
        return None, data.get("rsp_sub_msg") or data.get("rsp_msg") or "시세 데이터 항목이 없습니다."

    raw_price = row.get("stck_prpr", row.get("price", row.get("last")))
    try:
        price = int(str(raw_price or "0").replace(",", "").strip())
    except (ValueError, TypeError):
        return None, "현재가 값이 숫자가 아닙니다."
    if price <= 0:
        return None, "현재가 데이터가 없습니다."

    return {
        "code": code,
        "price": price,
        "change": row.get("prdy_vrss", row.get("change")),
        "change_rate": row.get("prdy_ctrt", row.get("change_rate")),
    }, None


@app.get("/health")
def health(request: Request):
    check_rate_limit(request)
    return {"ok": True, "provider": "Meritz Securities", "mode": "read-only"}


@app.get("/api/prices")
def prices(
    request: Request,
    codes: str = Query(..., description="Comma-separated six digit Korean stock codes"),
):
    check_rate_limit(request)
    code_list = list(
        dict.fromkeys(
            value.strip().upper().zfill(6)
            for value in codes.split(",")
            if value.strip()
        )
    )
    if (
        not code_list
        or len(code_list) > 50
        or any(not (len(code) == 6 and code.isalnum()) for code in code_list)
    ):
        raise HTTPException(
            status_code=400,
            detail="종목코드는 6자리 영숫자이며 한 번에 최대 50개까지 조회할 수 있습니다.",
        )

    items = []
    failures = []
    for index, code in enumerate(code_list):
        if index:
            time.sleep(0.15)
        try:
            item, error = get_price(code)
        except HTTPException as exc:
            item, error = None, str(exc.detail)
        if item:
            items.append(item)
        else:
            failures.append({"code": code, "message": error})

    return {
        "items": items,
        "failures": failures,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
