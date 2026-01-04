# Claude Code Usage Tracker

A comprehensive system for tracking Claude Code API usage across multiple development containers with centralized collection, monitoring, and reporting.

## Overview

This project provides:

1. **Devcontainer Feature** - Easy integration into any devcontainer
2. **Collector Agent** - Lightweight Python agent that runs in each container
3. **Aggregation Server** - Centralized server for collecting and viewing usage data
4. **Web Dashboard** - Real-time visualization of usage statistics

## Quick Start

### 1. Add to Your Devcontainer

Simply add the feature to your `.devcontainer/devcontainer.json`:

```json
{
  "name": "My Project",
  "image": "mcr.microsoft.com/devcontainers/python:3.11",
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "http://host.docker.internal:8787/collect",
      "projectName": "my-project"
    }
  }
}
```

### 2. Start the Aggregation Server

```bash
# Using Docker Compose
docker-compose up -d claude-aggregator

# Or run directly
python3 claude_aggregation_server.py --port 8787
```

### 3. View Your Usage

Open http://localhost:8787 in your browser to see the dashboard.

## Installation Methods

### Method 1: Devcontainer Feature (Recommended)

See [Feature Documentation](src/claude-usage-tracker/README.md) for detailed configuration options.

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "http://host.docker.internal:8787/collect",
      "projectName": "auto",
      "collectionInterval": "300",
      "enabled": true
    }
  }
}
```

### Method 2: Manual Installation

```bash
# Copy the collector agent
curl -o /usr/local/bin/claude-collector \
  https://raw.githubusercontent.com/yhsung-org/claude-code-usage-tracker/main/claude_collector_agent.py

chmod +x /usr/local/bin/claude-collector

# Run in daemon mode
claude-collector --daemon &
```

### Method 3: Docker Compose

```yaml
services:
  dev:
    image: your-dev-image
    volumes:
      - ./claude_collector_agent.py:/usr/local/bin/claude-collector
    environment:
      - CLAUDE_COLLECTOR_ENDPOINT=http://aggregator:8787/collect
      - PROJECT_NAME=my-project
```

## Architecture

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
```

## Features

- **Zero Configuration** - Auto-detects project name from git repository
- **Offline Support** - Caches data locally when endpoint is unavailable
- **Multi-Project** - Track usage across multiple projects and containers
- **Lightweight** - Minimal resource usage and overhead
- **Secure** - Optional API key authentication
- **Flexible** - Works with any devcontainer setup

## Configuration Options

### Feature Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `collectorEndpoint` | string | `http://host.docker.internal:8787/collect` | Server endpoint URL |
| `projectName` | string | `auto` | Project identifier |
| `collectionInterval` | string | `300` | Collection interval (seconds) |
| `apiKey` | string | `""` | Authentication key (optional) |
| `enabled` | boolean | `true` | Enable/disable collector |
| `offlineMode` | boolean | `false` | Enable offline caching |
| `autoStart` | boolean | `true` | Auto-start on container startup |

### Environment Variables

The collector agent respects these environment variables:

- `CLAUDE_COLLECTOR_ENDPOINT` - Server endpoint
- `CLAUDE_COLLECTION_INTERVAL` - Collection interval
- `CLAUDE_COLLECTOR_KEY` - API key
- `CLAUDE_COLLECTOR_ENABLED` - Enable/disable
- `CLAUDE_COLLECTOR_OFFLINE` - Offline mode
- `PROJECT_NAME` - Project identifier
- `DEVCONTAINER_NAME` - Container name

## Server Deployment

### Local Development

```bash
python3 claude_aggregation_server.py --port 8787
```

### Docker

```bash
docker-compose up -d
```

### Production

```bash
# With authentication
python3 claude_aggregation_server.py \
  --port 443 \
  --api-key YOUR_SECRET_KEY \
  --database /data/claude_usage.db
```

See [SETUP_GUIDE.md](SETUP_GUIDE.md) for advanced deployment options including Kubernetes, cloud platforms, and multi-region setups.

