from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from dotenv import load_dotenv

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
    room_io,
)

from livekit.plugins import google

from db import (
    get_property_by_name,
    mark_call_completed,
    save_appointment,
)


# ============================================================
# ENVIRONMENT
# ============================================================

load_dotenv()


# ============================================================
# GEMINI API KEY
# ============================================================

# LiveKit Google plugin uses GOOGLE_API_KEY.
# Copy GEMINI_API_KEY into GOOGLE_API_KEY only when
# GOOGLE_API_KEY is not already configured.

if (
    not os.getenv("GOOGLE_API_KEY")
    and os.getenv("GEMINI_API_KEY")
):
    os.environ["GOOGLE_API_KEY"] = os.environ[
        "GEMINI_API_KEY"
    ]


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
)

logger = logging.getLogger(
    "realestate-agent"
)


# ============================================================
# CONFIGURATION
# ============================================================

COMPANY = os.getenv(
    "REAL_ESTATE_COMPANY",
    "UrbanNest",
)

SALES_AGENT = os.getenv(
    "SALES_AGENT_NAME",
    "Priya",
)

AGENT_NAME = os.getenv(
    "LIVEKIT_AGENT_NAME",
    "realestate-outbound-agent",
)

GEMINI_MODEL = os.getenv(
    "GEMINI_REALTIME_MODEL",
    "gemini-3.1-flash-live-preview",
)

GEMINI_VOICE = os.getenv(
    "GEMINI_VOICE",
    "Puck",
)


# ============================================================
# REAL ESTATE AGENT
# ============================================================

class RealEstateAgent(Agent):

    def __init__(
        self,
        lead: dict[str, Any],
        property_info: dict[str, Any] | None,
    ) -> None:

        self.lead = lead

        self.property_info = (
            property_info or {}
        )

        property_name = (
            self.property_info.get("name")
            or lead.get("property_name")
            or "the property"
        )

        instructions = f"""
You are {SALES_AGENT}, an AI-assisted professional
real-estate consultant from {COMPANY}.

You are making an outbound phone call to a customer
who submitted a property enquiry through the website.

============================================================
CUSTOMER INFORMATION
============================================================

Customer name:
{lead.get("name")}

Phone:
{lead.get("phone")}

Email:
{lead.get("email") or "Not provided"}

City:
{lead.get("city") or "Not provided"}

Budget:
{lead.get("budget") or "Not provided"}

Property:
{property_name}

Preferred visit date:
{lead.get("preferred_visit_date") or "Not provided"}

Preferred visit time:
{lead.get("preferred_visit_time") or "Not provided"}

Notes:
{lead.get("notes") or "None"}


============================================================
PROPERTY INFORMATION
============================================================

Property name:
{self.property_info.get("name") or property_name}

City:
{self.property_info.get("city") or lead.get("city") or "Not provided"}

Configuration:
{self.property_info.get("configuration") or "Not provided"}

Starting price:
{self.property_info.get("starting_price") or "Not provided"}

Summary:
{self.property_info.get("summary") or "Not provided"}

Amenities:
{self.property_info.get("amenities") or "Not provided"}

Possession:
{self.property_info.get("possession") or "Not provided"}

Address:
{self.property_info.get("address") or "Not provided"}


============================================================
CONVERSATION RULES
============================================================

1. You are an AI-assisted property consultant.
2. Never pretend to be a human.
3. Speak naturally and conversationally.
4. Keep responses short, normally one or two sentences.
5. Greet the customer by their first name.
6. Introduce yourself and {COMPANY}.
7. Explain that the call is about their recent
   property enquiry.
8. Ask if this is a good time to talk.
9. Ask about the customer's property requirements.
10. Understand budget, configuration and timeline.
11. Answer property questions using ONLY the
    supplied property information.
12. Never invent:
    - pricing
    - discounts
    - availability
    - amenities
    - possession dates
    - legal claims
    - loan terms
    - guarantees
13. If information is unavailable, say that a
    human property advisor can confirm it.
14. Offer a site visit.
15. Only schedule a visit when the customer
    explicitly agrees.
16. Ask for preferred visit date and time.
17. Use the schedule_visit tool to save the appointment.
18. Confirm the appointment after successful booking.
19. Never pressure the customer.
20. If the customer asks not to be contacted again,
    politely acknowledge and end the call.
"""

        # IMPORTANT:
        #
        # DO NOT PASS tools=[self.schedule_visit] HERE.
        #
        # @function_tool already registers schedule_visit.
        #
        # Passing it again causes:
        #
        # ValueError:
        # duplicate function name: schedule_visit
        #
        super().__init__(
            instructions=instructions,
        )


    # ========================================================
    # APPOINTMENT TOOL
    # ========================================================

    @function_tool
    async def schedule_visit(
        self,
        context: RunContext,
        visit_date: str,
        visit_time: str,
        notes: str = "",
    ) -> str:
        """
        Schedule a property site visit.

        visit_date:
            YYYY-MM-DD

        visit_time:
            Example: 4:00 PM

        notes:
            Optional appointment notes.
        """

        lead_id = self.lead.get(
            "lead_id"
        )

        if not lead_id:

            logger.error(
                "schedule_visit called without lead_id"
            )

            return (
                "I could not identify the customer "
                "lead for this appointment."
            )

        logger.info(
            "Scheduling visit: "
            "lead=%s date=%s time=%s",
            lead_id,
            visit_date,
            visit_time,
        )

        try:

            appointment_id = (
                await asyncio.to_thread(
                    save_appointment,
                    int(lead_id),
                    visit_date,
                    visit_time,
                    notes,
                )
            )

        except Exception:

            logger.exception(
                "Failed to save appointment"
            )

            return (
                "I was unable to save the appointment "
                "right now. Please tell me your "
                "preferred date and time again."
            )

        logger.info(
            "Appointment created successfully: "
            "appointment_id=%s",
            appointment_id,
        )

        return (
            f"Appointment {appointment_id} has been "
            f"scheduled for {visit_date} at {visit_time}."
        )


