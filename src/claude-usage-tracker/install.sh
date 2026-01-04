#!/bin/bash
set -e

# Claude Code Usage Tracker Feature Installation Script
# This script installs the usage collector agent in a devcontainer

echo "Installing Claude Code Usage Tracker v1.0.1..."

# Get feature options from environment variables
COLLECTOR_ENDPOINT="${COLLECTORENDPOINT:-http://host.docker.internal:8080/collect}"
PROJECT_NAME="${PROJECTNAME:-auto}"
COLLECTION_INTERVAL="${COLLECTIONINTERVAL:-300}"
API_KEY="${APIKEY:-}"
ENABLED="${ENABLED:-true}"
OFFLINE_MODE="${OFFLINEMODE:-false}"
AUTO_START="${AUTOSTART:-true}"

# Install dependencies
if command -v apt-get &> /dev/null; then
    echo "Installing dependencies via apt-get..."
    apt-get update
    # Install python3, pip, and requests (preferred via apt to avoid PEP 668 issues)
    apt-get install -y python3 python3-pip python3-requests
elif command -v apk &> /dev/null; then
    echo "Installing dependencies via apk..."
    apk add --no-cache python3 py3-pip py3-requests
fi

# Fallback: Install requests via pip if not available
if ! python3 -c "import requests" &> /dev/null; then
    echo "Installing requests via pip..."
    if command -v python3 &> /dev/null; then
        # Try with break-system-packages for newer pip/ubuntu, fallback to normal
        python3 -m pip install --no-cache-dir requests --break-system-packages 2>/dev/null || python3 -m pip install --no-cache-dir requests
    else
        echo "Error: Python 3 is required but not found."
        exit 1
    fi
fi

# Create installation directory
INSTALL_DIR="/usr/local/lib/claude-usage-tracker"
mkdir -p "$INSTALL_DIR"

# Download or copy the collector agent
echo "Installing collector agent..."
cat > "$INSTALL_DIR/claude_collector_agent.py" << 'COLLECTOR_SCRIPT'
#!/usr/bin/env python3
"""
Claude Token Usage Collector Agent
Lightweight agent that monitors and reports Claude API usage from devcontainers
"""

__version__ = "1.0.1"

import os
import json
import time
import socket
import hashlib
import requests
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
import subprocess
import sys

