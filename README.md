# Sanad – RAG-Demo
*Sanad* (arabisch سند) bedeutet „Unterstützung“.

Eine Demo für Retrieval-Augmented Generation (RAG): PDFs hochladen und mit Quellenangaben befragen.
Das Sprachmodell ist angewiesen, nur aus den gefundenen Textstellen der hochgeladenen Dokumente zu antworten.

FastAPI, Qdrant (Hybrid-Suche), bge-m3 + Reranker (Cloudflare), gpt-oss (Groq), Render.

## Lokal starten
1. Konten und Schlüssel anlegen: Groq, Cloudflare (Workers AI Token + Account-ID), Qdrant Cloud (Free Cluster).
2. `cp .env.example .env` und ausfüllen.
3. `pip install -r requirements.txt`
4. `set -a; source .env; set +a; uvicorn app.main:app --reload` und http://localhost:8000 öffnen.
