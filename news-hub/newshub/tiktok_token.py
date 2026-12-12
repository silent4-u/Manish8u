"""The TikTok login, kept between runs without a computer.

TikTok hands out a refresh token at login and may replace it at each use. It
is stored in data/tiktok.enc, which GitHub's cache carries from run to run,
encrypted with a key made from TIKTOK_CLIENT_SECRET (a repository secret).
Anyone able to read the cache but not the secrets gets only ciphertext.

    python -m newshub tiktok-login            # prints the login link
    python -m newshub tiktok-login --code X   # stores the login (the "TikTok login" workflow runs this)
"""

import base64
import hashlib
import os
import urllib.parse

import requests

from . import DATA

PATH = DATA / "tiktok.enc"
SCOPES = "user.info.basic,video.publish,video.upload"


def _fernet():
    from cryptography.fernet import Fernet
    secret = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    if not secret:
        return None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"newsbell-tiktok:" + secret.encode()).digest()))


def load():
    """The stored refresh token, or None."""
    from cryptography.fernet import InvalidToken
    f = _fernet()
    if not f or not PATH.exists():
        return None
    try:
        return f.decrypt(PATH.read_bytes()).decode()
    except InvalidToken:                       # the client secret changed: log in again
        return None


def save(token):
    f = _fernet()
    if f and token:
        DATA.mkdir(parents=True, exist_ok=True)
        PATH.write_bytes(f.encrypt(token.encode()))


def login_link(cfg):
    key = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": key, "response_type": "code", "scope": SCOPES, "state": "newsbell",
        "redirect_uri": cfg["publish"]["tiktok"]["redirect_uri"]})


def login(cfg, code):
    """Swap the one-time code from the login page's address for a refresh token, and store it."""
    key = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    secret = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    if not key or not secret:
        raise SystemExit("Set the TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET repository secrets first.")
    code = urllib.parse.unquote(code.strip())
    if "code=" in code:                         # the whole address was pasted
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query).get("code", [""])[0]
    r = requests.post("https://open.tiktokapis.com/v2/oauth/token/", timeout=60, data={
        "client_key": key, "client_secret": secret, "code": code, "grant_type": "authorization_code",
        "redirect_uri": cfg["publish"]["tiktok"]["redirect_uri"]})
    tok = r.json()
    if "refresh_token" not in tok:
        # TikTok's error text, never a token
        raise SystemExit(f"TikTok refused the code: {tok.get('error')} {tok.get('error_description', '')}".strip())
    save(tok["refresh_token"])
    days = int(tok.get("refresh_expires_in", 0)) // 86400
    print(f"TikTok login saved (encrypted). It lasts about {days} days and renews itself when used.")