class UsageCollector:
    def __init__(self, config_path: str = "~/.claude_collector.json"):
        self.config_path = Path(config_path).expanduser()
        self.config = self.load_config()
        self.container_id = self.get_container_id()
        self.hostname = socket.gethostname()

    def load_config(self) -> Dict:
        """Load or create configuration"""
        default_config = {
            "collector_endpoint": os.environ.get("CLAUDE_COLLECTOR_ENDPOINT", "http://localhost:8080/collect"),
            "api_key": os.environ.get("CLAUDE_COLLECTOR_KEY", ""),
            "collection_interval": int(os.environ.get("CLAUDE_COLLECTION_INTERVAL", "300")),
            "log_paths": [
                "~/.claude/logs",
                "~/.local/share/claude",
                "/tmp/claude_logs",
                "~/.config/claude/logs",
                "~/.claude-code/logs",
                "~/.local/state/claude-code"
            ],
            "enabled": os.environ.get("CLAUDE_COLLECTOR_ENABLED", "true").lower() == "true",
            "container_name": os.environ.get("DEVCONTAINER_NAME", "unknown"),
            "project_name": os.environ.get("PROJECT_NAME", self.detect_project_name()),
            "offline_mode": os.environ.get("CLAUDE_COLLECTOR_OFFLINE", "false").lower() == "true",
            "offline_storage": "~/.claude_usage_cache"
        }

        if self.config_path.exists():
            try:
                with open(self.config_path, 'r') as f:
                    loaded = json.load(f)
                    default_config.update(loaded)
            except:
                pass

        return default_config

    def detect_project_name(self) -> str:
        """Try to detect project name from various sources"""
        try:
            result = subprocess.run(
                ["git", "config", "--get", "remote.origin.url"],
                capture_output=True, text=True, check=True
            )
            url = result.stdout.strip()
            if url:
                return url.split('/')[-1].replace('.git', '')
        except:
            pass

        workspace = os.environ.get("WORKSPACE_FOLDER", os.getcwd())
        return Path(workspace).name

    def get_container_id(self) -> str:
        """Get container ID or generate unique identifier"""
        try:
            with open('/proc/self/cgroup', 'r') as f:
                for line in f:
                    if 'docker' in line:
                        return line.split('/')[-1].strip()[:12]
        except:
            pass

        container_id = os.environ.get('HOSTNAME', '')
        if container_id:
            return container_id

        try:
            unique_str = f"{socket.gethostname()}-{os.getlogin()}-{os.getcwd()}"
        except:
            unique_str = f"{socket.gethostname()}-{os.getuid()}-{os.getcwd()}"
        return hashlib.md5(unique_str.encode()).hexdigest()[:12]

    def find_usage_logs(self) -> list:
        """Find Claude usage logs in various locations"""
        logs = []

        for log_path in self.config['log_paths']:
            path = Path(log_path).expanduser()
            if path.exists():
                for pattern in ['*.log', '*.json', 'claude_*.txt', 'usage_*.json']:
                    logs.extend(path.glob(pattern))

        return logs

    def parse_usage_from_logs(self, log_files: list) -> Dict:
        """Parse usage data from log files"""
        usage_data = {
            "sessions": [],
            "total_tokens": 0,
            "total_requests": 0,
            "models_used": {},
            "timestamps": []
        }

        for log_file in log_files:
            try:
                if log_file.suffix == '.json':
                    self.parse_json_log(log_file, usage_data)
                else:
                    self.parse_text_log(log_file, usage_data)
            except Exception as e:
                pass

        return usage_data

    def parse_json_log(self, log_file: Path, usage_data: Dict):
        """Parse JSON formatted logs"""
        with open(log_file, 'r') as f:
            try:
                data = json.load(f)
                if isinstance(data, list):
                    for entry in data:
                        self.process_log_entry(entry, usage_data)
                else:
                    self.process_log_entry(data, usage_data)
            except json.JSONDecodeError:
                f.seek(0)
                for line in f:
                    try:
                        entry = json.loads(line.strip())
                        self.process_log_entry(entry, usage_data)
                    except:
                        pass

    def parse_text_log(self, log_file: Path, usage_data: Dict):
        """Parse text formatted logs"""
        pass

    def process_log_entry(self, entry: Dict, usage_data: Dict):
        """Process a single log entry"""
        tokens = entry.get('tokens', entry.get('usage', {}).get('total_tokens', 0))
        model = entry.get('model', 'unknown')
        timestamp = entry.get('timestamp', entry.get('created_at'))

        if tokens:
            usage_data['total_tokens'] += int(tokens)
            usage_data['total_requests'] += 1

        if model:
            usage_data['models_used'][model] = usage_data['models_used'].get(model, 0) + 1

        if timestamp:
            usage_data['timestamps'].append(timestamp)

    def collect_current_usage(self) -> Dict:
        """Collect current usage data from the container"""
        log_files = self.find_usage_logs()
        usage_data = self.parse_usage_from_logs(log_files)

        usage_data['container_id'] = self.container_id
        usage_data['hostname'] = self.hostname
        usage_data['project_name'] = self.config['project_name']
        usage_data['container_name'] = self.config['container_name']
        usage_data['timestamp'] = datetime.now().isoformat()
        usage_data['collection_time'] = time.time()

        return usage_data

    def send_usage_data(self, usage_data: Dict) -> bool:
        """Send usage data to collector endpoint"""
        if self.config['offline_mode']:
            return self.save_offline(usage_data)

        try:
            headers = {
                'Content-Type': 'application/json',
                'X-Container-ID': self.container_id,
                'X-Project-Name': self.config['project_name']
            }

            if self.config['api_key']:
                headers['Authorization'] = f"Bearer {self.config['api_key']}"

            response = requests.post(
                self.config['collector_endpoint'],
                json=usage_data,
                headers=headers,
                timeout=10
            )

            return response.status_code == 200
        except Exception as e:
            return self.save_offline(usage_data)

    def save_offline(self, usage_data: Dict) -> bool:
        """Save usage data offline for later sync"""
        cache_dir = Path(self.config['offline_storage']).expanduser()
        cache_dir.mkdir(exist_ok=True)

        filename = f"usage_{self.container_id}_{int(time.time())}.json"
        cache_file = cache_dir / filename

        try:
            with open(cache_file, 'w') as f:
                json.dump(usage_data, f, indent=2)
            return True
        except Exception as e:
            return False

    def sync_offline_data(self):
        """Sync offline data when connection is available"""
        if self.config['offline_mode']:
            return

        cache_dir = Path(self.config['offline_storage']).expanduser()
        if not cache_dir.exists():
            return

        for cache_file in cache_dir.glob("usage_*.json"):
            try:
                with open(cache_file, 'r') as f:
                    usage_data = json.load(f)

                if self.send_usage_data(usage_data):
                    cache_file.unlink()
            except:
                pass

    def run_once(self):
        """Run collection once"""
        if not self.config['enabled']:
            return

        usage_data = self.collect_current_usage()
        self.send_usage_data(usage_data)
        self.sync_offline_data()

    def run_daemon(self):
        """Run as a daemon, collecting periodically"""
        while True:
            try:
                self.run_once()
            except KeyboardInterrupt:
                break
            except Exception as e:
                pass

            time.sleep(self.config['collection_interval'])

