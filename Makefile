.PHONY: dev backend frontend test lint typecheck seed migrate

dev:
	@echo "Starting NEXUS Orchestrator Backend & Frontend..."
	python -m backend.app.db.seed
	uvicorn backend.app.main:app --reload --port 8000 & \
	cd frontend && npm run dev

backend:
	python -m backend.app.db.seed
	uvicorn backend.app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

seed:
	python -m backend.app.db.seed

migrate:
	alembic upgrade head

test:
	python -m pytest backend/app/tests/ -v

lint:
	ruff check backend/app/

typecheck:
	mypy backend/app/ --ignore-missing-imports
