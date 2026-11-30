
.PHONY: setup dev test index demo-cache docker-up docker-test

PORT ?= 8000

setup:
	@python3 -c "import sys; exit(0 if sys.version_info >= (3, 11) else 1)" \
		|| { echo "Need Python 3.11+ and Node 20+"; exit 1; }
	@node -e "process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)" \
		|| { echo "Need Python 3.11+ and Node 20+"; exit 1; }
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -r backend/requirements.txt
	cd frontend && npm ci
	[ -f .env ] || cp .env.example .env
	backend/.venv/bin/python scripts/download_model.py

dev:
	@trap 'kill 0' EXIT; \
	( set -a; [ -f .env ] && . ./.env; set +a; \
	  cd backend && ../backend/.venv/bin/uvicorn app.main:app --reload --port $(PORT) ) & \
	( cd frontend && NEXT_PUBLIC_API_URL=http://localhost:$(PORT) npm run dev ) & \
	wait

test:
	@set -a; [ -f .env ] && . ./.env; set +a; \
	cd backend && ../backend/.venv/bin/python -m pytest tests

index:
	@set -a; [ -f .env ] && . ./.env; set +a; \
	backend/.venv/bin/python scripts/build_index.py --company demo --reset

demo-cache:
	@set -a; [ -f .env ] && . ./.env; set +a; \
	backend/.venv/bin/python scripts/build_demo_cache.py --company demo

docker-up:
	docker compose up --build

docker-test:
	docker compose run --rm backend pytest backend/tests
