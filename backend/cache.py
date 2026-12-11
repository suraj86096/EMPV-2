import json
from config import REDIS_URL

try:
    import redis
    client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=1)
    client.ping()
    available = True
except Exception:
    client = None
    available = False

def get_json(key):
    if not available: return None
    try:
        value=client.get(key)
        return json.loads(value) if value else None
    except Exception: return None

def set_json(key, value, ttl=300):
    if not available: return False
    try: client.setex(key,ttl,json.dumps(value)); return True
    except Exception: return False

def invalidate(*keys):
    if not available: return
    try: client.delete(*keys)
    except Exception: pass

def invalidate_prefix(prefix):
    if not available: return
    try:
        keys=list(client.scan_iter(match=f"emp:{prefix}*"))
        if keys: client.delete(*keys)
    except Exception: pass
