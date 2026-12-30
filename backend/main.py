import os
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

BASE_URL = "https://openapi.imeritz.com:9443"
APP_KEY = os.getenv("MERITZ_APP_KEY", "").strip()
APP_SECRET = os.getenv("MERITZ_APP_SECRET", "").strip()
MAC_OVERRIDE = os.getenv("MERITZ_MAC_ADDRESS", "").strip()
ALLOWED_ORIGINS = [
    x.strip()
    for x in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if x.strip()
]

app = FastAPI(title="Meritz Stock Price Bridge", version="1.1.0")

if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Content-Type"],
    )

_token: Optional[str] = None
_token_expires_at = 0.0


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
            detail="서버 환경변수 MERITZ_APP_KEY / MERITZ_APP_SECRET가 설정되지 않았습니다.",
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
        raise HTTPException(
            status_code=502,
            detail=f"메리츠 토큰 서버 통신 오류: {exc}",
        )

    if response.status_code != 200 or not data.get("access_token"):
        message = (
            data.get("rsp_sub_msg")
            or data.get("rsp_msg")
            or "토큰 발급에 실패했습니다."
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

    if (
        not isinstance(data, dict)
        or data.get("rsp_cd") != "0000"
        or not isinstance(data.get("data"), dict)
    ):
        if isinstance(data, dict):
            message = (
                data.get("rsp_sub_msg")
                or data.get("rsp_msg")
                or "시세 응답을 확인하지 못했습니다."
            )
        else:
            message = "잘못된 응답"
        return None, message

    row = data["data"]
    try:
        price = int(str(row.get("stck_prpr", "0")).replace(",", ""))
    except ValueError:
        return None, "현재가 값이 숫자가 아닙니다."

    if price <= 0:
        return None, "현재가 데이터가 없습니다."

    return {
        "code": code,
        "price": price,
        "change": row.get("prdy_vrss"),
        "change_rate": row.get("prdy_ctrt"),
    }, None


@app.get("/health")
def health():
    return {
        "ok": True,
        "provider": "Meritz Securities",
        "mode": "read-only",
    }


@app.get("/api/prices")
def prices(
    codes: str = Query(
        ...,
        description="Comma-separated six digit Korean stock codes",
    )
):
    code_list = list(
        dict.fromkeys(
            value.strip().zfill(6)
            for value in codes.split(",")
            if value.strip()
        )
    )

    if (
        not code_list
        or len(code_list) > 50
        or any(not (len(code) == 6 and code.isdigit()) for code in code_list)
    ):
        raise HTTPException(
            status_code=400,
            detail="종목코드는 6자리 숫자이며 한 번에 최대 50개까지 조회할 수 있습니다.",
        )

    items = []
    failures = []

    for index, code in enumerate(code_list):
        if index:
            time.sleep(0.15)
        item, error = get_price(code)
        if item:
            items.append(item)
        else:
            failures.append({"code": code, "message": error})

    return {
        "items": items,
        "failures": failures,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
