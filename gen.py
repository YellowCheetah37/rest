# gen.py — generate fresh Free Fire BD accounts, save for eren.py to use
# FIXED: self-contained (no external app.py) + Region = BD
import asyncio, json, os, time, uuid, random, string, hashlib, hmac, warnings
from datetime import datetime

import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore")

# ═══════════════ BD ONLY ═══════════════
REGION = "BD"
LANG   = "bn"

JSON_FILE = "accounts.json"
TXT_FILE  = "accounts.txt"

# ---- MSDK constants ----
MSDK_APP_VER  = "1.132.9"
MSDK_VER_CODE = "2024010012"
MSDK_UA = f"GarenaMSDK/4.0.42(NX809J ;Android 9;en;US;app {MSDK_APP_VER} {MSDK_VER_CODE};)"
HKEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

AES_KEY = b'Yg&tc%DEuh6%Zc^8'
AES_IV  = b'6oyZDr22E3ychjM%'

RELEASE_VERSION = "OB55"
UNITY_VERSION   = "2018.4.12f1"
CLIENT_VERSION  = "1.132.9"

BD_LOGIN_HOST  = "loginbp.ppmainecoonghj.com"
BD_MAJOR_LOGIN = f"https://{BD_LOGIN_HOST}/MajorLogin"
BD_GETLOGIN    = "https://clientbp.ppmainecoonghj.com/GetLoginData"

HARDCODED_CONFIG = {
    "latest_release_version": "OB55",
    "remote_version":         "1.132.9",
    "cdn_url":                "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/",
    "abhotupdate_cdn_url":    "https://core-bs.ggpolarbear.com/live/ABHotUpdates/",
    "vercfg_sign":            "1.cb1040c1d5eee1d8",
    "region":                 REGION,
    "lang":                   LANG,
    "country_code":           REGION,
    "server_url":             f"https://{BD_LOGIN_HOST}/",
    "client_url":             "https://clientbp.ggpolarbear.com/",
}

PASSWORD = None  # filled per-account

# ---- ASCII BANNER ----
def print_banner():
    print(r"""
    ██████╗ ██████╗ ███╗   ██╗     ██████╗ ██████╗ ██████╗ ███████╗██╗  ██╗
    ██╔══██╗██╔══██╗████╗  ██║    ██╔════╝██╔═══██╗██╔══██╗██╔════╝╚██╗██╔╝
    ██████╔╝██████╔╝██╔██╗ ██║    ██║     ██║   ██║██║  ██║█████╗   ╚███╔╝ 
    ██╔═══╝ ██╔══██╗██║╚██╗██║    ██║     ██║   ██║██║  ██║██╔══╝   ██╔██╗ 
    ██║     ██║  ██║██║ ╚████║    ╚██████╗╚██████╔╝██████╔╝███████╗██╔╝ ██╗
    ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═══╝     ╚═════╝ ╚═════╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝
                    PRN CODEX ACCOUNT GENERATOR
    """)

# ---- crypto helpers ----
def _gen_sig(payload: str) -> str:
    return hmac.new(HKEY.encode(), payload.encode(), hashlib.sha256).hexdigest()

def _aes_encrypt(data: bytes) -> bytes:
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(data, 16))

def _aes_decrypt(data: bytes) -> bytes:
    data = data[:len(data) // 16 * 16]
    dec = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(data)
    try:
        return unpad(dec, 16)
    except ValueError:
        return dec

# ---- minimal protobuf writer ----
def _varint(n: int) -> bytes:
    if n < 0: return b''
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n: b |= 0x80
        out.append(b)
        if not n: break
    return bytes(out)

def _tag(f: int, wt: int) -> bytes: return _varint((f << 3) | wt)
def _f_int(f: int, v: int) -> bytes: return _tag(f, 0) + _varint(v)
def _f_str(f: int, v) -> bytes:
    b = v.encode() if isinstance(v, str) else v
    return _tag(f, 2) + _varint(len(b)) + b

def _proto(fields: dict) -> bytes:
    out = bytearray()
    for f, v in fields.items():
        if isinstance(v, int):   out += _f_int(f, v)
        elif isinstance(v, (str, bytes)): out += _f_str(f, v)
    return bytes(out)

def _first_varint(data: bytes, want: int):
    off = 0
    while off < len(data):
        key = shift = 0
        while True:
            b = data[off]; off += 1
            key |= (b & 0x7F) << shift
            if not (b & 0x80): break
            shift += 7
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v = shift = 0
            while True:
                b = data[off]; off += 1
                v |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            if fn == want: return v
        elif wt == 2:
            ln = shift = 0
            while True:
                b = data[off]; off += 1
                ln |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            off += ln
        elif wt == 1: off += 8
        elif wt == 5: off += 4
        else: break
    return None

# ---- password stash ----
_PW_STASH: dict = {}

# ---- guest register / token (GOP) ----
def guest_register(tag, device_id):
    password = ''.join(random.choices(string.ascii_uppercase + string.digits, k=64))
    body = json.dumps({"app_id": 100067, "client_type": 2,
                       "password": password, "source": 2}, separators=(',', ':'))
    headers = {
        "User-Agent": MSDK_UA,
        "Authorization": f"Signature {_gen_sig(body)}",
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "Host": "100067.connect.garena.com",
        "Connection": "Keep-Alive",
    }
    r = requests.post("https://100067.connect.garena.com/api/v2/oauth/guest:register",
                      headers=headers, data=body, verify=False, timeout=20)
    j = r.json()
    if "data" in j and "uid" in j["data"]:
        uid = str(j["data"]["uid"])
        _PW_STASH[uid] = password
        return uid
    raise Exception(f"guest_register failed: {j}")

def guest_token(tag, uid, device_id):
    pw = _PW_STASH.get(str(uid))
    if not pw:
        raise Exception("missing password — call guest_register first")
    body = json.dumps({
        "client_id": 100067, "client_secret": HKEY, "client_type": 2,
        "password": pw, "response_type": "token", "uid": int(uid),
    }, separators=(',', ':'))
    headers = {
        "User-Agent": MSDK_UA, "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "Host": "100067.connect.garena.com", "Connection": "Keep-Alive",
    }
    r = requests.post("https://100067.connect.garena.com/api/v2/oauth/guest/token:grant",
                      headers=headers, data=body, verify=False, timeout=20)
    j = r.json()
    if "data" in j and "access_token" in j["data"]:
        d = j["data"]
        return {"access_token": d["access_token"],
                "open_id":      d.get("open_id", ""),
                "platform":     d.get("platform", 4),
                "password":     pw}
    raise Exception(f"guest_token failed: {j}")

# ---- nickname ----
def generate_nickname(tag, open_id, cfg):
    rand = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=5))
    return f"GLORY{rand}"