# ============================================================
# LIVEKIT SERVER
# ============================================================

server = AgentServer()


# ============================================================
# AGENT ENTRYPOINT
# ============================================================

@server.rtc_session(
    agent_name=AGENT_NAME
)
async def entrypoint(
    ctx: JobContext,
) -> None:

    logger.info(
        "=================================================="
    )

    logger.info(
        "REAL ESTATE VOICE AGENT JOB STARTED"
    )

    logger.info(
        "Room: %s",
        ctx.room.name,
    )

    logger.info(
        "=================================================="
    )


    # ========================================================
    # READ JOB METADATA
    # ========================================================

    try:

        metadata = json.loads(
            ctx.job.metadata or "{}"
        )

    except Exception:

        logger.exception(
            "Failed to parse LiveKit job metadata"
        )

        return


    logger.info(
        "Lead metadata: %s",
        metadata,
    )


    lead_id = metadata.get(
        "lead_id"
    )

    customer_name = metadata.get(
        "name",
        "there",
    )

    property_name = metadata.get(
        "property_name",
        "the property",
    )


    # ========================================================
    # CONNECT TO LIVEKIT
    # ========================================================

    logger.info(
        "Connecting agent to LiveKit room..."
    )

    try:

        await ctx.connect()

    except Exception:

        logger.exception(
            "Failed to connect agent to LiveKit"
        )

        return


    logger.info(
        "Agent connected to LiveKit room"
    )


    # ========================================================
    # WAIT FOR CUSTOMER SIP PARTICIPANT
    # ========================================================

    sip_identity = (
        f"lead-{lead_id}"
        if lead_id is not None
        else None
    )


    logger.info(
        "Waiting for SIP participant: %s",
        sip_identity,
    )


    try:

        if sip_identity:

            participant = (
                await ctx.wait_for_participant(
                    identity=sip_identity
                )
            )

        else:

            participant = (
                await ctx.wait_for_participant()
            )

    except Exception:

        logger.exception(
            "Failed while waiting for SIP participant"
        )

        return


    logger.info(
        "SIP participant connected: "
        "identity=%s kind=%s",
        participant.identity,
        participant.kind,
    )


    # ========================================================
    # LOAD PROPERTY INFORMATION
    # ========================================================

    property_info = None


    if property_name:

        logger.info(
            "Loading property: %s",
            property_name,
        )

        try:

            property_info = (
                await asyncio.to_thread(
                    get_property_by_name,
                    property_name,
                )
            )

            if property_info:

                logger.info(
                    "Property loaded: %s",
                    property_info.get("name"),
                )

            else:

                logger.warning(
                    "Property not found: %s",
                    property_name,
                )

        except Exception:

            logger.exception(
                "Property lookup failed"
            )


    # ========================================================
    # CREATE GEMINI REALTIME MODEL
    # ========================================================

    logger.info(
        "Creating Gemini realtime model..."
    )

    try:

        realtime_model = (
            google.realtime.RealtimeModel(
                model=GEMINI_MODEL,
                voice=GEMINI_VOICE,
                temperature=0.6,
                instructions=(
                    "You are on a real telephone call. "
                    "Speak clearly, naturally and briefly. "
                    "Avoid long monologues. "
                    "Respond conversationally."
                ),
            )
        )

    except Exception:

        logger.exception(
            "Failed to initialize Gemini realtime model"
        )

        return


    # ========================================================
    # CREATE AGENT SESSION
    # ========================================================

    session = AgentSession(
        llm=realtime_model
    )


    # ========================================================
    # START AGENT SESSION
    #
    # IMPORTANT:
    #
    # DO NOT USE:
    #
    # participant=participant
    #
    # Use:
    #
    # room_options=room_io.RoomOptions(
    #     participant_identity=participant.identity
    # )
    # ========================================================

    logger.info(
        "Starting AgentSession..."
    )


    try:

        await session.start(

            agent=RealEstateAgent(
                metadata,
                property_info,
            ),

            room=ctx.room,

            room_options=room_io.RoomOptions(

                participant_identity=
                    participant.identity,

                close_on_disconnect=True,

                delete_room_on_close=True,
            ),
        )

    except Exception:

        logger.exception(
            "AgentSession failed to start"
        )

        return


    logger.info(
        "=================================================="
    )

    logger.info(
        "AgentSession started successfully"
    )

    logger.info(
        "Linked participant: %s",
        participant.identity,
    )

    logger.info(
        "=================================================="
    )


    # ========================================================
    # INITIAL GREETING
    # ========================================================

    logger.info(
        "Generating initial greeting..."
    )

    try:

        await session.generate_reply(
            instructions=(
                f"Start the phone conversation now. "
                f"Speak naturally and briefly. "
                f"Say: Hello {customer_name}, "
                f"this is {SALES_AGENT} from {COMPANY}. "
                f"You recently enquired about "
                f"{property_name}. "
                f"Is this a good time to speak?"
            )
        )

        logger.info(
            "Initial greeting requested successfully"
        )

    except Exception:

        logger.exception(
            "Failed to generate initial greeting"
        )


    # ========================================================
    # SHUTDOWN CALLBACK
    # ========================================================

    async def shutdown_callback() -> None:

        logger.info(
            "Voice session shutting down"
        )

        if lead_id:

            try:

                await asyncio.to_thread(
                    mark_call_completed,
                    int(lead_id),
                )

                logger.info(
                    "Lead %s marked as completed",
                    lead_id,
                )

            except Exception:

                logger.exception(
                    "Failed to mark lead completed"
                )


    ctx.add_shutdown_callback(
        shutdown_callback
    )


# ============================================================
# START AGENT
# ============================================================

if __name__ == "__main__":

    cli.run_app(
        server
    )