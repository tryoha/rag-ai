# RAG Search Assistant (FastAPI + pgvector + Ollama + n8n + Telegram)

Локальный self-hosted RAG-сервис, который:

- принимает вопрос пользователя;
- сразу выполняет web search;
- сразу пытается скачать и распарсить найденные страницы;
- строит embeddings через Ollama;
- сохраняет чанки в PostgreSQL + pgvector;
- отвечает по свежему контексту;
- может вызываться из n8n и Telegram.

Проект ориентирован на сценарий **search first → crawl/index first → answer after index**. Фоновый cron нужен только для обслуживания базы знаний, а не для основного ответа пользователю.

---

## Что сейчас умеет

- FastAPI API для поиска, краулинга, индексации и чата
- PostgreSQL 16 + `pgvector`
- Ollama для:
  - chat model (`llama3.1`)
  - embedding model (`nomic-embed-text`)
- Tavily как web search provider
- inline crawl минимум 20 результатов на вопрос
- пропуск повторного сканирования URL, которые уже индексировались недавно
- n8n workflow для Telegram
- внешний reverse proxy через отдельный Nginx + Certbot сервер

---

## Актуальная архитектура

```text
Telegram
  -> n8n.example.com (external nginx + https)
  -> n8n (Docker, port 86 -> 5678)
  -> rag_api (/chat/query/simple)
  -> Tavily search
  -> crawl + parse + chunk + embed
  -> PostgreSQL + pgvector
  -> Ollama (GPU)
  -> ответ в Telegram
```

### Внутренние сервисы Docker

- `rag_api` — FastAPI backend
- `postgres` — PostgreSQL с установленным pgvector
- `redis` — вспомогательный кеш/infra
- `ollama` — chat + embeddings
- `n8n` — orchestration / Telegram integration

### Внешние домены

- `https://n8n.example.ru` → внешний Nginx проксирует на `http://DOCKER_HOST:86`

> TLS завершается **на внешнем прокси-сервере**, не внутри Docker.

---

## Текущий `docker-compose.yml`

Ниже минимальный compose, соответствующий последним правкам.

```yaml
version: "3.9"

services:
  postgres:
    image: pgvector/pgvector:pg16
    container_name: rag_db
    restart: always
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: app
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7
    container_name: rag_redis
    restart: always

  ollama:
    image: ollama/ollama
    container_name: rag_ollama
    restart: always
    ports:
      - "11434:11434"
    volumes:
      - ollama_data:/root/.ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]

  rag_api:
    build: .
    container_name: rag_api
    restart: always
    depends_on:
      - postgres
      - redis
      - ollama
    environment:
      DATABASE_URL: postgresql+psycopg://postgres:postgres@postgres:5432/app
      REDIS_URL: redis://redis:6379
      OLLAMA_BASE_URL: http://ollama:11434
      OLLAMA_CHAT_MODEL: llama3.1
      OLLAMA_EMBED_MODEL: nomic-embed-text
      OLLAMA_CHAT_TIMEOUT_SECONDS: 300
      OLLAMA_EMBED_TIMEOUT_SECONDS: 120
      SEARCH_PROVIDER: tavily
      SEARCH_SOURCE_NAME: tavily
      TAVILY_API_KEY: ${TAVILY_API_KEY}
      TOP_K: 3
      SEARCH_LIMIT: 20
      INLINE_CRAWL_LIMIT: 20
      RECRAWL_TTL_DAYS: 30
      CRAWLER_TIMEOUT: 30
      CRAWLER_MAX_REDIRECTS: 5
      CRAWLER_MAX_BYTES: 2000000
      CRAWLER_RESPECT_ROBOTS: true
      CRAWLER_VERIFY_SSL: true
      CHUNK_SIZE: 1200
      CHUNK_OVERLAP: 200
    ports:
      - "8000:8000"

  n8n:
    image: n8nio/n8n:latest
    container_name: rag_n8n
    restart: always
    depends_on:
      - postgres
    ports:
      - "86:5678"
    environment:
      GENERIC_TIMEZONE: Europe/Moscow
      DB_TYPE: postgresdb
      DB_POSTGRESDB_HOST: postgres
      DB_POSTGRESDB_PORT: 5432
      DB_POSTGRESDB_DATABASE: app
      DB_POSTGRESDB_USER: postgres
      DB_POSTGRESDB_PASSWORD: postgres
      N8N_HOST: n8n.example.com
      N8N_EDITOR_BASE_URL: https://n8n.example.com/
      WEBHOOK_URL: https://n8n.example.com/
      N8N_PROXY_HOPS: 1
      N8N_PROTOCOL: http
      N8N_PORT: 5678
      N8N_LISTEN_ADDRESS: 0.0.0.0
    volumes:
      - n8n_data:/home/node/.n8n

volumes:
  postgres_data:
  ollama_data:
  n8n_data:
```

