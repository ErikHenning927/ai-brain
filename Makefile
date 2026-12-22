.PHONY: up down dev-api dev-web install

up:
	docker compose up -d

down:
	docker compose down

dev-api:
	cd apps/api && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-web:
	cd apps/web && npm run dev