## Usage Commands

### Collector Agent

```bash
# Run collection once
claude-collector --once

# Run as daemon
claude-collector --daemon

# Start in background
start-claude-collector

# Custom config
claude-collector --config /path/to/config.json

# Custom endpoint
claude-collector --endpoint https://my-server.com/collect
```

### Aggregation Server

```bash
# Basic start
python3 claude_aggregation_server.py

# With options
python3 claude_aggregation_server.py \
  --port 8787 \
  --database ./usage.db \
  --api-key SECRET_KEY

# Export data
curl http://localhost:8787/export > usage_data.json

# View stats
curl http://localhost:8787/stats
```

## Publishing the Feature

### Prerequisites

1. Create a GitHub repository for this project
2. Enable GitHub Packages for the repository

### Publishing Steps

1. Push your code to the `main` branch:

```bash
git add .
git commit -m "Initial devcontainer feature"
git push origin main
```

2. The GitHub Action will automatically:
   - Build the feature
   - Publish to `ghcr.io/yuehhsung/claude-code-usage-tracker`
   - Generate documentation

3. Users can then reference it in their devcontainers:

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {}
  }
}
```

### Manual Publishing

```bash
# Build and publish manually
npx @devcontainers/cli features publish \
  --registry ghcr.io \
  --namespace yhsung/claude-code-usage-tracker \
  ./src
```

## Project Structure

```
claude-code-usage-tracker/
├── src/
│   └── claude-usage-tracker/           # Devcontainer feature
│       ├── devcontainer-feature.json   # Feature metadata
│       ├── install.sh                  # Installation script
│       └── README.md                   # Feature documentation
├── .github/
│   └── workflows/
│       └── release.yml                 # Auto-publish workflow
├── claude_collector_agent.py           # Standalone collector
├── claude_aggregation_server.py        # Aggregation server
├── minimal_collector.py                # Minimal example
├── docker-compose.yml                  # Docker setup
├── example.devcontainer.json           # Example config
├── setup.sh                            # Setup script
├── SETUP_GUIDE.md                      # Detailed guide
├── LICENSE                             # Apache 2.0
└── README.md                           # This file
```

## Examples

### Basic Usage

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {}
  }
}
```

### Production Setup

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "https://usage-tracker.company.com/collect",
      "projectName": "${localWorkspaceFolderBasename}",
      "apiKey": "${localEnv:CLAUDE_COLLECTOR_API_KEY}",
      "collectionInterval": "600",
      "offlineMode": true
    }
  }
}
```

### Team Server

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "http://team-server.internal:8787/collect",
      "projectName": "team-project",
      "enabled": true
    }
  }
}
```

## Troubleshooting

### Feature Not Installing

Check the devcontainer build logs:

```bash
# Rebuild without cache
Dev Containers: Rebuild Container Without Cache
```

### Collector Not Running

```bash
# Check if running
ps aux | grep claude-collector

# View logs
cat /tmp/claude-collector.log

# Restart
start-claude-collector
```

### Data Not Appearing

```bash
# Test connectivity
curl -X POST http://your-endpoint/collect \
  -H "Content-Type: application/json" \
  -d '{"test": true}'

# Run manual collection
claude-collector --once
```

## Security

- Use HTTPS endpoints in production
- Store API keys in environment variables
- Enable authentication on the aggregation server
- Use network isolation when possible
- Implement data retention policies

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## License

Apache License 2.0 - see [LICENSE](LICENSE) for details.

Copyright 2026 yhsung

## Support

- [GitHub Issues](https://github.com/yhsung/claude-code-usage-tracker/issues)
- [Documentation](SETUP_GUIDE.md)
- [Feature README](src/claude-usage-tracker/README.md)

## Roadmap

- [ ] Prometheus metrics export
- [ ] Grafana dashboard templates
- [ ] Cost estimation and budgeting
- [ ] Webhook notifications
- [ ] Multi-region support
- [ ] Advanced analytics and reporting
- [ ] VS Code extension integration
