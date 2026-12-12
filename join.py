# Join.py — SEND RequestJoinClan for every account in squad_accounts.json (BD)
# FIXED: self-contained, no external ffproto, lazy version fetch, BD host, robust parsing
import random, requests, json, aiohttp, asyncio, urllib3, ssl, binascii, re, traceback as tb
from datetime import datetime
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
from protobuf_decoder.protobuf_decoder import Parser

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

Key = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
Iv  = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])

# ═══════════════ BD REGION ═══════════════
REGION          = "BD"
BD_LOGIN_HOST   = "loginbp.ppmainecoonghj.com"
BD_MAJOR_LOGIN  = f"https://{BD_LOGIN_HOST}/MajorLogin"

ACCOUNTS_FILE   = "accounts.json"

# Fallbacks (used if network version fetch fails)
_DEFAULT_OB_VERSION   = "OB55"
_DEFAULT_PLAY_VERSION = "1.132.9"
_DEFAULT_LOGIN_URL    = f"https://{BD_LOGIN_HOST}/"

# Cache (populated by _ensure_version())
_VERSION_CACHE = {
    "login_url":  _DEFAULT_LOGIN_URL,
    "ob_version": _DEFAULT_OB_VERSION,
    "play_version": _DEFAULT_PLAY_VERSION,
    "loaded": False,
}


def FreeFireVer():
    """Fetch latest FF version info. Falls back to defaults on any error."""
    try:
        play_url = "https://play.google.com/store/apps/details?id=com.dts.freefireth&hl=en&gl=BD"
        headers = {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/120.0.0.0 Safari/537.36")
        }
        r = requests.get(play_url, headers=headers, timeout=15)
        r.raise_for_status()
        versions = re.findall(r"\b(1\.\d{1,3}\.\d{1,3})\b", r.text)
        if not versions:
            raise Exception("no version on Play Store page")
        play_version = versions[-1]

        ob_url = (f"https://version.ggwhitehawk.com/live/ver.php"
                  f"?version={play_version}"
                  f"&lang=en&device=android&channel=3rd_party"
                  f"&appstore=thirdparty&region={REGION}"
                  f"&whitelist_version=1.7.0&whitelist_sp_version=1.0.0"
                  f"&device_name=vivo%20V2538"
                  f"&device_CPU=ARM64%20FP%20ASIMD%20AES"
                  f"&device_GPU=Adreno%20%28TM%29%20722"
                  f"&device_mem=7282")
        ob = requests.get(ob_url, timeout=15)
        ob.raise_for_status()
        data = ob.json()
        if data.get("code") == 0 and data.get("remote_version"):
            play_version = data["remote_version"]
        ob_version = data.get("latest_release_version") or _DEFAULT_OB_VERSION
        login_url  = data.get("server_url") or _DEFAULT_LOGIN_URL
        return login_url, ob_version, play_version
    except Exception as e:
        print(f"[!] version fetch failed ({e}) — using fallbacks")
        return _DEFAULT_LOGIN_URL, _DEFAULT_OB_VERSION, _DEFAULT_PLAY_VERSION


def _ensure_version():
    """Lazy-load version info once (avoids network call at import time)."""
    if _VERSION_CACHE["loaded"]:
        return
    url, ob, play = FreeFireVer()
    _VERSION_CACHE["login_url"]    = url
    _VERSION_CACHE["ob_version"]   = ob
    _VERSION_CACHE["play_version"] = play
    _VERSION_CACHE["loaded"]       = True
    print(f"[*] Login URL : {url}")
    print(f"[*] OB Version: {ob}")
    print(f"[*] Client Ver: {play}")


def _ob():   _ensure_version(); return _VERSION_CACHE["ob_version"]
def _play(): _ensure_version(); return _VERSION_CACHE["play_version"]


