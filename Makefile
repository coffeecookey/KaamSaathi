.PHONY: setup dev test

setup:
	[ -f .env ] || cp .env.example .env
	cd backend && python3.11 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
	cd frontend && npm install

dev:
	cd backend && . .venv/bin/activate && uvicorn app.main:app --reload --port 8000 &
	cd frontend && npm run dev

test:
	cd backend && . .venv/bin/activate && pytest tests
