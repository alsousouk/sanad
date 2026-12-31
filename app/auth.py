"""Passwort-Hashing (scrypt) und signierte Tokens (HMAC), ohne Zusatzpakete."""
import hashlib, hmac, os, time
from . import config as c

def hash_pw(pw):
    salt = os.urandom(16)
    return salt.hex() + "$" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def check_pw(pw, stored):
    """Check Password"""
    salt, h = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), h)

def _sign(data):
    return hmac.new(c.SECRET.encode(), data.encode(), hashlib.sha256).hexdigest()

def make_token(uid):
    data = f"{uid}.{int(time.time()) + c.TOKEN_TTL}"
    return f"{data}.{_sign(data)}"

def read_token(token):
    """Liefert die User-ID oder None."""
    try:
        uid, exp, sig = token.split(".")
    except ValueError:
        return None
    if not hmac.compare_digest(sig, _sign(f"{uid}.{exp}")) or int(exp) < time.time():
        return None
    return uid

