# Testing checklist

1. Create PostgreSQL database and run `schema.sql`.
2. Set `.env`.
3. Start FastAPI: `uvicorn app:app --host 0.0.0.0 --port 8000 --reload`
4. Start the agent worker: `python agent.py dev`.
5. Serve frontend.
6. Submit the form with your own phone number.
7. Confirm the row appears in PostgreSQL with `call_status='pending'`.
8. Wait at least 2 minutes or call `/api/leads/{id}/trigger-call`.
9. Watch FastAPI logs for LiveKit dispatch/SIP creation.
10. Watch agent logs for the Gemini session.
11. Answer the call and request a site visit.
12. Confirm an `appointments` row is created.