# ---- pre-login (404 expected for new guest) ----
def pre_login(access_token, open_id, cfg):
    try:
        fields = {
            3:  str(int(time.time())),
            4:  "free fire",
            5:  1,
            7:  CLIENT_VERSION,
            22: open_id,
            23: "4",
            26: "BD",
            29: access_token,
            30: 1,
        }
        payload = _aes_encrypt(_proto(fields))
        headers = {
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-GA": "v1 1",
            "ReleaseVersion": RELEASE_VERSION,
            "X-Unity-Version": UNITY_VERSION,
            "Host": BD_LOGIN_HOST,
            "Connection": "Keep-Alive",
            "X-Ga-Sv": str(int(time.time())),
        }
        r = requests.post(BD_MAJOR_LOGIN, data=payload, headers=headers,
                          verify=False, timeout=20)
        return r.status_code in (200, 404)
    except Exception:
        return False

# ---- MajorRegister ----
FIELD22_HEX = ("47475245010101008202000048d0c6912766f3f72cedb7201cf7a7098d74888b9eb4070aec58e1cd29f26559fb3b8d32cc302d17c00fe629c20b94bece7b75867df5d2c63ad694fe754b06ca5f200fcc316532ee2d705c69d64e873a976d73f1bada85dedb1271bfd90f13e6eb1f607b197ea5741550829c40b5b9ab59f305fd460c462ac2ba9a50561b453053303105b3329e6aef4bf468da4ae276023c26fa39932d0ec40d874a849550e72f67b2f1e0974f835df6a8b5f3cd886483abd0da7cbccc6cd4df72aa5b104e63ea2bfeaf7b08d5176d2a9b128b8630468f625392397e2e43f63969e842f6e2c001c6da1cab2660eacaf8fdbc20520e1316a538406c480f3eefae89171f542b6aa5a8da797673764b0b05ac26a31511759cbdad6826ab621d208e0cf5282a76eb8453f8f768fd8d52dd408d64c0063149605de6af9b34bdf22202ea8d132cd797bbfb6ac72455000c493b18085957df0144f73b36b1aec77f8f5ca3c838d1c2b7e065db59df08b0e8b87dc6769a12ed8ed729c5a3c58468afc6f0c52604a3448b3dbca6a587ccff08bbdcd22e767169949942742142f52f837bfe97f49c801cad0b2d3fd22101188bd5e1dafeeabc4259abe0c7f2b96c5ded89eac5843e7cb95177755b6cf63edd6abaccf03fadcb7084988b2c28d7f3574da8775f6a2de3a429513837ad8319fefa6eb9bfaa1a1a8b06f9d58778c953ab1fc38b4569879416e65625d15ce233cbfffb2cbd56aeb16e07e05da7a52bff20f1d4e11643a328b28105ab74256507f9fccab3bfd0575b4b6fb0fdbeb448c9a1e4e780a4dfdabb2b487cd83f42764816d9a6f3e313349b95ce6fb5ca6dbb60d2f5c3b5157da94c84e2b7ce0e47e5dcbf4d7c146089b104979a5627e4f70a0a8d51a9ce358761119e0eb5ec3d2d7fea4f87227f9dfeaeb3a4ccd2b4cd38caa754c827d45ff0d00d520db11a49fdb6f0b4010203")

KEYSTREAM = [0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,
             0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30]

