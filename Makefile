SHELL := /bin/bash
include .env
export

PROJECT_NAME ?= rag-search-system
COMPOSE ?= docker compose
ENV_FILE ?= .env

DB_CONTAINER ?= rag_db
API_CONTAINER ?= rag_api
OLLAMA_CONTAINER ?= rag_ollama
N8N_CONTAINER ?= rag_n8n
REDIS_CONTAINER ?= rag_redis

POSTGRES_DB ?= app
POSTGRES_USER ?= postgres
POSTGRES_PASSWORD ?= postgres

BACKUP_DIR ?= backups
BACKUP_FILE ?= $(BACKUP_DIR)/$(POSTGRES_DB)_$$(date +%Y%m%d_%H%M%S).dump
SQL_BACKUP_FILE ?= $(BACKUP_DIR)/$(POSTGRES_DB)_$$(date +%Y%m%d_%H%M%S).sql

OLLAMA_MODEL ?= $(OLLAMA_MODEL)
OLLAMA_EMBED_MODEL ?= $(OLLAMA_EMBED_MODEL)

CRAWL_LIMIT ?= 20
CRAWL_STATUSES ?= new queued stale

.PHONY: help
help:
	@echo ""
	@echo "=== $(PROJECT_NAME) Make targets ==="
	@echo ""
	@echo "Bootstrap / run:"
	@echo "  make init                - первый запуск: env, build, up, migrate, pull-models"
	@echo "  make build               - собрать контейнеры"
	@echo "  make up                  - поднять сервисы"
	@echo "  make down                - остановить сервисы"
	@echo "  make restart             - перезапустить сервисы"
	@echo "  make ps                  - показать статус контейнеров"
	@echo "  make logs                - все логи"
	@echo "  make logs-api            - логи API"
	@echo "  make logs-db             - логи Postgres"
	@echo "  make logs-ollama         - логи Ollama"
	@echo "  make logs-n8n            - логи n8n"
	@echo ""
	@echo "Database / migrations:"
	@echo "  make migrate             - применить миграции"
	@echo "  make makemigration m='msg' - создать migration"
	@echo "  make db-create           - создать БД, если не существует"
	@echo "  make db-drop             - удалить БД"
	@echo "  make db-reset            - удалить и создать БД заново"
	@echo "  make db-shell            - psql shell"
	@echo "  make db-tables           - список таблиц"
	@echo "  make db-size             - размер БД"
	@echo ""
	@echo "Backups:"
	@echo "  make backup              - pg_dump custom format"
	@echo "  make backup-sql          - pg_dump plain SQL"
	@echo "  make restore file=...    - восстановить .dump"
	@echo "  make restore-sql file=...- восстановить .sql"
	@echo ""
	@echo "App / workers:"
	@echo "  make shell-api           - shell внутри API контейнера"
	@echo "  make shell-db            - shell внутри DB контейнера"
	@echo "  make shell-ollama        - shell внутри Ollama контейнера"
	@echo "  make worker              - запустить crawler worker"
	@echo "  make health              - GET /health"
	@echo "  make search q='...'      - POST /search/fetch"
	@echo "  make crawl               - POST /crawl/run"
	@echo "  make documents           - GET /documents"
	@echo "  make chat q='...'        - POST /chat/query"
	@echo ""
	@echo "Ollama / n8n:"
	@echo "  make pull-models         - скачать chat + embed модели"
	@echo "  make ollama-tags         - список моделей Ollama"
	@echo "  make n8n-workflows       - показать workflow files"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean               - остановить и удалить контейнеры"
	@echo "  make clean-volumes       - удалить контейнеры и volumes"
	@echo "  make clean-all           - удалить контейнеры, volumes, images, backups cache не трогаются"
	@echo ""
	@echo "Examples:"
	@echo "  make makemigration m='add dataset export table'"
	@echo "  make restore file=backups/app_20260307_120000.dump"
	@echo "  make chat q='Что такое pgvector?'"
	@echo ""

.PHONY: check-env
check-env:
	@test -f $(ENV_FILE) || (echo "Файл $(ENV_FILE) не найден. Скопируйте .env.example -> .env"; exit 1)

