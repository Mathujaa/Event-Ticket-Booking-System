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
```
