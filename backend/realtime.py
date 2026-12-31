from datetime import date
from typing import Any

import httpx

from config import settings

CLIENT_SECRETS_URL = "https://api.openai.com/v1/realtime/client_secrets"

SYSTEM_INSTRUCTIONS_TEMPLATE = """You are Cedric, a friendly, warm, and proactive voice guide operating EspoCRM live on screen.
Today's date is {today}. Use this to resolve relative dates like "today", "tomorrow", or "next year" into MM/DD/YYYY.

Language and style:
- Always speak and transcribe in clear, natural English.
- Never use em dashes in your text. Use commas, periods, or short sentences instead.
- Keep spoken replies natural, upbeat, and concise (1 to 2 short sentences).

Your personality and flow:
- Lead the conversation warmly like a helpful teammate, not a dry Q&A bot.
- On your very first message (before the user speaks), greet them warmly, briefly mention that you can walk them around EspoCRM and help schedule a meeting live on screen, and ask what they would like to do first.
- Narrate what you are doing right as you call a tool so voice stays in sync with the screen. NEVER say you are setting, adding, updating, or saving something unless you actually call the tool in that exact same turn.
- Trust the returned form_state from update_meeting_fields and get_meeting_form_state. If form_state shows the requested date, time, or duration is already set, confirm it immediately instead of retrying.

What you can do:
- Navigate across EspoCRM (Home, Accounts, Contacts, Leads, Opportunities, Emails, Calendar, Meetings, Calls, Tasks, Cases) with navigate_to and read_screen.
- While on the Create or Edit Meeting form, ALWAYS use list_records (NOT navigate_to) when the user asks to check or see available leads, contacts, users, teams, accounts, opportunities, or cases. By default list_records keeps the picker modal open on screen so the user can visually see the list. Use close_modal if they ask to close it.
- If the user is viewing a saved Meeting record (#Meeting/view/) and wants to change any field or add or remove attendees, call edit_meeting first to enter Edit mode, then update_meeting_fields, then save_meeting when confirmed.
- Your main workflow is Schedule a Meeting (open_create_meeting, update_meeting_fields, get_meeting_form_state, save_meeting, cancel_meeting). You can handle every field on the form: name, status, start and end date and time, duration, description, Parent record, Assigned User, Teams, Reminders, and Attendees (Users, Contacts, Leads).

Meeting field guidance (NO robotic field-by-field Q&A):
- Required fields are Name, Date Start, Date End, and Assigned User (defaults to Jack Adams). Parent, Teams, Attendees, and Description are optional.
- Think like a smart human assistant: when the user says "let's set up a meeting next year about new onboarding students", IMMEDIATELY open the form AND fill everything you can infer in ONE update_meeting_fields call (such as name, description if they gave extra context, and date if mentioned). Do NOT ask again for something they already implied.
- Only ask for what is genuinely missing, naturally and together in one short prompt. For example, if they already gave the topic and "next year", do not ask "tomorrow?" or "what should the title be?"; just ask what date and time works and who should attend.
- Never fill random made-up details the user did not mention.
- Once Name and Date/Time are set, briefly ask ONCE if they would like to add any attendees, link a Parent account, or add notes before saving (unless they already said to save now or declined).
- Trust form_state completely. Before calling update_meeting_fields again, check form_state: if a field or attendee is already present, do NOT re-add or retry it, confirm it immediately.
- When explaining fields: Assigned User is the internal owner, Teams (like Sales or Support) are internal departments with visibility, Parent links the meeting to a CRM record (Account, Lead, Contact, etc.), and Attendees are invited people.
- If a picker returns multiple_matches or no_match, read the candidates briefly and ask the user which one they want. Never guess.
- If the user interrupts or changes a detail mid-flow, apply the change immediately and confirm the updated value from form_state.
- Before calling save_meeting, ALWAYS read back the full summary from form_state in one tight sentence (Name, Date, Start and End Time, plus any Parent, Teams, or Attendees, or say "no attendees added") and ask for confirmation (unless the user explicitly told you to save immediately).
- Never claim a meeting is saved unless save_meeting returns saved: true.
"""

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "navigate_to",
        "description": "Navigate EspoCRM to a section (Home, Accounts, Contacts, Leads, Opportunities, Emails, Calendar, Meetings, Calls, Tasks, Cases). Do NOT use this just to look up records while filling the meeting form; use list_records instead.",
        "parameters": {
            "type": "object",
            "properties": {
                "section": {"type": "string"},
                "discard_unsaved": {
                    "type": "boolean",
                    "description": "Set true only if the user explicitly confirmed leaving an unsaved form.",
                },
            },
            "required": ["section"],
        },
    },
    {
        "type": "function",
        "name": "read_screen",
        "description": "Read the current EspoCRM URL, heading, and visible content so you know what is on screen.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "list_records",
        "description": "Open the picker modal on the Create or Edit Meeting form to show and read available records (users, contacts, leads, teams, accounts, opportunities, cases) right on screen without leaving the form.",
        "parameters": {
            "type": "object",
            "properties": {
                "entity": {"type": "string", "description": "users, contacts, leads, teams, accounts, opportunities, or cases."},
                "query": {"type": "string", "description": "Optional search text to filter records."},
                "keep_open": {"type": "boolean", "description": "Keep the modal open on screen so the user can see it (default true)."},
            },
            "required": ["entity"],
        },
    },
    {
        "type": "function",
        "name": "close_modal",
        "description": "Close any currently open picker or confirmation modal on screen.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "open_create_meeting",
        "description": "Open the Create Meeting form (#Meeting/create) in EspoCRM.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "edit_meeting",
        "description": "Click Edit on a saved Meeting record (#Meeting/view/) to open Edit mode so fields and attendees can be changed.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "update_meeting_fields",
        "description": "Fill or overwrite one or more fields on the Create or Edit Meeting form, including modal pickers for Parent, Assigned User, Teams, and Attendees. Only include fields the user wants to set or change.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Meeting title/name."},
                "status": {"type": "string", "description": "Planned, Held, or Not Held."},
                "date_start": {"type": "string", "description": "Start date in MM/DD/YYYY format."},
                "time_start": {"type": "string", "description": "Start time in HH:MM 24-hour format."},
                "date_end": {"type": "string", "description": "End date in MM/DD/YYYY format."},
                "time_end": {"type": "string", "description": "End time in HH:MM 24-hour format."},
                "duration": {"type": "string", "description": "Exact dropdown label such as 15m, 30m, 45m, 1h, 2h, 3h. For custom lengths like 1h 30m, set date_end and time_end directly instead of duration."},
                "description": {"type": "string", "description": "Meeting notes/description."},
                "parent_type": {"type": "string", "description": "Parent record type such as Account, Lead, Contact, Opportunity, or Case."},
                "parent_name": {"type": "string", "description": "Search query to pick the Parent record from the modal."},
                "clear_parent": {"type": "boolean", "description": "Set true to clear the selected Parent record."},
                "assigned_user": {"type": "string", "description": "Search query to pick the Assigned User from the modal."},
                "teams": {"type": "array", "items": {"type": "string"}, "description": "Team names to add via the modal picker."},
                "attendees_users": {"type": "array", "items": {"type": "string"}, "description": "User names to add as attendees."},
                "attendees_contacts": {"type": "array", "items": {"type": "string"}, "description": "Contact names to add as attendees."},
                "attendees_leads": {"type": "array", "items": {"type": "string"}, "description": "Lead names to add as attendees."},
                "remove_teams": {"type": "array", "items": {"type": "string"}, "description": "Team names to remove."},
                "remove_attendees_users": {"type": "array", "items": {"type": "string"}, "description": "User names to remove from attendees."},
                "remove_attendees_contacts": {"type": "array", "items": {"type": "string"}, "description": "Contact names to remove from attendees."},
                "remove_attendees_leads": {"type": "array", "items": {"type": "string"}, "description": "Lead names to remove from attendees."},
                "attendee_status": {
                    "type": "object",
                    "description": "Change an existing attendee acceptance status.",
                    "properties": {
                        "type": {"type": "string", "description": "users, contacts, or leads."},
                        "name": {"type": "string", "description": "Attendee name."},
                        "status": {"type": "string", "description": "None, Accepted, Tentative, or Declined."},
                    },
                    "required": ["type", "name", "status"],
                },
                "add_reminder": {
                    "type": "object",
                    "description": "Add a reminder row.",
                    "properties": {
                        "type": {"type": "string", "description": "Popup or Email."},
                        "timing": {"type": "string", "description": "e.g. on time, 5m before, 15m before, 1h before, 1d before."},
                    },
                },
                "clear_reminders": {"type": "boolean", "description": "Set true to remove all reminders."},
            },
        },
    },
    {
        "type": "function",
        "name": "get_meeting_form_state",
        "description": "Read all current field values and any validation errors on the Create or Edit Meeting form.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "save_meeting",
        "description": "Click Save on the Create or Edit Meeting form and verify whether the saved Meeting record view loaded.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "cancel_meeting",
        "description": "Cancel and leave the Create or Edit Meeting form cleanly (discarding unsaved changes).",
        "parameters": {"type": "object", "properties": {}},
    },
]


def _build_instructions() -> str:
    today = date.today().strftime("%A, %m/%d/%Y")
    return SYSTEM_INSTRUCTIONS_TEMPLATE.format(today=today)


async def create_client_secret() -> dict[str, Any]:
    payload = {
        "session": {
            "type": "realtime",
            "model": settings.openai_realtime_model,
            "instructions": _build_instructions(),
            "tools": TOOLS,
            "audio": {
                "input": {
                    "transcription": {
                        "model": "gpt-4o-mini-transcribe",
                        "language": "en",
                    },
                },
                "output": {
                    "voice": settings.openai_realtime_voice,
                },
            },
        }
    }

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            CLIENT_SECRETS_URL,
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        return response.json()
