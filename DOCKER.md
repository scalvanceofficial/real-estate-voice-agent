# Docker local test

## 1. Configure secrets

Copy `backend/.env.example` to `backend/.env` and fill in your LiveKit and Gemini values.

Do not commit `backend/.env`.

## 2. Start everything

From the `realestate_voice_agent` directory:

```powershell
docker compose up --build
```

The containers are:

- `realestate-postgres` — PostgreSQL
- `realestate-api` — FastAPI API + 2-minute lead poller
- `realestate-voice-agent` — LiveKit agent worker
- `realestate-frontend` — static website via Nginx

## 3. Open the website

Open:

`http://localhost:8080`

The form submits to the FastAPI service on `http://localhost:8000`.

## 4. Check health

Open:

`http://localhost:8000/health`

Expected:

```json
{"status":"ok"}
```

## 5. Test the complete flow

Submit a real phone number on the website. The API inserts the lead into PostgreSQL.

The API poller checks every 15 seconds and only calls leads that are at least 2 minutes old. Once due, it creates the LiveKit room/dispatch and requests the outbound SIP call.

For immediate testing, use the lead ID returned by the form:

```powershell
curl.exe -X POST http://localhost:8000/api/leads/1/trigger-call
```

## 6. View logs

```powershell
docker compose logs -f api
```

```powershell
docker compose logs -f voice-agent
```

```powershell
docker compose logs -f postgres
```

## 7. Stop

```powershell
docker compose down
```

To also delete the PostgreSQL data volume:

```powershell
docker compose down -v
```
