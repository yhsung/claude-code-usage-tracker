# Claude Code Usage Tracker

Automatically track and monitor Claude Code API usage across your development containers with centralized collection and reporting.

## Features

- Automatic usage tracking in devcontainers
- Centralized data collection via HTTP endpoint
- Offline mode with automatic sync when connection is restored
- Minimal performance overhead
- Easy integration with existing devcontainer setups
- Support for multiple projects and containers

## Usage

Add this feature to your `devcontainer.json`:

```json
{
  "name": "My Project",
  "image": "mcr.microsoft.com/devcontainers/python:3.11",
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "http://host.docker.internal:8787/collect",
      "projectName": "my-awesome-project",
      "enabled": true
    }
  }
}
```

## Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `collectorEndpoint` | string | `http://host.docker.internal:8787/collect` | The endpoint URL where usage data will be sent |
| `projectName` | string | `auto` | Project name for tracking (auto-detects from git/folder if 'auto') |
| `collectionInterval` | string | `300` | Collection interval in seconds |
| `apiKey` | string | `""` | API key for authentication (optional) |
| `enabled` | boolean | `true` | Enable or disable the usage collector |
| `offlineMode` | boolean | `false` | Cache data locally when endpoint is unavailable |
| `autoStart` | boolean | `true` | Automatically start the collector daemon on startup |

## Examples

### Basic Setup

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {}
  }
}
```

### With Custom Endpoint

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "https://my-server.com/collect",
      "projectName": "my-project",
      "apiKey": "${localEnv:CLAUDE_COLLECTOR_API_KEY}"
    }
  }
}
```

### With Offline Mode

```json
{
  "features": {
    "ghcr.io/yhsung/claude-code-usage-tracker/claude-usage-tracker:1": {
      "collectorEndpoint": "http://aggregator.internal:8787/collect",
      "offlineMode": true,
      "collectionInterval": "600"
    }
  }
}
```

## Setting Up the Aggregation Server

Before using this feature, you need to run the aggregation server that collects usage data:

### Using Docker Compose

```bash
# Clone the repository
git clone https://github.com/yhsung/claude-code-usage-tracker.git
cd claude-code-usage-tracker

# Start the aggregation server
docker-compose up -d claude-aggregator

# Access dashboard at http://localhost:8787
```

### Running Locally

```bash
# Install dependencies
pip install requests flask

# Run the server
python3 claude_aggregation_server.py --port 8787

# Access dashboard at http://localhost:8787
```

## Manual Commands

Once installed in your devcontainer, you can use these commands:

```bash
# Run collection once
claude-collector --once

# Run as daemon
claude-collector --daemon

# Start in background
start-claude-collector
```

## How It Works

1. The feature installs a lightweight Python agent in your devcontainer
2. The agent monitors Claude Code usage logs at regular intervals
3. Usage data is sent to your configured aggregation endpoint
4. If offline mode is enabled, data is cached locally and synced when connection is available
5. View aggregated statistics via the web dashboard

## Security

- Use HTTPS endpoints in production
- Store API keys in environment variables, not in `devcontainer.json`
- Consider network isolation for the aggregation server
- Enable authentication on the aggregation server

## Troubleshooting

### Collector Not Starting

Check if the collector is running:

```bash
ps aux | grep claude-collector
```

View logs:

```bash
cat /tmp/claude-collector.log
```

### Data Not Being Sent

Test connectivity to the endpoint:

```bash
curl -X POST http://your-endpoint/collect \
  -H "Content-Type: application/json" \
  -d '{"test": true}'
```

### Manual Collection

Run collection manually with debug output:

```bash
claude-collector --once
```

## Contributing

Issues and pull requests are welcome at [github.com/yhsung/claude-code-usage-tracker](https://github.com/yhsung/claude-code-usage-tracker)

## License

Apache License 2.0 - see [LICENSE](https://github.com/yhsung/claude-code-usage-tracker/blob/main/LICENSE)