def main():
    import argparse

    parser = argparse.ArgumentParser(description='Claude Token Usage Collector Agent')
    parser.add_argument('--once', action='store_true', help='Run once and exit')
    parser.add_argument('--daemon', action='store_true', help='Run as daemon')
    parser.add_argument('--config', help='Path to config file', default='~/.claude_collector.json')

    args = parser.parse_args()
    collector = UsageCollector(args.config)

    if args.daemon:
        collector.run_daemon()
    else:
        collector.run_once()

if __name__ == '__main__':
    main()
COLLECTOR_SCRIPT

chmod +x "$INSTALL_DIR/claude_collector_agent.py"

# Create wrapper script
cat > /usr/local/bin/claude-collector << 'WRAPPER_SCRIPT'
#!/bin/bash
exec python3 /usr/local/lib/claude-usage-tracker/claude_collector_agent.py "$@"
WRAPPER_SCRIPT

chmod +x /usr/local/bin/claude-collector

# Create systemd service file for daemon mode (if systemd is available)
if command -v systemctl &> /dev/null; then
    cat > /etc/systemd/system/claude-collector.service << SERVICE_FILE
[Unit]
Description=Claude Code Usage Collector
After=network.target

[Service]
Type=simple
ExecStart=/usr/local/bin/claude-collector --daemon
Restart=on-failure
Environment="CLAUDE_COLLECTOR_ENDPOINT=${COLLECTOR_ENDPOINT}"
Environment="PROJECT_NAME=${PROJECT_NAME}"
Environment="CLAUDE_COLLECTION_INTERVAL=${COLLECTION_INTERVAL}"
Environment="CLAUDE_COLLECTOR_KEY=${API_KEY}"
Environment="CLAUDE_COLLECTOR_ENABLED=${ENABLED}"
Environment="CLAUDE_COLLECTOR_OFFLINE=${OFFLINE_MODE}"

[Install]
WantedBy=multi-user.target
SERVICE_FILE

    systemctl daemon-reload
fi

# Create startup script for non-systemd environments
cat > /usr/local/bin/start-claude-collector << 'START_SCRIPT'
#!/bin/bash
# Start Claude collector in the background
if [ "${CLAUDE_COLLECTOR_ENABLED:-true}" = "true" ]; then
    nohup /usr/local/bin/claude-collector --daemon > /tmp/claude-collector.log 2>&1 &
    echo $! > /tmp/claude-collector.pid
fi
START_SCRIPT

chmod +x /usr/local/bin/start-claude-collector

# Auto-start if enabled
if [ "$AUTO_START" = "true" ] && [ "$ENABLED" = "true" ]; then
    echo "Configuring auto-start..."

    # Try to use systemd if available
    if command -v systemctl &> /dev/null; then
        systemctl enable claude-collector.service 2>/dev/null || true
    fi

    # Add to shell profile for fallback
    PROFILE_SCRIPT="/etc/profile.d/claude-collector.sh"
    cat > "$PROFILE_SCRIPT" << 'PROFILE_EOF'
# Auto-start Claude Code Usage Collector
if [ ! -f /tmp/claude-collector.pid ] || ! ps -p $(cat /tmp/claude-collector.pid 2>/dev/null) > /dev/null 2>&1; then
    /usr/local/bin/start-claude-collector
fi
PROFILE_EOF
    chmod +x "$PROFILE_SCRIPT"
fi

# Set environment variables for the container
cat >> /etc/environment << ENV_EOF
CLAUDE_COLLECTOR_ENDPOINT=${COLLECTOR_ENDPOINT}
PROJECT_NAME=${PROJECT_NAME}
CLAUDE_COLLECTION_INTERVAL=${COLLECTION_INTERVAL}
CLAUDE_COLLECTOR_ENABLED=${ENABLED}
CLAUDE_COLLECTOR_OFFLINE=${OFFLINE_MODE}
ENV_EOF

if [ -n "$API_KEY" ]; then
    echo "CLAUDE_COLLECTOR_KEY=${API_KEY}" >> /etc/environment
fi

echo "Claude Code Usage Tracker installed successfully!"
echo "Collector endpoint: ${COLLECTOR_ENDPOINT}"
echo "Collection interval: ${COLLECTION_INTERVAL}s"
echo "Enabled: ${ENABLED}"
echo ""
echo "Commands:"
echo "  claude-collector --once    # Run collection once"
echo "  claude-collector --daemon  # Run as daemon"
echo "  start-claude-collector     # Start in background"
