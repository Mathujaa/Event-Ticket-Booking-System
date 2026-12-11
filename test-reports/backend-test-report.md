# Backend Test & Coverage Report

## Commands Executed
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\pytest.exe -v --cov=app --cov-report=term-missing
```

## Summary Results
- **`pip check`:** `No broken requirements found.`
- **Pytest:** **`154 passed, 1 warning in 43.24s`**
- **Total Coverage:** **`93%`** (`740` statements, `55` missed)
- **Warning Recorded:** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` (upstream FastAPI `0.167.0` / Starlette `1.10.0` `TestClient` warning; non-blocking).

## Coverage Breakdown
- `app/core/security.py`: `100%`
- `app/main.py`: `100%`
- `app/models/booking.py`, `event.py`, `user.py`: `100%`
- `app/routers/auth.py`, `bookings.py`, `events.py`: `100%`
- `app/schemas/booking.py`: `100%`
- `app/dependencies/auth.py`: `97%`
- `app/services/booking_service.py`: `97%`
- `app/services/event_service.py`: `96%`
- `app/schemas/auth.py`, `event.py`: `93%`
- `app/services/auth_service.py`: `91%`
- `app/models/types.py`: `81%`
- `app/config.py`: `82%`
- `app/scripts/create_admin.py`: `76%`
- `app/database.py`: `75%`
