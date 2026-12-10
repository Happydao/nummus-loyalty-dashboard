"""Shared exact arithmetic, UTC dates and durable JSON primitives."""
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MINT = '9JK2U7aEkp3tWaFNuaJowWRgNys5DVaKGxWk73VT5ray'
ZEC_MINT = 'A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS'
ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'

def address_valid(s):
    if not isinstance(s, str) or not 32 <= len(s) <= 44 or any(c not in ALPHABET for c in s):
        return False
    n = 0
    for c in s:
        n = n * 58 + ALPHABET.index(c)
    return len(s) - len(s.lstrip('1')) + (n.bit_length() + 7) // 8 == 32

def dt(s):
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise ValueError('Timezone required')
    return d.astimezone(timezone.utc)

def iso(d=None):
    return (d or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')

def load(path, default=None):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else default

def dump(path, value):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    os.replace(tmp, p)

def number(v):
    d = Decimal(str(v))
    if not d.is_finite():
        raise ValueError('Non-finite number')
    return d

def decimal_string(v):
    return None if v is None else format(v, 'f')

def units(raw, decimals):
    with localcontext() as context:
        context.prec=max(60,len(str(raw))+decimals+4)
        return Decimal(int(raw)) / (Decimal(10) ** decimals)

def safe_text(v):
    s = str(v) if v is not None else ''
    return "'" + s if s.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else s

# Public DAO treasury address. The special rule must never apply to other wallets.
DAO_TREASURY_ADDRESS = 'EKjb5grMX19c3cAZa5LQjqksDpqqVLTGZrswh79WkPdD'
