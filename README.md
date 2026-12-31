# Cedric for EspoCRM

A voice-driven AI agent that operates EspoCRM's public demo (`https://demo.us.espocrm.com/`) live in the browser. Built for the **Software Engineer (Voice AI & Browser Automation)** application at **Cedric (Supercedric)**.

## What It Does
- **Talk to it:** Click **Start Demo** and Cedric greets you, walks you through EspoCRM, and keeps voice in sync with what is happening on screen (with a live animated cursor showing each action).
- **Complete a real workflow:** Schedule a meeting end to end, including name, status, date and time, duration, description, reminders, parent record, assigned user, teams, and attendees (users, contacts, and leads). You can also open picker modals to browse records without losing unsaved changes, or edit a saved meeting afterward.
- **Interrupt anytime:** Speak over Cedric to change a detail mid-flow, ask a side question, or pick between ambiguous matches. Cedric updates the field, asks for clarification when needed, reads back the full summary before saving, and verifies the saved record loaded before confirming success.

The live browser view is also directly interactive, so reviewers can click, scroll, and inspect the saved record themselves.

## How It Works
- **Backend:** Runs a real headless Chromium browser with Playwright and streams the live screen to the frontend over WebSocket, while forwarding both the AI's actions and manual mouse/keyboard input to that same page. It also mints short-lived session tokens so the OpenAI API key stays server-side.
- **Frontend:** Connects directly to the OpenAI Realtime API over WebRTC for low-latency voice, English transcription, and natural barge-in interruptions.
- **Workflow tools:** Rather than guessing where to click on every turn, the agent uses focused, verified actions mapped to EspoCRM's actual interface (Selectize dropdowns, date/time pickers, and multi-select modals). That keeps voice latency low and lets the agent read back the exact form state after every update.

## Why This Approach
- **Server-side Chromium instead of an `<iframe>`:** Most SaaS apps block framing and cross-origin scripting. Streaming a real browser lets the AI and the user share the exact same live app with zero browser extensions.
- **OpenAI Realtime over WebRTC:** Gives natural low-latency voice, instant interruption handling, and direct tool calling without extra orchestration layers.

## Running Locally

### Backend
```bash
cd backend
cp .env.example .env
# Add ESPOCRM_URL, FRONTEND_ORIGIN, OPENAI_API_KEY, OPENAI_REALTIME_MODEL, OPENAI_REALTIME_VOICE
uv sync
uv run playwright install chromium
uv run uvicorn main:app --port 8000
```
*(Skip `--reload` on Windows so Playwright keeps the event loop it needs to launch Chromium.)*

### Frontend
```bash
cd frontend
cp .env.example .env
# Add VITE_WS_URL and VITE_API_URL
pnpm install
pnpm dev
```

## Deployment
- **Backend:** Deploy as a Docker service on Railway (at least 1 GB RAM) with the same environment variables as above, pointing `FRONTEND_ORIGIN` to the frontend URL.
- **Frontend:** Deploy on Vercel with `VITE_API_URL` (`https://...`) and `VITE_WS_URL` (`wss://.../ws/screen`) pointing to the backend.

## Current Limitations
- **Single shared browser:** Built as a single-reviewer prototype, so simultaneous visitors share the same Chromium session. In production, each session would get its own isolated browser context.
- **Public shared CRM demo:** `demo.us.espocrm.com` occasionally resets or returns temporary server errors. The app automatically logs back in if it hits the Login screen, but demo downtime is outside its control.
- **UI coupling:** The workflow selectors are mapped to EspoCRM's current interface, so a major UI redesign would require updating them.
