# Claude Usage Collection System for Multiple Devcontainers

This system provides efficient, centralized collection of Claude API token usage across multiple development containers.

## Architecture Overview

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  DevContainer 1 │     │  DevContainer 2 │     │  DevContainer N │
│  ┌───────────┐  │     │  ┌───────────┐  │     │  ┌───────────┐  │
│  │ Collector │  │     │  │ Collector │  │     │  │ Collector │  │
│  │   Agent   │  │     │  │   Agent   │  │     │  │   Agent   │  │
│  └─────┬─────┘  │     │  └─────┬─────┘  │     │  └─────┬─────┘  │
└────────┼────────┘     └────────┼────────┘     └────────┼────────┘
         │                       │                       │
         └───────────┬───────────┴───────────────────────┘
                     │ HTTP POST /collect
                     ▼
         ┌───────────────────────┐
         │  Aggregation Server   │
         │  ┌─────────────────┐  │
         │  │   SQLite DB     │  │
         │  └─────────────────┘  │
         │  ┌─────────────────┐  │
         │  │  Web Dashboard  │  │
         │  └─────────────────┘  │
         └───────────────────────┘
                     │
                     ▼
         ┌───────────────────────┐
         │   Statistics Export   │
         │  (for visualization)  │
         └───────────────────────┘
```

## Quick Start

### 1. Start the Aggregation Server

```bash
# Using Docker Compose (recommended)
docker-compose up -d claude-aggregator

# Or run directly
python3 claude_aggregation_server.py --port 8787
```

Access the dashboard at: http://localhost:8787

### 2. Install Collector in Devcontainers

Choose one of these methods:

#### Method A: Add to existing devcontainer.json

```json
{
  "name": "My Project",
  // ... existing config ...
  
  "onCreateCommand": "curl -sSL https://your-server.com/install-collector.sh | bash",
  "postStartCommand": "claude-collector --daemon &",
  
  "remoteEnv": {
    "CLAUDE_COLLECTOR_ENDPOINT": "http://host.docker.internal:8787/collect",
    "PROJECT_NAME": "${localWorkspaceFolderBasename}"
  }
}
```

#### Method B: Use Docker Compose

```yaml
services:
  dev:
    image: your-dev-image
    volumes:
      - ./claude_collector_agent.py:/usr/local/bin/claude-collector
    environment:
      - CLAUDE_COLLECTOR_ENDPOINT=http://aggregator:8787/collect
      - PROJECT_NAME=my-project
    command: |
      bash -c "
        chmod +x /usr/local/bin/claude-collector
        python /usr/local/bin/claude-collector --daemon &
        # Your normal dev command
      "
```

#### Method C: Global Installation

Add to your Dockerfile:

```dockerfile
# Install Claude collector
COPY claude_collector_agent.py /usr/local/bin/claude-collector
RUN chmod +x /usr/local/bin/claude-collector

# Set as entrypoint wrapper
COPY entrypoint.sh /usr/local/bin/
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
```

## Configuration Options

### Collector Agent Environment Variables

- `CLAUDE_COLLECTOR_ENDPOINT`: Server endpoint (default: http://localhost:8787/collect)
- `CLAUDE_COLLECTION_INTERVAL`: Collection interval in seconds (default: 300)
- `CLAUDE_COLLECTOR_KEY`: API key for authentication (optional)
- `CLAUDE_COLLECTOR_ENABLED`: Enable/disable collector (default: true)
- `PROJECT_NAME`: Project identifier (auto-detected from git/folder)
- `DEVCONTAINER_NAME`: Container name (optional)
- `CLAUDE_COLLECTOR_OFFLINE`: Enable offline mode (default: false)

### Server Configuration

```bash
# With authentication
python claude_aggregation_server.py --api-key YOUR_SECRET_KEY

# Custom database location
python claude_aggregation_server.py --database /path/to/claude_usage.db

# Different port
python claude_aggregation_server.py --port 9090
```

## Deployment Strategies

### 1. Local Development (Single Machine)

Perfect for individual developers:

```bash
# Start server locally
python3 claude_aggregation_server.py &

# Configure devcontainers to use localhost
CLAUDE_COLLECTOR_ENDPOINT=http://host.docker.internal:8787/collect
```

### 2. Team Server (Shared Infrastructure)

Deploy on a shared server:

```yaml
# docker-compose.prod.yml
services:
  aggregator:
    image: python:3.11-slim
    ports:
      - "443:443"
    volumes:
      - /data/claude:/data
    environment:
      - API_KEY_FILE=/run/secrets/api_key
    secrets:
      - api_key
    deploy:
      replicas: 1
      restart_policy:
        condition: any
```

### 3. Cloud Deployment

Deploy to cloud platforms:

```bash
# Google Cloud Run
gcloud run deploy claude-aggregator \
  --image gcr.io/your-project/claude-aggregator \
  --port 8787 \
  --allow-unauthenticated

# AWS ECS
aws ecs create-service \
  --service-name claude-aggregator \
  --task-definition claude-aggregator:1