# ═══════════════ UA generator ═══════════════
async def Ua():
    versions = ['4.0.18P6','4.0.19P7','4.0.20P1','4.1.0P3','4.1.5P2','4.2.1P8',
                '4.2.3P1','5.0.1B2','5.0.2P4','5.1.0P1','5.2.0B1','5.2.5P3',
                '5.3.0B1','5.3.2P2','5.4.0P1','5.4.3B2','5.5.0P1','5.5.2P3']
    models = ['SM-A125F','SM-A225F','SM-A325M','SM-A515F','SM-A725F','SM-M215F','SM-M325FV',
              'Redmi 9A','Redmi 9C','POCO M3','POCO M4 Pro','RMX2185','RMX3085',
              'moto g(9) play','CPH2239','V2027','OnePlus Nord','ASUS_Z01QD']
    android_versions = ['9','10','11','12','13','14']
    languages = ['en-US','bn-BD','hi-IN','es-MX','pt-BR','id-ID']
    countries = ['BGD','IND','USA','MEX','BRA','IDN']
    return (f"GarenaMSDK/{random.choice(versions)}({random.choice(models)};"
            f"Android {random.choice(android_versions)};"
            f"{random.choice(languages)};{random.choice(countries)};)")


# ═══════════════ Guest token grant ═══════════════
async def GeNeRaTeAccEss(uid, password):
    url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    headers = {
        "Host": "100067.connect.garena.com",
        "User-Agent": await Ua(),
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "close",
    }
    data = {
        "uid": uid, "password": password,
        "response_type": "token", "client_type": "2",
        "client_secret": "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3",
        "client_id": "100067",
    }
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, headers=headers, data=data) as r:
                if r.status != 200:
                    print(f"  ❌ token HTTP {r.status}: {(await r.text())[:120]}")
                    return None, None, None
                j = await r.json()
                oid = j.get("open_id"); tok = j.get("access_token"); plat = j.get("platform")
                if oid and tok:
                    return oid, tok, plat
                print(f"  ❌ missing open_id/access_token: {j}")
                return None, None, None
    except Exception as e:
        print(f"  ❌ network error: {e}"); tb.print_exc()
        return None, None, None


PLATFORM_NAMES = {
    0: "Guest", 1: "Garena", 3: "GarenaFacebook", 4: "GarenaGuest",
    5: "VK", 7: "GarenaHuawei", 8: "GarenaGoogle", 10: "GarenaApple",
    11: "GarenaTwitter",
}


# ═══════════════ Protobuf helpers ═══════════════
async def EnC_Vr(N):
    if N < 0: return b''
    H = []
    while True:
        b = N & 0x7F; N >>= 7
        if N: b |= 0x80
        H.append(b)
        if not N: break
    return bytes(H)

async def CrEaTe_VarianT(field_number, value):
    return await EnC_Vr((field_number << 3) | 0) + await EnC_Vr(value)

async def CrEaTe_LenGTh(field_number, value):
    ev = value.encode() if isinstance(value, str) else value
    return await EnC_Vr((field_number << 3) | 2) + await EnC_Vr(len(ev)) + ev

async def CrEaTe_ProTo(fields):
    packet = bytearray()
    for field, value in fields.items():
        if isinstance(value, dict):
            packet.extend(await CrEaTe_LenGTh(field, await CrEaTe_ProTo(value)))
        elif isinstance(value, int):
            packet.extend(await CrEaTe_VarianT(field, value))
        elif isinstance(value, (str, bytes)):
            packet.extend(await CrEaTe_LenGTh(field, value))
    return packet

async def encrypted_proto(encoded_hex):
    key = b'Yg&tc%DEuh6%Zc^8'
    iv  = b'6oyZDr22E3ychjM%'
    return AES.new(key, AES.MODE_CBC, iv).encrypt(pad(bytes(encoded_hex), AES.block_size))


# ═══════════════ Protobuf decoder ═══════════════
async def Fix_PackEt_by_redzed(parsed_results):
    result_dict = {}
    for result in parsed_results:
        field_data = {'wire_type': result.wire_type}
        if result.wire_type == "varint":
            field_data['data'] = result.data
        if result.wire_type == "string":
            field_data['data'] = result.data
        if result.wire_type == "bytes":
            field_data['data'] = result.data
        elif result.wire_type == 'length_delimited':
            field_data["data"] = await Fix_PackEt_by_redzed(result.data.results)
        result_dict[result.field] = field_data
    return result_dict

async def DeCode_PackEt(input_text):
    try:
        parsed = Parser().parse(input_text)
        d = await Fix_PackEt_by_redzed(parsed)
        return json.dumps(d)
    except Exception as e:
        print(f"[decode error] {e}")
        return None


