.PHONY: dev dev-down dev-clean build \
        test-backend test-frontend smoke-test \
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

smoke-test:
	@echo "==> Checking all 5 nodes healthy..."
	@for port in 8001 8002 8003 8004 8005; do \
		curl -sf http://localhost:$$port/admin/status > /dev/null \
		&& echo "  node on port $$port: OK" \
		|| (echo "  node on port $$port: UNREACHABLE" && exit 1); \
	done
	@echo "==> Writing test key via node1..."
	@curl -sf -X PUT http://localhost:8001/key/smoke-test \
		-H "Content-Type: application/json" -d '{"value":"smoke-ok"}' > /dev/null
	@echo "==> Reading back via node3..."
	@curl -sf http://localhost:8003/key/smoke-test | grep -q "smoke-ok" \
		&& echo "  read-your-own-write: OK" \
		|| (echo "  read-your-own-write: FAIL" && exit 1)
	@echo "==> Smoke test PASSED"

lint-backend:
	cd backend && python3.12 -m mypy src/

# ── Infrastructure (requires ENV=dev|prod) ────────────────────────────────────

infra-plan:
	cd infra/environments/$(ENV) && terraform init -input=false && terraform plan

infra-apply:
	cd infra/environments/$(ENV) && terraform init -input=false && terraform apply