```

### 4. Kubernetes Deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: claude-aggregator
spec:
  replicas: 1
  selector:
    matchLabels:
      app: claude-aggregator
  template:
    metadata:
      labels:
        app: claude-aggregator
    spec:
      containers:
      - name: aggregator
        image: your-registry/claude-aggregator:latest
        ports:
        - containerPort: 8787
        volumeMounts:
        - name: data
          mountPath: /data
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: claude-data
```

## Advanced Features

### 1. Offline Mode

For containers without network access:

```bash
# Enable offline mode
export CLAUDE_COLLECTOR_OFFLINE=true

# Manually sync data later
claude-collector --sync-offline --endpoint https://your-server.com/collect
```

### 2. Custom Log Parsers

Add support for your log format:

```python
# In claude_collector_agent.py
def parse_custom_logs(self, log_file: Path, usage_data: Dict):
    """Parse your custom log format"""
    with open(log_file, 'r') as f:
        for line in f:
            # Your parsing logic
            match = re.search(r'tokens=(\d+)', line)
            if match:
                usage_data['total_tokens'] += int(match.group(1))
```

### 3. Webhook Notifications

Get notified of high usage:

```python
# In aggregation server
def check_usage_limits(self, usage_data: Dict):
    if usage_data['total_tokens'] > 1_000_000:
        requests.post(webhook_url, json={
            'text': f"High token usage in {usage_data['project_name']}"
        })
```

### 4. Multi-Region Setup

```yaml
# docker-compose.multi-region.yml
services:
  aggregator-us:
    extends:
      service: claude-aggregator
    environment:
      - REGION=us-west-2
  
  aggregator-eu:
    extends:
      service: claude-aggregator
    environment:
      - REGION=eu-central-1
  
  sync-service:
    image: your-sync-service
    environment:
      - REGIONS=us-west-2,eu-central-1
```

## Monitoring & Alerts

### Prometheus Metrics

Add to aggregation server:

```python
from prometheus_client import Counter, Gauge, generate_latest

tokens_total = Counter('claude_tokens_total', 'Total tokens used')
active_containers = Gauge('claude_active_containers', 'Number of active containers')

# Expose /metrics endpoint
```

### Grafana Dashboard

Import the provided dashboard:

```json
{
  "dashboard": {
    "title": "Claude Usage Metrics",
    "panels": [
      {
        "title": "Token Usage",
        "targets": [
          {
            "expr": "rate(claude_tokens_total[5m])"
          }
        ]
      }
    ]
  }
}
```

## Troubleshooting

### Collector Not Starting

```bash
# Check if collector is running
ps aux | grep claude-collector

# View logs
tail -f /var/log/claude-collector.log

# Test connectivity
curl -X POST http://your-server:8787/collect \
  -H "Content-Type: application/json" \
  -d '{"test": true}'
```

### Missing Data

```bash
# Check collector configuration
claude-collector --once --debug

# Verify log paths exist
claude-collector --list-logs

# Force collection
claude-collector --force-collect
```

### Server Issues

```bash
# Check database integrity
sqlite3 claude_usage.db "PRAGMA integrity_check;"

# Export and reimport data
python claude_aggregation_server.py --export > backup.json
python claude_aggregation_server.py --import backup.json
```

## Security Best Practices

1. **Use API Keys**: Always use authentication in production
2. **HTTPS**: Use TLS for collector endpoints
3. **Network Isolation**: Use private networks when possible
4. **Data Retention**: Implement automatic cleanup of old data
5. **Access Control**: Restrict dashboard access

```bash
# Generate secure API key
openssl rand -hex 32

# Configure nginx with basic auth
htpasswd -c /etc/nginx/.htpasswd admin

# Use environment secrets
docker secret create claude_api_key api_key.txt
```

## Integration Examples

### VS Code Extension

Create a VS Code extension for real-time monitoring:

```typescript
// extension.ts
export function activate(context: vscode.ExtensionContext) {
    const statusBar = vscode.window.createStatusBarItem();
    
    setInterval(async () => {
        const usage = await fetchUsage();
        statusBar.text = `Claude: ${usage.today_tokens} tokens`;
        statusBar.show();
    }, 60000);
}
```

### CI/CD Integration

Add to your pipeline:

```yaml
# .github/workflows/usage-check.yml
- name: Check Claude Usage
  run: |
    USAGE=$(curl -s http://aggregator/stats | jq .total_tokens)
    if [ $USAGE -gt 10000000 ]; then
      echo "::warning::High token usage detected"
    fi
```

## Next Steps

1. **Visualization**: Use the exported data with `claude_usage_stats.py`:
   ```bash
   curl http://localhost:8787/export -o my_usage.json
   ./claude_usage_stats.py -f my_usage.json
   ```

2. **Automation**: Set up automated reports:
   ```bash
   # Daily usage report
   0 9 * * * /usr/local/bin/generate_usage_report.sh
   ```

3. **Cost Tracking**: Add pricing calculations:
   ```python
   cost = (tokens / 1_000_000) * 0.015  # Example pricing
   ```

Remember to adjust the configuration based on your specific needs and infrastructure!