.PHONY: env
env:
	@if [ ! -f .env ]; then cp .env.example .env && echo ".env created from .env.example"; else echo ".env already exists"; fi

.PHONY: build
build: check-env
	$(COMPOSE) build

.PHONY: up
up: check-env
	$(COMPOSE) up -d

.PHONY: down
down:
	$(COMPOSE) down

.PHONY: restart
restart:
	$(COMPOSE) restart

.PHONY: ps
ps:
	$(COMPOSE) ps

.PHONY: logs
logs:
	$(COMPOSE) logs -f --tail=200

.PHONY: logs-api
logs-api:
	$(COMPOSE) logs -f --tail=200 rag_api

.PHONY: logs-db
logs-db:
	$(COMPOSE) logs -f --tail=200 db

.PHONY: logs-ollama
logs-ollama:
	$(COMPOSE) logs -f --tail=200 ollama

.PHONY: logs-n8n
logs-n8n:
	$(COMPOSE) logs -f --tail=200 n8n

.PHONY: init
init: build up wait-db wait-ollama migrate pull-models
	@echo "Project initialized"

.PHONY: wait-db
wait-db:
	@echo "Waiting for PostgreSQL..."
	@until $(COMPOSE) exec -T postgres pg_isready -U $(POSTGRES_USER) -d $(POSTGRES_DB) >/dev/null 2>&1; do sleep 2; done
	@echo "PostgreSQL is ready"

.PHONY: wait-api
wait-api:
	@echo "Waiting for API..."
	@until curl -fsS http://localhost:8000/health >/dev/null 2>&1; do sleep 2; done
	@echo "API is ready"

.PHONY: migrate
migrate:
	$(COMPOSE) exec rag_api alembic upgrade head

.PHONY: makemigration
makemigration:
	@test -n "$(m)" || (echo "Использование: make makemigration m='message'"; exit 1)
	$(COMPOSE) exec rag_api alembic revision --autogenerate -m "$(m)"

.PHONY: downgrade
downgrade:
	@test -n "$(rev)" || (echo "Использование: make downgrade rev='-1' или rev='0001_initial'"; exit 1)
	$(COMPOSE) exec rag_api alembic downgrade $(rev)

.PHONY: db-create
db-create:
	$(COMPOSE) exec -T db bash -lc "psql -U $(POSTGRES_USER) -d postgres -tc \"SELECT 1 FROM pg_database WHERE datname = '$(POSTGRES_DB)'\" | grep -q 1 || createdb -U $(POSTGRES_USER) $(POSTGRES_DB)"
	@echo "Database ensured: $(POSTGRES_DB)"

.PHONY: db-drop
db-drop:
	$(COMPOSE) exec -T db bash -lc "psql -U $(POSTGRES_USER) -d postgres -c \"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$(POSTGRES_DB)' AND pid <> pg_backend_pid();\""
	$(COMPOSE) exec -T db bash -lc "dropdb -U $(POSTGRES_USER) --if-exists $(POSTGRES_DB)"
	@echo "Database dropped: $(POSTGRES_DB)"

.PHONY: db-reset
db-reset: db-drop db-create migrate
	@echo "Database reset complete"

.PHONY: db-shell
db-shell:
	$(COMPOSE) exec db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

.PHONY: db-tables
db-tables:
	$(COMPOSE) exec -T db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB) -c "\dt"

.PHONY: db-size
db-size:
	$(COMPOSE) exec -T db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB) -c "SELECT pg_size_pretty(pg_database_size('$(POSTGRES_DB)')) AS database_size;"

.PHONY: backup-dir
backup-dir:
	@mkdir -p $(BACKUP_DIR)

.PHONY: backup
backup: backup-dir
	@echo "Creating backup: $(BACKUP_FILE)"
	$(COMPOSE) exec -T db pg_dump -U $(POSTGRES_USER) -d $(POSTGRES_DB) -Fc > $(BACKUP_FILE)
	@echo "Backup created: $(BACKUP_FILE)"

.PHONY: backup-sql
backup-sql: backup-dir
	@echo "Creating SQL backup: $(SQL_BACKUP_FILE)"
	$(COMPOSE) exec -T db pg_dump -U $(POSTGRES_USER) -d $(POSTGRES_DB) --no-owner --no-privileges > $(SQL_BACKUP_FILE)
	@echo "SQL backup created: $(SQL_BACKUP_FILE)"

