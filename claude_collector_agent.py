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
        
    def detect_devcontainer(self) -> bool:
        """Detect if running inside a devcontainer"""
        # Check for devcontainer-specific environment variables
        if os.environ.get("REMOTE_CONTAINERS") or os.environ.get("CODESPACES"):
            return True

        # Check for .devcontainer marker file
        if Path("/.devcontainer-marker").exists() or Path("/workspaces").exists():
            return True

        # Check if running in Docker/container
        try:
            with open('/proc/1/cgroup', 'r') as f:
                content = f.read()
                if 'docker' in content or 'containerd' in content:
                    return True
        except:
            pass

        return False

    def get_default_endpoint(self) -> str:
        """Get default collector endpoint based on environment"""
        if self.detect_devcontainer():
            # In devcontainer, use host.docker.internal to reach host machine
            return "http://host.docker.internal:8787/collect"
        else:
            # On local machine, use localhost
            return "http://localhost:8787/collect"

    def load_config(self) -> Dict:
        """Load or create configuration"""
        default_config = {
            "collector_endpoint": os.environ.get("CLAUDE_COLLECTOR_ENDPOINT", self.get_default_endpoint()),
            "api_key": os.environ.get("CLAUDE_COLLECTOR_KEY", ""),
            "collection_interval": int(os.environ.get("CLAUDE_COLLECTION_INTERVAL", "300")),  # 5 minutes
            "log_paths": [
                "~/.claude/logs",
                "~/.local/share/claude",
                "/tmp/claude_logs",
                "~/.config/claude/logs"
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
        # Check git repository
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
        
        # Check workspace folder
        workspace = os.environ.get("WORKSPACE_FOLDER", os.getcwd())
        return Path(workspace).name
    
    def get_container_id(self) -> str:
        """Get container ID or generate unique identifier"""
        # Try to get Docker container ID
        try:
            with open('/proc/self/cgroup', 'r') as f:
                for line in f:
                    if 'docker' in line:
                        return line.split('/')[-1].strip()[:12]
        except:
            pass
        
        # Try to get from environment
        container_id = os.environ.get('HOSTNAME', '')
        if container_id:
            return container_id
        
        # Generate based on hostname and user
        unique_str = f"{socket.gethostname()}-{os.getlogin()}-{os.getcwd()}"
        return hashlib.md5(unique_str.encode()).hexdigest()[:12]
    
    def find_usage_logs(self) -> list:
        """Find Claude usage logs in various locations"""
        logs = []
        
        for log_path in self.config['log_paths']:
            path = Path(log_path).expanduser()
            if path.exists():
                # Look for various log formats
                for pattern in ['*.log', '*.json', 'claude_*.txt', 'usage_*.json']:
                    logs.extend(path.glob(pattern))
        
        # Also check Claude Code specific locations
        claude_code_logs = [
            "~/.claude-code/logs",
            "~/.local/state/claude-code",
            "/tmp/claude-code"
        ]
        
        for log_path in claude_code_logs:
            path = Path(log_path).expanduser()
            if path.exists():
                logs.extend(path.rglob("*.log"))
        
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
                # Try to determine log format
                if log_file.suffix == '.json':
                    self.parse_json_log(log_file, usage_data)
                else:
                    self.parse_text_log(log_file, usage_data)
            except Exception as e:
                print(f"Error parsing {log_file}: {e}")
        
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
                # Try line-by-line JSON
                f.seek(0)
                for line in f:
                    try:
                        entry = json.loads(line.strip())
                        self.process_log_entry(entry, usage_data)
                    except:
                        pass
    
    def parse_text_log(self, log_file: Path, usage_data: Dict):
        """Parse text formatted logs looking for token usage patterns"""
        patterns = [
            r"tokens[:\s]+(\d+)",
            r"usage[:\s]+(\d+)",
            r"model[:\s]+([^\s]+)",
            r"claude[^\s]*\s+(\d+)\s+tokens",
        ]
        
        with open(log_file, 'r') as f:
            content = f.read()
            # Add parsing logic based on your log format
    
    def process_log_entry(self, entry: Dict, usage_data: Dict):
        """Process a single log entry"""
        # Extract relevant fields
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
        
        # Add metadata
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
            print(f"Failed to send usage data: {e}")
            # Fall back to offline mode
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
            print(f"Failed to save offline: {e}")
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
                    cache_file.unlink()  # Remove after successful send
            except:
                pass
    
    def run_once(self):
        """Run collection once"""
        if not self.config['enabled']:
            print("Collector is disabled")
            return
        
        print(f"Collecting usage data from {self.container_id}...")
        usage_data = self.collect_current_usage()
        
        print(f"Found {usage_data['total_tokens']:,} tokens across {usage_data['total_requests']} requests")
        
        if self.send_usage_data(usage_data):
            print("✓ Usage data sent successfully")
        else:
            print("⚠ Usage data saved offline")
        
        # Try to sync any offline data
        self.sync_offline_data()
    
    def run_daemon(self):
        """Run as a daemon, collecting periodically"""
        print(f"Starting Claude usage collector daemon...")
        print(f"Container: {self.container_id}")
        print(f"Project: {self.config['project_name']}")
        print(f"Interval: {self.config['collection_interval']}s")
        
        while True:
            try:
                self.run_once()
            except KeyboardInterrupt:
                print("\nShutting down collector...")
                break
            except Exception as e:
                print(f"Error in collection cycle: {e}")
            
            time.sleep(self.config['collection_interval'])

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Claude Token Usage Collector Agent')
    parser.add_argument('--once', action='store_true', help='Run once and exit')
    parser.add_argument('--daemon', action='store_true', help='Run as daemon')
    parser.add_argument('--config', help='Path to config file', default='~/.claude_collector.json')
    parser.add_argument('--endpoint', help='Collector endpoint URL')
    parser.add_argument('--offline', action='store_true', help='Run in offline mode')
    
    args = parser.parse_args()
    
    # Override config with command line args
    if args.endpoint:
        os.environ['CLAUDE_COLLECTOR_ENDPOINT'] = args.endpoint
    if args.offline:
        os.environ['CLAUDE_COLLECTOR_OFFLINE'] = 'true'
    
    collector = UsageCollector(args.config)
    
    if args.daemon:
        collector.run_daemon()
    else:
        collector.run_once()

if __name__ == '__main__':
    main()
