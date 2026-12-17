import os
E=os.getenv
CF_ACCOUNT, CF_TOKEN = E("CF_ACCOUNT_ID",""), E("CF_API_TOKEN","")
GROQ_KEY = E("GROQ_API_KEY","")
QDRANT_URL, QDRANT_KEY = E("QDRANT_URL",""), E("QDRANT_API_KEY","")
COLLECTION = "sanad"
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]  # Reihenfolge = Fallback
MAX_FILES, MAX_BYTES, MAX_PAGES = 5, 10*1024*1024, 100
TTL = 3600
