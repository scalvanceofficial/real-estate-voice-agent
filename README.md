
## Docker quick start

```powershell
cd realestate_voice_agent
copy backend/.env.example backend/.env
# edit backend/.env with your real credentials
docker compose up --build
```

Open **http://localhost:8080**. The API is available at **http://localhost:8000** and PostgreSQL at **localhost:5432**.

See [DOCKER.md](DOCKER.md) for the full local testing flow.

# Real Estate AI Voice Agent — LiveKit + Vobiz + Gemini + PostgreSQL

End-to-end POC:

Website form -> FastAPI -> PostgreSQL -> 2-minute scheduler -> LiveKit agent dispatch + Vobiz SIP -> Gemini voice agent -> appointment saved in PostgreSQL.

## Requirements

- Python 3.11+
- PostgreSQL 14+
- A LiveKit Cloud project
- A LiveKit outbound SIP trunk configured for Vobiz (or use the inline Vobiz SIP configuration in the included code)
- A Vobiz outbound number/trunk that is permitted to place calls to the destination country
- Gemini API access

## Project

```text
realestate_voice_agent/
├── backend/
│   ├── app.py
│   ├── agent.py
│   ├── db.py
│   ├── requirements.txt
│   ├── schema.sql
│   ├── .env.example
│   └── .gitignore
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── styles.css
└── README.md
```

## 1. PostgreSQL

Create a database, for example:

```sql
CREATE DATABASE realestate;
```

Then run `backend/schema.sql` against that database.

## 2. Configure environment

Copy:

```text
backend/.env.example -> backend/.env
```

Fill in your real secrets.

Important: do not commit `.env`.

## 3. Install backend packages

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

## 4. Start the API + scheduler

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

The scheduler inside `app.py` checks every 15 seconds and places a call after a lead has been in `pending` for at least 2 minutes.

## 5. Start the LiveKit agent worker

In another terminal:

```bash
cd backend
python agent.py dev
```

The agent name defaults to `realestate-outbound-agent` and must match `LIVEKIT_AGENT_NAME`.

## 6. Open the website

Serve `frontend/` with any static server. For example:

```bash
cd frontend
python -m http.server 5500
```

Then open:

```text
http://localhost:5500
```

The frontend posts to `http://localhost:8000/api/leads` by default. Change `API_BASE_URL` in `frontend/app.js` for production.

## 7. What happens

1. Buyer submits the property inquiry form.
2. FastAPI validates and inserts the lead into PostgreSQL.
3. Scheduler waits until the lead is at least two minutes old.
4. Scheduler creates a unique LiveKit room.
5. Scheduler dispatches `realestate-outbound-agent` with lead/property metadata.
6. Scheduler creates a SIP participant using the configured LiveKit outbound trunk.
7. Vobiz calls the buyer.
8. When the call connects, Gemini handles the conversation.
9. The agent can use the `schedule_visit` function tool to store the appointment.
10. Lead status is updated in PostgreSQL.

## Test without waiting two minutes

Use the development endpoint:

```text
POST /api/leads/{lead_id}/trigger-call
```

Example:

```bash
curl -X POST http://localhost:8000/api/leads/1/trigger-call
```

## Production notes

- Put FastAPI behind HTTPS and configure CORS for only your website origin.
- Run `app.py` as one scheduler instance only, or move the scheduler into a dedicated worker/queue service.
- Add call outcome webhooks from LiveKit/Vobiz for robust retries and final call status.
- Add opt-out / do-not-call handling and comply with applicable telecom, privacy, recording, and automated-call requirements before contacting real customers.