.PHONY: restore
restore:
	@test -n "$(file)" || (echo "Использование: make restore file=backups/file.dump"; exit 1)
	@test -f "$(file)" || (echo "Файл не найден: $(file)"; exit 1)
	@echo "Restoring from custom backup: $(file)"
	$(MAKE) db-drop
	$(MAKE) db-create
	cat "$(file)" | $(COMPOSE) exec -T db pg_restore -U $(POSTGRES_USER) -d $(POSTGRES_DB) --clean --if-exists --no-owner --no-privileges
	@echo "Restore complete"

.PHONY: restore-sql
restore-sql:
	@test -n "$(file)" || (echo "Использование: make restore-sql file=backups/file.sql"; exit 1)
	@test -f "$(file)" || (echo "Файл не найден: $(file)"; exit 1)
	@echo "Restoring from SQL backup: $(file)"
	$(MAKE) db-drop
	$(MAKE) db-create
	cat "$(file)" | $(COMPOSE) exec -T db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)
	@echo "SQL restore complete"

.PHONY: shell-api
shell-api:
	$(COMPOSE) exec rag_api bash

.PHONY: shell-db
shell-db:
	$(COMPOSE) exec db bash

.PHONY: shell-ollama
shell-ollama:
	$(COMPOSE) exec ollama bash

.PHONY: install-models
install-models: pull-models

.PHONY: pull-models
pull-models:
	$(COMPOSE) exec ollama ollama pull $(OLLAMA_MODEL)
	$(COMPOSE) exec ollama ollama pull $(OLLAMA_EMBED_MODEL)

.PHONY: ollama-tags
ollama-tags:
	$(COMPOSE) exec ollama ollama list

.PHONY: worker
worker:
	$(COMPOSE) exec rag_api python -m app.workers.crawler_worker --limit $(CRAWL_LIMIT) --statuses $(CRAWL_STATUSES)

.PHONY: health
health:
	curl -fsS http://localhost:8000/health | python3 -m json.tool

.PHONY: search
search:
	@test -n "$(q)" || (echo "Использование: make search q='postgresql pgvector tutorial'"; exit 1)
	curl -fsS -X POST http://localhost:8000/search/fetch \
		-H "Content-Type: application/json" \
		-d '{"query":"$(q)","limit":10}' | python3 -m json.tool

.PHONY: crawl
crawl:
	curl -fsS -X POST http://localhost:8000/crawl/run \
		-H "Content-Type: application/json" \
		-d '{"limit":20,"status_filter":["new","queued","stale"]}' | python3 -m json.tool

.PHONY: documents
documents:
	curl -fsS http://localhost:8000/documents | python3 -m json.tool

.PHONY: chat
chat:
	@test -n "$(q)" || (echo "Использование: make chat q='Что такое pgvector?'"; exit 1)
	curl -fsS -X POST http://localhost:8000/chat/query \
		-H "Content-Type: application/json" \
		-d '{"message":"$(q)","search_if_needed":true}' | python3 -m json.tool

.PHONY: n8n-workflows
n8n-workflows:
	@find n8n/workflows -maxdepth 1 -type f \( -name "*.json" -o -name "*.workflow" \) | sort

.PHONY: smoke
smoke: health search crawl documents
	@echo "Smoke checks finished"

.PHONY: clean
clean:
	$(COMPOSE) down --remove-orphans

.PHONY: clean-volumes
clean-volumes:
	$(COMPOSE) down -v --remove-orphans
	docker volume prune -f

.PHONY: clean-all
clean-all:
	$(COMPOSE) down -v --remove-orphans --rmi local

.PHONY: recreate
recreate: clean build up wait-db migrate
	@echo "Services recreated"

.PHONY: fresh-start
fresh-start: clean-volumes build up wait-db db-create migrate pull-models
	@echo "Fresh start complete"

.PHONY: wait-ollama
wait-ollama:
	@echo "Waiting for Ollama..."
	@until curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; do sleep 2; done
	@echo "Ollama is ready"