---

## Внешний Nginx на прокси-сервере

Пример конфига для `n8n.example.com`:

```nginx
server {
    listen 80;
    server_name n8n.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name n8n.example.com;

    ssl_certificate /etc/letsencrypt/live/n8n.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/n8n.example.com/privkey.pem;

    location / {
        proxy_pass http://DOCKER_HOST_IP:86;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto https;

        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
```

---

## Переменные окружения

Пример `.env`:

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=app

TAVILY_API_KEY=tvly-xxxxxxxxxxxxxxxx

SEARCH_PROVIDER=tavily
SEARCH_SOURCE_NAME=tavily

OLLAMA_CHAT_MODEL=llama3.1
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_CHAT_TIMEOUT_SECONDS=300
OLLAMA_EMBED_TIMEOUT_SECONDS=120

TOP_K=3
SEARCH_LIMIT=20
INLINE_CRAWL_LIMIT=20
RECRAWL_TTL_DAYS=30

CRAWLER_TIMEOUT=30
CRAWLER_MAX_REDIRECTS=5
CRAWLER_MAX_BYTES=2000000
CRAWLER_RESPECT_ROBOTS=true
CRAWLER_VERIFY_SSL=true

CHUNK_SIZE=1200
CHUNK_OVERLAP=200
```

---

## Первый запуск

### 1. Поднять сервисы

```bash
docker compose up -d --build
```

### 2. Установить модели в Ollama

```bash
docker compose exec ollama ollama pull llama3.1
docker compose exec ollama ollama pull nomic-embed-text
```

### 3. Проверить модели

```bash
docker compose exec ollama ollama list
docker compose exec ollama ollama ps
```

### 4. Применить миграции

```bash
docker compose exec rag_api alembic upgrade head
```

### 5. Проверить `pgvector`

```bash
docker compose exec postgres psql -U postgres -d app -c "\dx"
```

Должно быть расширение `vector`.

---

## Проверка GPU для Ollama

На хосте:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

Внутри приложения:

```bash
docker compose exec ollama ollama ps
```

Ожидаемо:

```text
PROCESSOR  100% GPU
```

---

## Основные API endpoints

### Проверка здоровья

```bash
curl http://localhost:8000/health
```

### Search only

```bash
curl -X POST http://localhost:8000/search/fetch \
  -H "Content-Type: application/json" \
  -d '{"query":"postgres pgvector tutorial","limit":10}'
```

### Inline crawl

```bash
curl -X POST http://localhost:8000/crawl/run \
  -H "Content-Type: application/json" \
  -d '{"limit":20,"status_filter":["new","queued","stale"]}'
```

### Full chat response

```bash
curl -X POST http://localhost:8000/chat/query \
  -H "Content-Type: application/json" \
  -d '{"message":"Что такое pgvector?","search_if_needed":true}'
```

### Telegram-friendly response

```bash
curl -sS -X POST http://localhost:8000/chat/query/simple \
  -H "Content-Type: application/json" \
  -d '{"message":"Что такое pgvector?","search_if_needed":true}' | python3 -m json.tool
