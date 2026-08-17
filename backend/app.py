from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from livekit.protocol.sip import SIPOutboundConfig
from pydantic import BaseModel, Field

from db import (
    get_due_leads,
    get_lead,
    insert_lead,
    mark_call_failed,
    mark_call_started,
)


load_dotenv()

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("realestate-api")


LIVEKIT_AGENT_NAME = os.getenv(
    "LIVEKIT_AGENT_NAME",
    "realestate-outbound-agent",
)


LIVEKIT_OUTBOUND_TRUNK_ID = os.getenv(
    "LIVEKIT_OUTBOUND_TRUNK_ID",
    "",
).strip()


CALL_DELAY_MINUTES = int(
    os.getenv(
        "CALL_DELAY_MINUTES",
        "2",
    )
)


SCHEDULER_INTERVAL_SECONDS = int(
    os.getenv(
        "SCHEDULER_INTERVAL_SECONDS",
        "15",
    )
)


VOBIZ_SIP_DOMAIN = os.getenv(
    "VOBIZ_SIP_DOMAIN",
    "",
).strip()


VOBIZ_SIP_USERNAME = os.getenv(
    "VOBIZ_SIP_USERNAME",
    "",
).strip()


VOBIZ_SIP_PASSWORD = os.getenv(
    "VOBIZ_SIP_PASSWORD",
    "",
).strip()


VOBIZ_FROM_NUMBER = os.getenv(
    "VOBIZ_FROM_NUMBER",
    "",
).strip()


VOBIZ_DESTINATION_COUNTRY = os.getenv(
    "VOBIZ_DESTINATION_COUNTRY",
    "IN",
).strip().upper()


scheduler = AsyncIOScheduler()


class LeadIn(BaseModel):

    name: str = Field(
        min_length=2,
        max_length=150,
    )

    phone: str = Field(
        min_length=7,
        max_length=30,
    )

    email: str | None = Field(
        default=None,
        max_length=255,
    )

    property_name: str = Field(
        min_length=2,
        max_length=255,
    )

    city: str | None = Field(
        default=None,
        max_length=120,
    )

    budget: str | None = Field(
        default=None,
        max_length=120,
    )

    preferred_visit_date: date | None = None

    preferred_visit_time: str | None = Field(
        default=None,
        max_length=50,
    )

    notes: str | None = Field(
        default=None,
        max_length=4000,
    )


def build_call_request(
    room_name: str,
    lead: dict,
) -> api.CreateSIPParticipantRequest:

    base = dict(
        sip_call_to=lead["phone"],
        room_name=room_name,
        participant_identity=f"lead-{lead['id']}",
        participant_name=lead["name"],
        wait_until_answered=False,
    )

    # ========================================================
    # MODE 1
    # Stored LiveKit outbound trunk
    # ========================================================

    if LIVEKIT_OUTBOUND_TRUNK_ID:

        return api.CreateSIPParticipantRequest(
            sip_trunk_id=LIVEKIT_OUTBOUND_TRUNK_ID,
            **base,
        )

    # ========================================================
    # MODE 2
    # Inline Vobiz SIP configuration
    # ========================================================

    missing = [
        name
        for name, value in {
            "VOBIZ_SIP_DOMAIN": VOBIZ_SIP_DOMAIN,
            "VOBIZ_SIP_USERNAME": VOBIZ_SIP_USERNAME,
            "VOBIZ_SIP_PASSWORD": VOBIZ_SIP_PASSWORD,
            "VOBIZ_FROM_NUMBER": VOBIZ_FROM_NUMBER,
        }.items()
        if not value
    ]

    if missing:

        raise RuntimeError(
            "LIVEKIT_OUTBOUND_TRUNK_ID is empty and "
            "inline Vobiz configuration is incomplete. "
            f"Missing: {', '.join(missing)}"
        )

    trunk = SIPOutboundConfig(
        hostname=VOBIZ_SIP_DOMAIN,
        destination_country=VOBIZ_DESTINATION_COUNTRY,
        auth_username=VOBIZ_SIP_USERNAME,
        auth_password=VOBIZ_SIP_PASSWORD,
    )

    return api.CreateSIPParticipantRequest(
        trunk=trunk,
        sip_number=VOBIZ_FROM_NUMBER,
        **base,
    )