# ═══════════════ MajorLogin ═══════════════
async def EncryptMajorLoginManual(open_id: str, access_token: str, platform):
    region_code = REGION
    fields = {
        1: open_id, 2: access_token,
        3: datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        4: "free fire", 5: platform,
        7: _play(),
        8: "Android OS 13 / API-33 (TKQ1.221114.001/V14.0.7.0.TGEINXM)",
        9: "Handheld", 10: "Grameenphone", 11: "CarrierDataNetwork",
        12: 1650, 13: 720, 14: "320",
        15: "ARM64 FP ASIMD AES | 4800 | 8",
        16: 5652, 17: "Adreno (TM) 610",
        18: "OpenGL ES 3.2 V@0502.41 (GIT@43fc279f3a, I58833f8ed4, 1679659134) (Date:03/24/23)",
        19: "Google|c6c902a0-850c-4758-a75f-67851f122f07",
        20: "103.148.14.66", 21: "en", 22: open_id,
        23: str(platform), 24: "Handheld", 25: "Xiaomi 220333QBI",
        26: region_code, 29: access_token, 30: 1,
        41: "Grameenphone", 42: "4G",
        57: "7428b253defc164018c604a1ebbfebdf",
        60: 104713, 61: 45770, 62: 1309, 64: 45898, 65: 104713,
        66: 45898, 67: 104713, 73: 1,
        74: "/data/app/pFI9snPRb2TQRYoVb_zUMw==/com.dts.freefireth-43iCx1eWjkGkTkiDOKADZw==/lib/arm64",
        76: 1,
        77: "4c322aeb56444feaa151d1ea91a8f7f2|/data/app/pFI9snPRb2TQRYoVb_zUMw==/com.dts.freefireth-43iCx1eWjkGkTkiDOKADZw==/base.apk",
        78: 3, 79: 2, 81: "64", 83: "2019120776", 86: "OpenGLES2",
        87: 4095, 88: platform, 90: "Dhaka", 91: "DH", 92: 6634,
        93: "android",
        94: "KqsHTwzBFanKbszglbFUUq6Kg5bccOrAkw1T6p8/RYB6/n1HQUQFiphekC0qve4ke3BiymNfrMhLuCrlgstRYpspkHs=",
        95: 111207,
        96: '{"cur_rate":null,"support_etc2":false}',
        97: 1, 99: str(platform), 100: str(platform),
        102: "4b004346025b0f0632", 103: 1,
    }
    serialized = await CrEaTe_ProTo(fields)
    return await encrypted_proto(serialized)


async def MajorLogin(payload, login_url=None):
    """POST encrypted MajorLogin payload. Returns raw response bytes or None."""
    login_url = login_url or BD_MAJOR_LOGIN
    Hr = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "X-Ga-Sv": "1789534056",
        "Authorization": "Bearer ",
        "X-Ga": "v1 1",
        "ReleaseVersion": _ob(),
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": "2018.4.12f1",
        "Connection": "Keep-Alive",
        "Expect": "100-continue",
    }
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    async with aiohttp.ClientSession() as s:
        async with s.post(login_url, data=payload, headers=Hr, ssl=ssl_ctx) as r:
            body = await r.read()
            if r.status != 200:
                print(f"  ❌ MajorLogin HTTP {r.status}: {body[:200]!r}")
                return None
            # Most FF servers prefix 64 bytes of header
            for skip in (64, 0, 4, 8):
                if len(body) > skip:
                    return body[skip:]
            return body


# ═══════════════ RequestJoinClan ═══════════════
async def SendRequestJoinClan(base_url, jwt, clan_id, region):
    """
    Send RequestJoinClan { 1: clan_id } to {base_url}/RequestJoinClan.
    Returns (status, raw_bytes).
    """
    if not base_url.endswith("/"):
        base_url = base_url + "/"
    url = f"{base_url}RequestJoinClan"

    proto_body = await CrEaTe_ProTo({1: int(clan_id)})
    payload = await encrypted_proto(proto_body)

    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "X-Ga-Sv": "1789534056",
        "Authorization": f"Bearer {jwt}",
        "X-Ga": "v1 1",
        "ReleaseVersion": _ob(),
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": "2018.4.12f1",
        "Connection": "Keep-Alive",
        "Expect": "100-continue",
        "X-Region": str(region).upper(),
    }

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    async with aiohttp.ClientSession() as s:
        async with s.post(url, data=payload, headers=headers, ssl=ssl_ctx) as r:
            resp = await r.read()
            return r.status, resp


