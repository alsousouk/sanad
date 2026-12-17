# Sanad
*Sanad* (arabisch سند) bedeutet „Unterstützung“.
PDFs hochladen und mit Quellenangaben befragen.
FastAPI, Qdrant (Hybrid-Suche), bge-m3 + Reranker (Cloudflare), gpt-oss (Groq), Render.

## Lokal starten
1. Konten und Schlüssel anlegen: Groq, Cloudflare (Workers AI Token + Account-ID), Qdrant Cloud (Free Cluster).
2. `cp .env.example .env` und ausfüllen.
3. `pip install -r requirements.txt`
4. `set -a; source .env; set +a; uvicorn app.main:app --reload` und http://localhost:8000 öffnen.

## Deployment
1. Repo zu GitHub pushen.
2. Render: New > Blueprint, Repo wählen, Schlüssel eintragen.
3. GitHub: Repository-Variable `APP_URL` setzen (für keepalive).

## Oberfläche auf Hugging Face (Static Space)
1. In `static/index.html` bei `BACKEND` die Render-Adresse eintragen.
2. Auf Hugging Face einen Space mit SDK "Static" anlegen.
3. `static/index.html`, `static/sample.pdf` und `space/README.md` über "Files > Upload" in den Space laden.
4. Bei Render `ALLOWED_ORIGIN` auf die direkte Space-Adresse setzen, z. B. `https://NAME-sanad.static.hf.space`.

## Tests und Evaluation
`python -m pytest`
`python -m eval.run static/sample.pdf eval/testset.jsonl`
Das Mini-Testset zeigt nur, dass die Messung funktioniert. Für belastbare Zahlen 40+ Fragen auf größeren PDFs.

## Noch offen
OCR, Fortschrittsanzeige, Tracing, Bewertung der Antwortqualität.
