# Production Deployment Guide

This guide covers a single-host production deployment of the AI Agent
Pipeline: TLS-terminated by nginx, supervised by systemd, and backed
by a managed Postgres + Redis. Works for 99% of real-world usage of a
self-hosted n8n pipeline.

For multi-node or Kubernetes, see the notes at the bottom.

---

## 1. Host sizing

Minimum viable:

| Resource | Recommended |
|----------|-------------|
| CPU      | 4 vCPU (8 for LLM-on-CPU) |
| RAM      | 8 GB (16 GB with Llama 3.2 1B loaded) |
| Disk     | 40 GB SSD (mostly Docker images + Postgres data) |
| OS       | Ubuntu 22.04 LTS or Debian 12 |
| Network  | Public 443; internal 5432, 6379, 5678, 8001 |

If you're running a larger LLM (7B+), double RAM and prefer a GPU host
with `n_gpu_layers` enabled in llama-cpp.

---

## 2. DNS + TLS

Point an A record at the host:

```
pipeline.example.com    A    203.0.113.10
```

Get a certificate via Let's Encrypt:

```bash
sudo apt update && sudo apt install -y certbot
sudo certbot certonly --standalone -d pipeline.example.com
```

Renewal is automatic via the `certbot.timer` systemd unit.

---

## 3. nginx reverse proxy

Install nginx, then create `/etc/nginx/sites-available/ai-agent-pipeline`:

```nginx
upstream n8n_backend {
    server 127.0.0.1:5678;
    keepalive 32;
}

upstream agent_backend {
    server 127.0.0.1:8001;
    keepalive 32;
}

# Redirect HTTP → HTTPS
server {
    listen 80;
    server_name pipeline.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name pipeline.example.com;

    ssl_certificate     /etc/letsencrypt/live/pipeline.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/pipeline.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;

    add_header Strict-Transport-Security "max-age=63072000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    client_max_body_size 20m;

    # n8n UI + webhooks
    location / {
        proxy_pass         http://n8n_backend;
        proxy_http_version 1.1;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_set_header   Upgrade           $http_upgrade;
        proxy_set_header   Connection        "upgrade";
        proxy_read_timeout 120s;
    }

    # Direct agent access (optional; lock down if you prefer n8n-only)
    location /agent/ {
        auth_basic           "AI Agent";
        auth_basic_user_file /etc/nginx/.htpasswd;

        proxy_pass         http://agent_backend/;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
    }
}
```

Enable:

```bash
sudo ln -s /etc/nginx/sites-available/ai-agent-pipeline /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

Create the basic-auth user:

```bash
sudo apt install -y apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd ai_agent_user
```

---

## 4. Docker Compose for prod

Copy the repo to `/opt/ai-agent-pipeline`:

```bash
sudo mkdir -p /opt/ai-agent-pipeline
sudo chown $(id -u):$(id -g) /opt/ai-agent-pipeline
git clone https://github.com/samishekhalard/ai-agent-pipeline.git /opt/ai-agent-pipeline
cd /opt/ai-agent-pipeline
cp .env.example .env
```

Edit `.env`:

```env
POSTGRES_USER=pipeline
POSTGRES_PASSWORD=<strong password>
POSTGRES_DB=pipeline

USE_STUB_LLM=false
LLM_MODEL_PATH=/app/models/llama-3.2-1b.gguf

N8N_HOST=pipeline.example.com
TZ=Europe/London
LOG_LEVEL=INFO
```

Download the model:

```bash
pip install -U "huggingface_hub[cli]"
huggingface-cli download bartowski/Llama-3.2-1B-Instruct-GGUF \
  Llama-3.2-1B-Instruct-Q4_K_M.gguf --local-dir models --local-dir-use-symlinks False
mv models/Llama-3.2-1B-Instruct-Q4_K_M.gguf models/llama-3.2-1b.gguf
```

Boot:

```bash
docker compose up -d --build
docker compose ps
```

---

## 5. Systemd unit (auto-restart on boot)

`/etc/systemd/system/ai-agent-pipeline.service`:

```ini
[Unit]
Description=AI Agent Pipeline (docker compose)
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/ai-agent-pipeline
ExecStart=/usr/bin/docker compose up -d --build
ExecStop=/usr/bin/docker compose down

[Install]
WantedBy=multi-user.target
```

Enable:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ai-agent-pipeline
```

---

## 6. Backups

Postgres volume is the only stateful piece on the host. Nightly dump:

`/etc/cron.daily/ai-agent-pipeline-backup`:

```bash
#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR=/var/backups/ai-agent-pipeline
mkdir -p "$BACKUP_DIR"
docker compose -f /opt/ai-agent-pipeline/docker-compose.yml \
  exec -T postgres pg_dump -U pipeline pipeline \
  | gzip > "$BACKUP_DIR/pipeline-$(date +%F).sql.gz"
find "$BACKUP_DIR" -name 'pipeline-*.sql.gz' -mtime +14 -delete
```

```bash
sudo chmod +x /etc/cron.daily/ai-agent-pipeline-backup
```

---

## 7. Monitoring

Minimal viable monitoring — curl on a timer:

```
*/1 * * * * curl -fsS https://pipeline.example.com/agent/health || \
  curl -fsSX POST -d '{"text":"agent down"}' https://alert.example.com/webhook
```

For something more serious, scrape `/metrics` every 15 s and ship to
Grafana. A dashboard panel for each of `cache.hit_rate`,
`processing_time_ms`, and rate-limit 429s covers 95% of ops needs.

---

## 8. Hardening checklist

- [ ] Disable `/docs` and `/openapi.json` in prod (`FastAPI(docs_url=None)`)
  if you don't want the schema published.
- [ ] Change default `POSTGRES_PASSWORD`.
- [ ] Put n8n behind basic auth as well as TLS.
- [ ] Tighten `RATE_LIMIT_REQUESTS` if the pipeline is public.
- [ ] Bind Docker published ports to `127.0.0.1:` so only nginx sees them:
  ```yaml
  ports:
    - "127.0.0.1:8001:8001"
  ```
- [ ] Set `ENVIRONMENT=prod` so logs are tagged.

---

## 9. Scaling beyond one host

- **Agent:** stateless. Run N replicas behind nginx and round-robin.
  Cache and rate limiter are already shared (Redis).
- **Postgres:** managed service (RDS, Cloud SQL, Supabase). Swap the
  `DATABASE_URL`.
- **Redis:** managed (ElastiCache, Upstash, Redis Cloud). Swap the
  `REDIS_URL`.
- **n8n:** switch to the queue-mode deployment
  ([docs](https://docs.n8n.io/hosting/scaling/)). The workflow JSON in
  this repo is unchanged.
- **LLM:** extract `summarizer` into its own service if you want to
  pool GPUs. The `LocalLLMClient` interface is the boundary.