# ═══════════════ Region extraction ═══════════════
def _extract_region(data: dict) -> str:
    """Try to read region code from MajorLogin response; fall back to BD."""
    # Common layout: field 25 -> {1: "BD"}
    try:
        f25 = data.get("25", {})
        if isinstance(f25, dict):
            inner = f25.get("data", f25)
            if isinstance(inner, dict):
                f1 = inner.get("1", {})
                if isinstance(f1, dict) and isinstance(f1.get("data"), str):
                    return f1["data"].upper()
                if isinstance(f1, str):
                    return f1.upper()
        # fallback: any known region code in decoded string
        for k in ("2", "3", "4", "6", "24"):
            v = data.get(k, {})
            if isinstance(v, dict) and isinstance(v.get("data"), str):
                val = v["data"].upper()
                if val in ("BD", "IND", "ME", "SG", "TW", "VN", "TH", "ID"):
                    return val
    except Exception:
        pass
    return REGION


# ═══════════════ Per-account processing ═══════════════
async def ProcessAccount(account, clan_id, idx, total):
    uid      = account.get("uid")
    password = account.get("pass") or account.get("password")
    tag      = f"uid={uid}"
    print(f"\n[{idx}/{total}] 👤 {tag}")

    if not uid or not password:
        print("  ❌ Missing uid / pass")
        return

    # 1. guest token
    try:
        open_id, access_token, platform = await GeNeRaTeAccEss(uid, password)
    except Exception as e:
        print(f"  ❌ Token grant exception: {e}")
        return
    if not open_id or not access_token:
        print("  ❌ Failed to get open_id / access_token")
        return
    print(f"  ✅ token ok — open_id={open_id[:8]}… platform={platform}")

    # 2. MajorLogin
    try:
        login_req  = await EncryptMajorLoginManual(open_id, access_token, platform or 4)
        login_resp = await MajorLogin(login_req, BD_MAJOR_LOGIN)
    except Exception as e:
        print(f"  ❌ MajorLogin exception: {e}")
        return
    if not login_resp:
        print("  ❌ MajorLogin empty response")
        return

    decoded = await DeCode_PackEt(binascii.hexlify(login_resp).decode())
    if not decoded:
        print("  ❌ failed to decode MajorLogin response")
        return
    try:
        data = json.loads(decoded)
    except Exception:
        print("  ❌ invalid json from decode")
        return

    if "13" in data:
        print("  🚫 account BANNED — skipping")
        return

    if "8" not in data or "10" not in data:
        print(f"  ❌ missing jwt/url: keys={list(data.keys())}")
        return

    jwt      = data["8"]["data"]
    base_url = data["10"]["data"]
    region   = _extract_region(data)
    print(f"  ✅ login ok — region={region} url={base_url}")

    # 3. RequestJoinClan
    try:
        status, resp = await SendRequestJoinClan(base_url, jwt, clan_id, region)
    except Exception as e:
        print(f"  ❌ JoinClan exception: {e}")
        return

    print(f"  📤 HTTP {status}")
    if resp:
        parsed = await DeCode_PackEt(binascii.hexlify(resp).decode())
        print(f"  📥 response: {parsed}")
    else:
        print("  ✅ empty response (usually = success)")


# ═══════════════ Main ═══════════════
async def main():
    _ensure_version()

    if not os.path.exists(ACCOUNTS_FILE):
        print(f"❌ {ACCOUNTS_FILE} not found — run gen.py first")
        return

    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        accounts = json.load(f)
    if not isinstance(accounts, list) or not accounts:
        print(f"❌ {ACCOUNTS_FILE} is empty or invalid")
        return

    clan_id = input("Enter Clan ID: ").strip()
    if not clan_id.isdigit():
        print("❌ Clan ID must be numeric")
        return

    print(f"🔎 Sending RequestJoinClan for {len(accounts)} account(s) → clan {clan_id}\n")

    results = await asyncio.gather(*[
        ProcessAccount(acc, clan_id, i, len(accounts))
        for i, acc in enumerate(accounts, 1)
    ], return_exceptions=True)

    ok = sum(1 for r in results if not isinstance(r, Exception))
    print(f"\n[+] done — {ok}/{len(accounts)} processed without exception")


if __name__ == "__main__":
    import os  # noqa: E402  (kept here so top-level imports stay clean)
    asyncio.run(main())