async def place_call(
    lead: dict,
) -> None:

    lead_id = int(
        lead["id"]
    )

    room_name = (
        f"realestate-lead-"
        f"{lead_id}-"
        f"{uuid.uuid4().hex[:10]}"
    )

    metadata = json.dumps(
        {
            "lead_id": lead_id,
            "name": lead["name"],
            "phone": lead["phone"],
            "email": lead.get("email"),
            "property_name": lead["property_name"],
            "city": lead.get("city"),
            "budget": lead.get("budget"),

            "preferred_visit_date": (
                str(
                    lead["preferred_visit_date"]
                )
                if lead.get(
                    "preferred_visit_date"
                )
                else None
            ),

            "preferred_visit_time":
                lead.get(
                    "preferred_visit_time"
                ),

            "notes":
                lead.get(
                    "notes"
                ),
        }
    )

    try:

        async with api.LiveKitAPI() as lkapi:

            # ---------------------------------------------
            # Dispatch the voice agent
            # ---------------------------------------------

            await lkapi.agent_dispatch.create_dispatch(
                api.CreateAgentDispatchRequest(
                    agent_name=LIVEKIT_AGENT_NAME,
                    room=room_name,
                    metadata=metadata,
                )
            )

            # ---------------------------------------------
            # Build SIP call
            # ---------------------------------------------

            request = build_call_request(
                room_name,
                lead,
            )

            # ---------------------------------------------
            # Dial customer
            # ---------------------------------------------

            participant = (
                await lkapi.sip.create_sip_participant(
                    request
                )
            )

        mark_call_started(
            lead_id,
            room_name,
        )

        logger.info(
            "Outbound call requested "
            "lead=%s room=%s participant=%s provider_trunk=%s",

            lead_id,

            room_name,

            getattr(
                participant,
                "participant_identity",
                None,
            ),

            os.getenv(
                "VOBIZ_TRUNK_ID",
                "not-set",
            ),
        )

    except Exception as exc:

        logger.exception(
            "Call failed for lead=%s",
            lead_id,
        )

        mark_call_failed(
            lead_id,
            repr(exc),
        )


async def poll_due_leads() -> None:

    leads = await asyncio.to_thread(
        get_due_leads,
        CALL_DELAY_MINUTES,
        20,
    )

    for lead in leads:

        await place_call(
            lead
        )


@asynccontextmanager
async def lifespan(
    _: FastAPI,
):

    scheduler.add_job(
        poll_due_leads,

        "interval",

        seconds=SCHEDULER_INTERVAL_SECONDS,

        id="lead-call-poller",

        replace_existing=True,

        max_instances=1,

        coalesce=True,
    )

    scheduler.start()

    logger.info(
        "Scheduler started. "
        "delay=%sm interval=%ss",
        CALL_DELAY_MINUTES,
        SCHEDULER_INTERVAL_SECONDS,
    )

    yield

    scheduler.shutdown(
        wait=False
    )


app = FastAPI(
    title="Real Estate AI Voice Agent API",
    lifespan=lifespan,
)


origins = [
    value.strip()
    for value in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:8081",
    ).split(",")
    if value.strip()
]


app.add_middleware(
    CORSMiddleware,

    allow_origins=origins,

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:

    return {
        "status": "ok"
    }


@app.post("/api/leads")
def create_lead(
    payload: LeadIn,
):

    lead_id = insert_lead(
        payload.model_dump()
    )

    return {
        "id": lead_id,

        "status": "received",

        "message":
            "Thank you. "
            "A property advisor will call you shortly.",
    }


@app.get("/api/leads/{lead_id}")
def read_lead(
    lead_id: int,
):

    lead = get_lead(
        lead_id
    )

    if not lead:

        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    return lead


@app.post("/api/leads/{lead_id}/trigger-call")
async def trigger_call(
    lead_id: int,
):

    lead = get_lead(
        lead_id
    )

    if not lead:

        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    if lead["call_status"] not in {
        "pending",
        "failed",
    }:

        raise HTTPException(
            status_code=409,
            detail=(
                "Lead is already in status "
                f"{lead['call_status']}"
            ),
        )

    await place_call(
        lead
    )

    return {
        "lead_id": lead_id,
        "status": "call_requested",
    }