```

Ожидаемый формат:

```json
{
  "session_id": 31,
  "telegram_text": "...",
  "sources": [...],
  "stats": {
    "parsed_successfully": 7,
    "parse_errors": 13
  }
}
```

---

## Текущая логика ответа

На каждый пользовательский вопрос backend делает следующее:

1. выполняет Tavily search;
2. сохраняет найденные URL;
3. выбирает до `INLINE_CRAWL_LIMIT` URL для немедленного обхода;
4. **не пересканирует** URL, которые уже индексировались в течение `RECRAWL_TTL_DAYS`;
5. пытается скачать и распарсить страницы;
6. режет текст на чанки;
7. строит embeddings;
8. сохраняет chunks в PostgreSQL + pgvector;
9. отвечает **по свежим `document_ids` текущего запроса**, а не по всей старой базе.

Если свежие релевантные документы не удалось собрать, сервис должен отвечать честно, а не «галлюцинировать» из старого контекста.

---

## Важные ограничения и правила качества

### 1. Ответ должен строиться по текущему вопросу

Ответ не должен использовать старый несвязанный контекст. Retrieval должен ограничиваться документами, успешно обработанными в рамках текущего запроса.

### 2. Ошибки crawl/parse не должны ронять весь ответ

Каждый URL должен завершаться одним из статусов:

- `indexed`
- `unchanged`
- `blocked`
- `failed`

И у каждого failed URL должна быть причина.

### 3. Пользователь должен видеть качество обработки

В финальном Telegram-ответе выводится не только ответ, но и статистика:

- найдено поиском;
- успешно распаршено;
- сколько ошибок парсинга/доступа.

---

## Типовые причины ошибок обработки

Сейчас в пайплайне встречаются такие реальные категории:

- `blocked_robots` — страница запрещена robots.txt
- `blocked_http` — HTTP 403 / 401 / 406
- `unsupported_content_type` — не HTML/XHTML
- `binary_content` — страница вернула мусор/сжатые данные/невалидный HTML
- `empty_content` — HTML есть, полезного текста нет
- `chunking_failed` — не удалось собрать чанки
- `processing_error` — прочая ошибка обработки

---

## Почему некоторые сайты не индексируются

Часть сайтов заведомо неудобна для RAG-crawl:

- YouTube
- Nasdaq / TradingView / ETF-сайты
- Glassdoor
- RocketReach / Lusha
- сайты с агрессивной bot protection
- SPA/JS-heavy страницы без серверного HTML

Для этого в проекте есть фильтры доменов и обработка ошибок crawl.

---

## Логи, которые нужно смотреть

### API

```bash
docker compose logs -f rag_api
```

Полезные маркеры:

- `inline crawl start`
- `inline crawl summary`
- `inline crawl details`
- `Failed to process url_id=...`

### n8n

```bash
docker compose logs -f n8n
```

### Ollama

```bash
docker compose logs -f ollama
```

### PostgreSQL

```bash
docker compose logs -f postgres
```

---

## Telegram + n8n

### Важное ограничение Telegram Trigger

Если workflow в n8n **Active**, его нельзя одновременно запускать через test execution.

То есть:

- для production нужно **просто писать боту в Telegram**;
- кнопку `Execute workflow` использовать только при **Deactivate** workflow.

### Правильный порядок узлов в n8n

```text
Telegram Trigger
  -> Extract Message
  -> Send Waiting Message
  -> HTTP Request (/chat/query/simple)
  -> Send Final Answer
```

Это важно, чтобы сообщение:

> «Готовлю ответ, ищу и анализирую источники...»

приходило **сразу**, а не одновременно с финальным ответом.

### Что отправлять в API

```json
{
  "message": "={{ $('Extract Message').item.json.message_text }}",
  "search_if_needed": true,
  "session_id": "={{ $('Extract Message').item.json.chat_id }}"
}
```

### Что отправлять пользователю

Из ответа `/chat/query/simple` используйте:

```text
={{ $json.telegram_text }}
```

---

## Что уже исправлено по сравнению с ранними версиями

- Yandex XML Search заменён на Tavily
- PostgreSQL переведён на образ `pgvector/pgvector:pg16`
- Ollama работает на GPU
- n8n вынесен за внешний HTTPS reverse proxy
- добавлен endpoint `/chat/query/simple`
- поиск и индексация перенесены в inline pipeline
- ответ стал строиться после поиска и обработки источников, а не по cron
- добавлена статистика обработки источников для Telegram

---

## Что ещё требует доработки

На текущем этапе проект уже рабочий, но всё ещё требует укрепления в этих местах:

1. более строгая фильтрация шумных доменов;
2. ещё более надёжное определение intent у коротких запросов;
3. более подробный `crawl_report` по типам ошибок;
4. ограничение retrieval только свежими документами текущего запроса во всех ветках;
5. улучшение HTML parsing для нестандартных страниц.

---

## Быстрый smoke test

```bash
# 1. models
docker compose exec ollama ollama list

# 2. pgvector
docker compose exec postgres psql -U postgres -d app -c "\dx"

# 3. simple chat
curl -sS -X POST http://localhost:8000/chat/query/simple \
  -H "Content-Type: application/json" \
  -d '{"message":"Что такое pgvector?","search_if_needed":true}' | python3 -m json.tool
```

---

## Рекомендация по эксплуатации

Если ответ на вопрос критичен к свежести, всегда используйте:

- `/chat/query` или `/chat/query/simple` с `search_if_needed=true`

и не полагайтесь только на фоновые cron-задачи.