def major_register(tag, open_id, access_token, nickname, cfg):
    encoded = "".join(chr(ord(c) ^ KEYSTREAM[i % len(KEYSTREAM)])
                      for i, c in enumerate(open_id))
    fields = {
        1:  nickname,
        2:  access_token,
        3:  open_id,
        5:  102000007,
        6:  4,
        7:  1,
        8:  4,
        13: 1,
        14: encoded.encode('latin1'),
        15: LANG,
        16: 1,
        20: CLIENT_VERSION,
        21: 1,
        22: bytes.fromhex(FIELD22_HEX),
    }
    proto = _proto(fields)
    payload = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(proto, 16))
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*",
        "X-GA-SV": str(int(time.time())),
        "Authorization": "Bearer",
        "X-GA": "v1 1",
        "ReleaseVersion": RELEASE_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": UNITY_VERSION,
        "Host": BD_LOGIN_HOST,
        "Connection": "Keep-Alive",
    }
    r = requests.post(f"https://{BD_LOGIN_HOST}/MajorRegister",
                      data=payload, headers=headers, verify=False, timeout=20)
    if r.status_code != 200:
        raise Exception(f"MajorRegister HTTP {r.status_code}: {r.content[:120]!r}")
    aid = _first_varint(r.content, 3)
    if not aid:
        # soft reject
        try:
            txt = r.content.decode("utf-8", "ignore")
        except Exception:
            txt = r.content.hex()[:120]
        raise Exception(f"MajorRegister soft-reject: {txt[:120]}")
    return str(aid)

# ---- file helpers ----
def _load_existing():
    if not os.path.exists(JSON_FILE):
        return []
    try:
        with open(JSON_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def save_account_data(acc):
    # 1. Save to accounts.json (Only UID and Pass)
    existing_json = _load_existing()
    
    # Check if already exists to prevent duplicates
    if not any(a.get("uid") == acc["uid"] for a in existing_json):
        existing_json.append({"uid": acc["uid"], "pass": acc["pass"]})
        tmp_json = JSON_FILE + ".tmp"
        with open(tmp_json, "w", encoding="utf-8") as f:
            json.dump(existing_json, f, indent=2, ensure_ascii=False)
        os.replace(tmp_json, JSON_FILE)

    # 2. Save to accounts.txt (Full Details)
    with open(TXT_FILE, "a", encoding="utf-8") as f:
        f.write("======================================\n")
        f.write(f"Name       : {acc['name']}\n")
        f.write(f"UID        : {acc['uid']}\n")
        f.write(f"Password   : {acc['pass']}\n")
        f.write(f"Account ID : {acc['account_id']}\n")
        f.write(f"Open ID    : {acc['open_id']}\n")
        f.write(f"Token      : {acc['access_token']}\n")
        f.write(f"Platform   : {acc['platform']}\n")
        f.write(f"Region     : {acc['region']}\n")
        f.write(f"Created At : {acc['created_at']}\n")
        f.write("======================================\n\n")

# ---- one account ----
async def generate_one(cfg, tag):
    device_id = "02-" + str(uuid.uuid4())

    uid      = await asyncio.to_thread(guest_register, tag, device_id)
    tokens   = await asyncio.to_thread(guest_token, tag, uid, device_id)
    open_id  = tokens["open_id"]
    access_token = tokens["access_token"]
    platform = int(tokens.get("platform", 4) or 4)
    password = tokens.get("password", "")

    nickname = await asyncio.to_thread(generate_nickname, tag, open_id, cfg)
    await asyncio.to_thread(pre_login, access_token, open_id, cfg)
    account_id = await asyncio.to_thread(major_register, tag, open_id,
                                         access_token, nickname, cfg)

    return {
        "uid":          uid,
        "pass":         password,
        "account_id":   account_id,
        "name":         nickname,
        "open_id":      open_id,
        "access_token": access_token,
        "platform":     platform,
        "region":       REGION,
        "created_at":   datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

# ---- main ----
async def main():
    os.system('cls' if os.name == 'nt' else 'clear')
    print_banner()
    
    cfg = dict(HARDCODED_CONFIG)

    existing = _load_existing()
    print(f"[*] {JSON_FILE} currently has {len(existing)} account(s)")

    try:
        raw = input("[?] How many fresh BD accounts to generate? ").strip()
        count = int(raw)
        if count <= 0:
            print("[!] must be positive")
            return
    except (ValueError, EOFError, KeyboardInterrupt):
        print("\n[!] cancelled")
        return

    print(f"[*] generating {count} BD account(s)…\n")
    ok_count = 0
    
    for i in range(count):
        tag = f"[G{i+1:02d}]"
        try:
            acc = await generate_one(cfg, tag)
            
            # Save using the new separated format
            save_account_data(acc)
            
            ok_count += 1
            print(f"{tag} ✔ uid={acc['uid']}  id={acc['account_id']}  name={acc['name']}")
        except Exception as e:
            print(f"{tag} ✘ failed: {e}")
        await asyncio.sleep(0.6)

    print()
    print(f"[+] done: {ok_count}/{count} new BD account(s) created")
    print(f"[+] total in {JSON_FILE}: {len(_load_existing())}")
    print(f"[+] Full details saved in {TXT_FILE}")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\ninterrupted")