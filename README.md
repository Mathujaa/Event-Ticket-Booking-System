# EventHub — Event Ticket Booking System

EventHub is a full-stack Event Ticket Booking System built for the Incubyte Software Craftsperson Apprenticeship assessment. It enables users to register, authenticate, search upcoming events, book tickets atomically, manage personal bookings, and cancel reservations, while providing administrators with role-protected event and seat-inventory management.

---

## Project Objectives

- Build a clean, maintainable, full-stack web application using **Test-Driven Development (Red-Green-Refactor)**.
- Prevent ticket overselling and lost updates under concurrent booking, cancellation, and admin inventory operations.
- Enforce strict **Role-Based Access Control (RBAC)** and secure authentication using Argon2 password hashing and JWTs.
- Preserve exact monetary precision (`Decimal` / integer minor units) and consistent UTC date-time handling.

---

## Main Features

### Normal User Capabilities
- Register an account (`user` role enforced server-side) and sign in with JWT authentication.
- Browse all upcoming events (`GET /api/events`) with real-time seat availability and sold-out/started states.
- Search and filter upcoming events (`GET /api/events/search`) by name, venue, category, date range, and price range.
- Book one or more tickets (`POST /api/events/{id}/book`) with server-side price calculation and atomic seat decrement.
- View personal booking history (`GET /api/bookings/me`) showing confirmed and cancelled reservations.
- Cancel confirmed upcoming bookings (`POST /api/bookings/{id}/cancel`) with automatic atomic seat restoration.

### Administrator Capabilities
- Securely provision admin accounts via a CLI script (`app.scripts.create_admin`) using `getpass` (no public admin signup).
- Create, update, and delete events (`POST /api/events`, `PUT /api/events/{id}`, `DELETE /api/events/{id}`).
- Atomically add seats to existing events (`POST /api/events/{id}/add-seats`).
- Protected against deleting events with booking history (`409 Conflict`) or overwriting `available_seats` via `PUT` once bookings exist.

---

## Technology Stack

- **Frontend:** React 18, Vite 6, Tailwind CSS 3, React Router DOM 6, Fetch API, HTML5, CSS3
- **Backend:** Python 3.14, FastAPI, Uvicorn
- **Database:** SQLite with SQLAlchemy 2.x (`PRAGMA foreign_keys=ON`, `NullPool` for file SQLite)
- **Authentication:** PyJWT (`HS256`) + `pwdlib[argon2]`
- **Testing & Linting:** Pytest, `pytest-cov`, `httpx`, Vitest, React Testing Library, ESLint

---

## System Architecture & Database Design

- **Layered Backend (`backend/app/`):**
  - `routers/`: HTTP route handlers (`auth.py`, `events.py`, `bookings.py`)
  - `services/`: Business logic, atomic SQL transactions, and SQLite retry handling (`auth_service.py`, `event_service.py`, `booking_service.py`)
  - `schemas/`: Pydantic v2 request/response validation (`auth.py`, `event.py`, `booking.py`)
  - `models/`: SQLAlchemy ORM models (`User`, `Event`, `Booking`) and custom types (`ExactMoney`, `UTCDateTime`)
  - `dependencies/`: Reusable JWT and RBAC dependencies (`get_current_user`, `require_role`, `require_admin`)
- **Database Schema & Relationships:**
  - `users`: `id` (PK), `name`, `email` (unique, normalized), `password_hash`, `role` (`user`/`admin`), `created_at`
  - `events`: `id` (PK), `event_code` (unique), `name`, `venue`, `category`, `date_time` (UTC), `ticket_price` (`ExactMoney` minor units), `available_seats` (`>= 0`), `created_at`, `updated_at`
  - `bookings`: `id` (PK), `user_id` (FK → `users.id`, `ON DELETE RESTRICT`), `event_id` (FK → `events.id`, `ON DELETE RESTRICT`), `tickets` (`> 0`), `total_price` (`ExactMoney`), `booking_time` (UTC), `status` (`confirmed` / `cancelled`)

---

## Project Folder Structure

```text
Event-Ticket-Booking-System/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── core/security.py
│   │   ├── dependencies/auth.py
│   │   ├── models/{booking.py,event.py,types.py,user.py}
│   │   ├── routers/{auth.py,bookings.py,events.py}
│   │   ├── schemas/{auth.py,booking.py,event.py}
│   │   ├── scripts/create_admin.py
│   │   └── services/{auth_service.py,booking_service.py,event_service.py}
│   └── tests/
├── frontend/
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── public/favicon.svg
│   └── src/
│       ├── components/
│       ├── context/
│       ├── hooks/
│       ├── layouts/
│       ├── pages/
│       ├── services/api.js
│       ├── tests/
│       └── utils/format.js
├── prompts/
├── screenshots/
└── test-reports/
```

---

## Prerequisites & Local Setup

- **Python** 3.11+ (tested on `3.14.6`)
- **Node.js** 20+ and **npm** 10+ (tested on Node `v24.18.0`, npm `11.16.0`)
- **Git**

### 1. Clone the Repository
```powershell
git clone https://github.com/Mathujaa/Event-Ticket-Booking-System.git
cd Event-Ticket-Booking-System
```

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Update `SECRET_KEY` in `backend/.env` with a strong random secret (at least 32 characters).

