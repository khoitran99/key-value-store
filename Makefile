.PHONY: dev dev-down dev-clean build \
        test-backend test-frontend \
        lint-backend \
        infra-plan infra-apply

# ── Local cluster ─────────────────────────────────────────────────────────────

dev:
	docker compose up --build

dev-down:
	docker compose down

# WARNING: removes all node data volumes
dev-clean:
	docker compose down -v

build:
	docker compose build

# ── Tests ─────────────────────────────────────────────────────────────────────

test-backend:
	cd backend && python3.12 -m pytest tests/ -v

test-frontend:
	cd frontend && npm test

lint-backend:
	cd backend && python -m mypy src/

# ── Infrastructure (requires ENV=dev|prod) ────────────────────────────────────

infra-plan:
	cd infra/environments/$(ENV) && terraform init -input=false && terraform plan

infra-apply:
	cd infra/environments/$(ENV) && terraform init -input=false && terraform apply
