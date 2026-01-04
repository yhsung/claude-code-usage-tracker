#!/usr/bin/env python3
"""
Minimal Claude Usage Collector - Embedded Version
Single-file collector that can be dropped into any devcontainer
No external dependencies required
"""

__version__ = "1.0.1"

import os
import json
import time
import urllib.request
import urllib.error
import subprocess
from datetime import datetime
from pathlib import Path

class MinimalCollector:
    def __init__(self):
        # Configuration from environment
        self.endpoint = os.environ.get('CLAUDE_COLLECTOR_ENDPOINT', 'http://host.docker.internal:8787/collect')
        self.enabled = os.environ.get('CLAUDE_COLLECTOR_ENABLED', 'true').lower() == 'true'
        self.project = os.environ.get('PROJECT_NAME') or self.detect_project()
        self.container = os.environ.get('HOSTNAME', 'unknown')
        self.interval = int(os.environ.get('CLAUDE_COLLECTION_INTERVAL', '300'))
        self.api_key = os.environ.get('CLAUDE_COLLECTOR_KEY', '')
        
    def detect_project(self):
        """Auto-detect project name"""
        # Try git
        try:
            result = subprocess.run(['git', 'config', '--get', 'remote.origin.url'], 
                                  capture_output=True, text=True, check=True)
            if result.stdout:
                return result.stdout.strip().split('/')[-1].replace('.git', '')
        except:
            pass
        
        # Use current directory
        return Path.cwd().name
    
    def find_claude_logs(self):
        """Find Claude-related log files"""
        log_locations = [
            Path.home() / '.claude' / 'logs',
            Path.home() / '.claude-code' / 'logs',
            Path.home() / '.local' / 'share' / 'claude',
            Path('/tmp') / 'claude_logs',
            Path.cwd() / '.claude',
        ]
        
        logs = []
        for location in log_locations:
            if location.exists():
                logs.extend(location.glob('**/*.log'))
                logs.extend(location.glob('**/*.json'))
        
        return logs
    
    def parse_logs(self, log_files):
        """Simple log parsing"""
        total_tokens = 0
        total_requests = 0
        
        for log_file in log_files:
            try:
                # Skip if file is too old (24 hours)
                if (time.time() - log_file.stat().st_mtime) > 86400:
                    continue
                
                content = log_file.read_text(errors='ignore')
                
                # Look for token counts (adjust patterns based on your logs)
                import re
                
                # Common patterns
                token_patterns = [
                    r'"tokens":\s*(\d+)',
                    r'tokens[:\s]+(\d+)',
                    r'"usage":\s*\{[^}]*"total_tokens":\s*(\d+)',
                    r'Total tokens:\s*(\d+)',
                ]
                
                for pattern in token_patterns:
                    matches = re.findall(pattern, content)
                    for match in matches:
                        total_tokens += int(match)
                        total_requests += 1
                
            except Exception as e:
                pass  # Silently skip problematic files
        
        return total_tokens, total_requests
    
    def collect_usage(self):
        """Collect current usage data"""
        if not self.enabled:
            return None
        
        log_files = self.find_claude_logs()
        total_tokens, total_requests = self.parse_logs(log_files)
        
        # Only send if we have data
        if total_tokens == 0 and total_requests == 0:
            return None
        
        return {
            'container_id': self.container,
            'project_name': self.project,
            'hostname': self.container,
            'total_tokens': total_tokens,
            'total_requests': total_requests,
            'timestamp': datetime.now().isoformat(),
            'models_used': {'Claude Opus 4.5': total_requests}  # Simplified
        }
    
    def send_data(self, data):
        """Send data to aggregation server"""
        if not data:
            return False
        
        try:
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(data).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'X-Container-ID': self.container,
                    'X-Project-Name': self.project
                }
            )
            
            if self.api_key:
                req.add_header('Authorization', f'Bearer {self.api_key}')
            
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status == 200
                
        except Exception as e:
            print(f"Failed to send usage data: {e}")
            return False
    
    def run_once(self):
        """Collect and send once"""
        data = self.collect_usage()
        if data:
            if self.send_data(data):
                print(f"✓ Sent {data['total_tokens']} tokens from {self.project}")
            else:
                print("✗ Failed to send usage data")
        else:
            print("No usage data found")
    
    def run_daemon(self):
        """Run as background daemon"""
        print(f"Claude collector started for {self.project}")
        print(f"Sending to: {self.endpoint}")
        print(f"Interval: {self.interval}s")
        
        while True:
            try:
                self.run_once()
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Error: {e}")
            
            time.sleep(self.interval)

# Embedded startup code
if __name__ == '__main__':
    import sys
    
    collector = MinimalCollector()
    
    if '--daemon' in sys.argv:
        collector.run_daemon()
    elif '--once' in sys.argv:
        collector.run_once()
    else:
        # Default: run once
        collector.run_once()

# One-liner installation for devcontainer.json:
# "postCreateCommand": "curl -sSL https://gist.github.com/YOUR_GIST_ID/raw/minimal_collector.py -o /tmp/claude_collector.py && chmod +x /tmp/claude_collector.py",
# "postStartCommand": "python3 /tmp/claude_collector.py --daemon &"