### 3. Create an Admin Account Securely
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.scripts.create_admin --name "Admin User" --email "admin@example.com"
```
Passwords are read interactively via `getpass` and are never passed as CLI arguments.

### 4. Frontend Setup
```powershell
cd frontend
npm ci
Copy-Item .env.example .env
```

### 5. Run Both Servers
- **Backend (from `backend/`):**
  ```powershell
  .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
  ```
- **Frontend (from `frontend/`):**
  ```powershell
  npm run dev -- --host 127.0.0.1 --port 5173
  ```
- **URLs:**
  - EventHub App: `http://127.0.0.1:5173/`
  - FastAPI Swagger UI: `http://127.0.0.1:8000/docs`

---

## API Endpoint Summary

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Health and SQLite connectivity check |
| `POST` | `/api/auth/register` | Public | Register a `user` account (`201`) |
| `POST` | `/api/auth/login` | Public | Authenticate and receive JWT (`200`) |
| `POST` | `/api/events` | Admin | Create event (`201`) |
| `GET` | `/api/events` | Authenticated | List upcoming events (`200`) |
| `GET` | `/api/events/search` | Authenticated | Search/filter upcoming events (`200`) |
| `PUT` | `/api/events/{event_id}` | Admin | Update event (`200`) |
| `DELETE` | `/api/events/{event_id}` | Admin | Delete event without bookings (`204`) |
| `POST` | `/api/events/{event_id}/add-seats` | Admin | Atomically add seats (`200`) |
| `POST` | `/api/events/{event_id}/book` | Authenticated | Atomically book tickets (`201`) |
| `GET` | `/api/bookings/me` | Authenticated | Personal booking history (`200`) |
| `POST` | `/api/bookings/{booking_id}/cancel` | Owner (JWT) | Atomically cancel booking & restore seats (`200`) |

---

## Testing & Results

- **Backend (from `backend/`):**
  ```powershell
  .\.venv\Scripts\pytest.exe -v --cov=app --cov-report=term-missing
  .\.venv\Scripts\python.exe -m pip check
  ```
  - **Result:** `154 passed, 1 warning` (`93%` coverage across `740` statements); `pip check` passed with no broken requirements.
- **Frontend (from `frontend/`):**
  ```powershell
  npm run lint
  npm run test:coverage
  npm run build
  ```
  - **Result:** `16 passed` across `4` test files (`89.79%` statement/line coverage); ESLint `0` errors, `0` warnings; production build succeeded.
- **Manual Browser E2E:** 15 user-confirmed checks passed against the live servers, including full admin CRUD, user booking (`150 → 147` seats), cancellation (`147 → 150` seats), RBAC restriction, and responsive layouts. See `test-reports/` for full details.

---

## Screenshots

### Authentication
**Login Page**
![Login Page](screenshots/login.png)

**Registration Page**
![Registration Page](screenshots/register.png)

### User Workflows
**Events Dashboard**
![Events Dashboard](screenshots/event.png)

**Ticket Booking Modal**
![Book Event Modal](screenshots/bookevent.png)

**My Bookings**
![My Bookings](screenshots/mybookings.png)

### Admin Workflows
**Admin Dashboard**
![Admin Dashboard](screenshots/admindashboard.png)

**Create Event Modal**
![Create Event Modal](screenshots/createevent.png)

---

## Known Limitations

- SQLite is used for local persistence; for high-scale multi-instance production deployments, PostgreSQL is recommended.
- Automated headless browser E2E execution was blocked in this environment because Chrome remote debugging (`DevToolsActivePort`) was unavailable; end-to-end flows were verified manually by the developer in the browser.

---

## My AI Usage

- **Google Antigravity** was used for code implementation, test generation, debugging, refactoring, and running automated verification commands.
- **ChatGPT** was used for assessment planning, phased development prompts, architectural guidance, code review checklists, and manual testing guidance.
- **Developer Oversight & Verification:** The developer manually tested the live website in the browser (15 verified checks), reviewed outputs, approved each development phase, and verified application behavior.
- **Why Review & Verification Mattered:** All AI-generated code required careful review and verification. For example, during Phase 9 browser testing, the frontend rendered a blank page because `main.jsx` lacked `<BrowserRouter>`—existing Vitest component tests had missed this because they supplied their own `<MemoryRouter>` wrappers. Adding an entry-point regression test (`entrypoint.test.jsx`) and wrapping `main.jsx` in `<BrowserRouter>` resolved the issue.
### Personal Reflection

Developing EventHub with AI assistance helped me understand the importance of structured development, Test-Driven Development, and continuous verification.

I used AI tools to break down complex requirements into smaller tasks, understand implementation approaches, generate test cases, debug issues, and improve code quality.

One important learning experience was identifying the missing BrowserRouter configuration even though the automated component tests passed. This demonstrated the importance of manual browser testing alongside automated testing.

Through this project, I gained practical exposure to REST APIs, JWT authentication, role-based authorization, database transactions, concurrency handling, and responsive frontend development.

AI improved my productivity and learning, but I also understood the importance of reviewing its outputs and verifying application behavior rather than blindly accepting generated solutions.
- **Commit Attribution:** Every AI-assisted commit includes `Co-authored-by:` trailers for both `Google Antigravity` and `ChatGPT` with genuine Red-Green-Refactor commit history.
- **Conversation Histories:** Complete AI conversation histories will be stored in `prompts/chatgpt-conversation.md` and `prompts/antigravity-conversation.md`.
