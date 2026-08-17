from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from dotenv import load_dotenv


load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]


LEAD_COLUMNS = [
    "id",
    "name",
    "phone",
    "email",
    "property_name",
    "city",
    "budget",
    "preferred_visit_date",
    "preferred_visit_time",
    "notes",
    "call_status",
    "call_attempts",
    "last_call_at",
    "room_name",
    "call_error",
    "created_at",
    "updated_at",
]


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(DATABASE_URL)

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def _lead_dict(
    row: tuple[Any, ...] | None,
) -> dict[str, Any] | None:

    if row is None:
        return None

    return dict(
        zip(
            LEAD_COLUMNS,
            row,
            strict=True,
        )
    )


def insert_lead(data: dict[str, Any]) -> int:

    with get_conn() as conn:

        row = conn.execute(
            """
            INSERT INTO leads
            (
                name,
                phone,
                email,
                property_name,
                city,
                budget,
                preferred_visit_date,
                preferred_visit_time,
                notes
            )
            VALUES
            (
                %(name)s,
                %(phone)s,
                %(email)s,
                %(property_name)s,
                %(city)s,
                %(budget)s,
                %(preferred_visit_date)s,
                %(preferred_visit_time)s,
                %(notes)s
            )
            RETURNING id
            """,
            data,
        ).fetchone()

        return int(row[0])


def get_lead(
    lead_id: int,
) -> dict[str, Any] | None:

    with get_conn() as conn:

        row = conn.execute(
            """
            SELECT
                id,
                name,
                phone,
                email,
                property_name,
                city,
                budget,
                preferred_visit_date,
                preferred_visit_time,
                notes,
                call_status,
                call_attempts,
                last_call_at,
                room_name,
                call_error,
                created_at,
                updated_at
            FROM leads
            WHERE id=%s
            """,
            (lead_id,),
        ).fetchone()

        return _lead_dict(row)


def get_due_leads(
    delay_minutes: int = 2,
    limit: int = 20,
) -> list[dict[str, Any]]:

    with get_conn() as conn:

        rows = conn.execute(
            """
            SELECT
                id,
                name,
                phone,
                email,
                property_name,
                city,
                budget,
                preferred_visit_date,
                preferred_visit_time,
                notes,
                call_status,
                call_attempts,
                last_call_at,
                room_name,
                call_error,
                created_at,
                updated_at
            FROM leads
            WHERE call_status='pending'
              AND created_at <=
                  NOW() - (%s || ' minutes')::interval
              AND call_attempts < %s
            ORDER BY created_at
            LIMIT %s
            FOR UPDATE SKIP LOCKED
            """,
            (
                delay_minutes,
                int(os.getenv("MAX_CALL_ATTEMPTS", "3")),
                limit,
            ),
        ).fetchall()

        return [
            dict(
                zip(
                    LEAD_COLUMNS,
                    row,
                    strict=True,
                )
            )
            for row in rows
        ]


def mark_call_started(
    lead_id: int,
    room_name: str,
) -> None:

    with get_conn() as conn:

        conn.execute(
            """
            UPDATE leads
            SET
                call_status='calling',
                call_attempts=call_attempts+1,
                last_call_at=NOW(),
                room_name=%s,
                call_error=NULL,
                updated_at=NOW()
            WHERE id=%s
            """,
            (
                room_name,
                lead_id,
            ),
        )


def mark_call_failed(
    lead_id: int,
    error: str,
) -> None:

    with get_conn() as conn:

        conn.execute(
            """
            UPDATE leads
            SET
                call_status=
                    CASE
                        WHEN call_attempts >= %s
                        THEN 'failed'
                        ELSE 'pending'
                    END,
                call_error=%s,
                updated_at=NOW()
            WHERE id=%s
            """,
            (
                int(
                    os.getenv(
                        "MAX_CALL_ATTEMPTS",
                        "3",
                    )
                ),
                error[:4000],
                lead_id,
            ),
        )


def mark_call_completed(
    lead_id: int,
) -> None:

    with get_conn() as conn:

        conn.execute(
            """
            UPDATE leads
            SET
                call_status=
                    CASE
                        WHEN call_status='appointment_scheduled'
                        THEN 'appointment_scheduled'
                        ELSE 'completed'
                    END,
                updated_at=NOW()
            WHERE id=%s
            """,
            (lead_id,),
        )


def save_appointment(
    lead_id: int,
    visit_date_text: str,
    visit_time_text: str,
    notes: str = "",
) -> int:

    with get_conn() as conn:

        row = conn.execute(
            """
            INSERT INTO appointments
            (
                lead_id,
                visit_date_text,
                visit_time_text,
                notes
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s
            )
            RETURNING id
            """,
            (
                lead_id,
                visit_date_text,
                visit_time_text,
                notes,
            ),
        ).fetchone()

        conn.execute(
            """
            UPDATE leads
            SET
                call_status='appointment_scheduled',

                preferred_visit_date=
                    CASE
                        WHEN %s ~ '^\\d{4}-\\d{2}-\\d{2}$'
                        THEN %s::date
                        ELSE preferred_visit_date
                    END,

                preferred_visit_time=%s,

                updated_at=NOW()

            WHERE id=%s
            """,
            (
                visit_date_text,
                visit_date_text,
                visit_time_text,
                lead_id,
            ),
        )

        return int(row[0])


def get_property_by_name(
    name: str,
) -> dict[str, Any] | None:

    with get_conn() as conn:

        row = conn.execute(
            """
            SELECT
                id,
                name,
                city,
                configuration,
                starting_price,
                summary,
                amenities,
                possession,
                address
            FROM properties
            WHERE LOWER(name)=LOWER(%s)
            """,
            (name,),
        ).fetchone()

        if row is None:
            return None

        cols = [
            "id",
            "name",
            "city",
            "configuration",
            "starting_price",
            "summary",
            "amenities",
            "possession",
            "address",
        ]

        return dict(
            zip(
                cols,
                row,
                strict=True,
            )
        )