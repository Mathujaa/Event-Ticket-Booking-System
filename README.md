# Event Ticket Booking System

A full-stack Event Ticket Booking System built for the Incubyte Software Craftsperson Apprenticeship assessment, following strict Test-Driven Development (Red-Green-Refactor), SOLID principles, and clean code practices.

## Technology Stack

- **Frontend:** React.js, Vite, Tailwind CSS, HTML5, CSS3
- **Backend:** Python, FastAPI
- **Database:** SQLite with SQLAlchemy
- **Authentication:** JWT with secure password hashing
- **Testing:** Pytest
- **Version Control:** Git

## Project Structure

```text
Event-Ticket-Booking-System/
├── backend/
│   ├── app/              # FastAPI application source code
│   ├── tests/            # Pytest test suite (unit & integration tests)
│   └── requirements.txt  # Pinned Python backend dependencies
├── frontend/             # React + Vite + Tailwind CSS client application
├── prompts/              # Preserved AI conversation logs & prompts for assessment
├── screenshots/          # UI and test execution screenshots
├── test-reports/         # Saved test & coverage reports
├── .gitignore            # Git exclusion rules for secrets, venvs, and build artifacts
└── README.md             # Project documentation
```

## Development Methodology

1. **Test-Driven Development (TDD):** Every feature follows the Red-Green-Refactor cycle—write a failing test first, implement the minimal code to pass, then refactor cleanly.
2. **Incremental Commits:** Small, descriptive commits with AI co-author attribution where assisted.
3. **Security Hygiene:** No secrets, credentials, virtual environments, or `node_modules` are ever committed.

## Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a strong random `SECRET_KEY` (at least 32 characters) in `backend/.env` before starting the server. Never commit `.env` files or secrets.

## Creating an Admin Account

Public registration (`POST /api/auth/register`) always assigns the `user` role. To create an administrator account securely from the command line (using interactive `getpass` password prompts so passwords are never exposed in shell history):

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.scripts.create_admin --name "Admin Name" --email "admin@example.com"
```

You can also omit `--name` and `--email` to be prompted interactively. Duplicate emails and existing normal user accounts are rejected safely without automatic role promotion.

## API Date-Time & Monetary Conventions

- **Date-Time Format:** All event timestamps (`date_time`, `created_at`, `updated_at`) use UTC ISO 8601 format (for example, `2026-12-25T18:30:00Z`). Offsets supplied by clients are normalized to UTC on storage and response.
- **Event Search Date & Price Boundaries (`GET /api/events/search`):**
  - `start_date` and `end_date` accept either full ISO 8601 UTC timestamps (`2026-12-20T18:30:00Z`) or date-only strings (`2026-12-20`). Date-only `start_date` starts at `00:00:00Z`, and date-only `end_date` ends at `23:59:59.999999Z`.
  - Both date boundaries (`start_date <= date_time <= end_date`) and price boundaries (`min_price <= ticket_price <= max_price`) are inclusive, and past events (`date_time <= now`) are always excluded.
- **Monetary Values:** `ticket_price` uses exact `Decimal` validation (up to 2 decimal places) and is stored in SQLite as integer minor units (cents/paise) to avoid floating-point rounding errors.

## Event Integrity & Booking Policies

- **Booking History Protection (`DELETE /api/events/{id}`):** SQLite enforces `PRAGMA foreign_keys=ON` and `ON DELETE RESTRICT` on `bookings.event_id`. Events referenced by existing bookings cannot be deleted (HTTP `409 Conflict`) so booking history is never orphaned; events without bookings can still be deleted.
- **Seat Inventory Protection (`PUT /api/events/{id}`):** Once booking records exist for an event, `PUT` updates are blocked (HTTP `409 Conflict`) if they attempt to overwrite `available_seats`. Admins can still update ordinary event details (name, venue, category, date, price) by leaving `available_seats` unchanged, and can safely increment seats at any time via `POST /api/events/{id}/add-seats`.
- **Booking Cancellation (`POST /api/bookings/{id}/cancel`):** Only the booking owner may cancel a confirmed booking for an upcoming event (`403 Forbidden` for non-owners, `404 Not Found` if missing, `409 Conflict` if already cancelled or the event has started). Cancelled records remain stored with original totals/timestamps in `GET /api/bookings/me`, and seats are restored atomically in the same transaction.
