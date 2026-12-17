import os, secrets
E=os.getenv
# Ohne SECRET_KEY werden Logins bei jedem Neustart ungültig
SECRET = E("SECRET_KEY") or secrets.token_hex(32)
TOKEN_TTL = 24*3600
USERS = "sanad_users"
CF_ACCOUNT, CF_TOKEN = E("CF_ACCOUNT_ID",""), E("CF_API_TOKEN","")
GROQ_KEY = E("GROQ_API_KEY","")
QDRANT_URL, QDRANT_KEY = E("QDRANT_URL",""), E("QDRANT_API_KEY","")
RESEND_KEY, NOTIFY_EMAIL = E("RESEND_API_KEY",""), E("NOTIFY_EMAIL","")
COLLECTION = "sanad"
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]  # Reihenfolge = Fallback
MAX_FILES, MAX_BYTES, MAX_PAGES = 5, 10*1024*1024, 100
TTL = 15*60
