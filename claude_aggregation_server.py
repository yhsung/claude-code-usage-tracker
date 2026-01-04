#!/usr/bin/env python3
"""
Claude Usage Aggregation Server
Central server that collects and aggregates usage data from multiple devcontainers
"""

__version__ = "1.0.1"

import os
import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import argparse

class UsageDatabase:
    def __init__(self, db_path: str = "claude_usage.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize the SQLite database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create tables
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS usage_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                container_id TEXT NOT NULL,
                project_name TEXT,
                container_name TEXT,
                hostname TEXT,
                total_tokens INTEGER,
                total_requests INTEGER,
                models_used TEXT,
                report_timestamp TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                container_id TEXT,
                project_name TEXT,
                tokens INTEGER,
                requests INTEGER,
                sessions INTEGER,
                UNIQUE(date, container_id)
            )
        ''')
        
        cursor.executescript('''
            CREATE INDEX IF NOT EXISTS idx_usage_date ON usage_reports(report_timestamp);
            CREATE INDEX IF NOT EXISTS idx_usage_container ON usage_reports(container_id);
            CREATE INDEX IF NOT EXISTS idx_usage_project ON usage_reports(project_name);
            CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_usage(date);
        ''')
        
        conn.commit()
        conn.close()
    
    def insert_usage_report(self, data: Dict):
        """Insert a usage report from a container"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO usage_reports (
                container_id, project_name, container_name, hostname,
                total_tokens, total_requests, models_used, report_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.get('container_id'),
            data.get('project_name'),
            data.get('container_name'),
            data.get('hostname'),
            data.get('total_tokens', 0),
            data.get('total_requests', 0),
            json.dumps(data.get('models_used', {})),
            data.get('timestamp', datetime.now().isoformat())
        ))
        
        conn.commit()
        conn.close()
        
        # Update daily aggregates
        self.update_daily_aggregates(data)
    
    def update_daily_aggregates(self, data: Dict):
        """Update daily usage aggregates"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        date = datetime.fromisoformat(data.get('timestamp', datetime.now().isoformat())).date().isoformat()
        
        cursor.execute('''
            INSERT OR REPLACE INTO daily_usage (date, container_id, project_name, tokens, requests, sessions)
            VALUES (
                ?,
                ?,
                ?,
                COALESCE((SELECT tokens FROM daily_usage WHERE date = ? AND container_id = ?), 0) + ?,
                COALESCE((SELECT requests FROM daily_usage WHERE date = ? AND container_id = ?), 0) + ?,
                COALESCE((SELECT sessions FROM daily_usage WHERE date = ? AND container_id = ?), 0) + 1
            )
        ''', (
            date,
            data.get('container_id'),
            data.get('project_name'),
            date, data.get('container_id'), data.get('total_tokens', 0),
            date, data.get('container_id'), data.get('total_requests', 0),
            date, data.get('container_id')
        ))
        
        conn.commit()
        conn.close()
    
    def get_aggregated_stats(self, days: int = 120) -> Dict:
        """Get aggregated statistics for visualization"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get daily sessions for heatmap
        start_date = (datetime.now() - timedelta(days=days)).date().isoformat()
        
        cursor.execute('''
            SELECT date, SUM(tokens) as total_tokens, SUM(requests) as total_requests, SUM(sessions) as total_sessions
            FROM daily_usage
            WHERE date >= ?
            GROUP BY date
            ORDER BY date
        ''', (start_date,))
        
        daily_sessions = {}
        total_tokens = 0
        total_sessions = 0
        total_time_minutes = 0
        
        for row in cursor.fetchall():
            date, tokens, requests, sessions = row
            daily_sessions[date] = {
                "sessions": sessions,
                "tokens": tokens,
                "time_minutes": sessions * 15  # Estimate 15 minutes per session
            }
            total_tokens += tokens
            total_sessions += sessions
            total_time_minutes += sessions * 15
        
        # Get most used model
        cursor.execute('''
            SELECT models_used FROM usage_reports
            WHERE report_timestamp >= ?
        ''', (start_date,))
        
        model_counts = {}
        for row in cursor.fetchall():
            models = json.loads(row[0])
            for model, count in models.items():
                model_counts[model] = model_counts.get(model, 0) + count
        
        top_model = max(model_counts.items(), key=lambda x: x[1])[0] if model_counts else "Claude Opus 4.5"
        
        # Calculate streak
        current_streak = self.calculate_streak(daily_sessions)
        
        # Get first usage date
        cursor.execute('SELECT MIN(date) FROM daily_usage')
        member_since = cursor.fetchone()[0] or datetime.now().date().isoformat()
        
        conn.close()
        
        return {
            "daily_sessions": daily_sessions,
            "total_sessions": total_sessions,
            "total_tokens": total_tokens,
            "total_time_minutes": total_time_minutes,
            "member_since": member_since,
            "top_model": top_model,
            "current_streak": current_streak,
            "longest_session_hours": 15  # Placeholder
        }
    
    def calculate_streak(self, daily_sessions: Dict) -> int:
        """Calculate current streak"""
        if not daily_sessions:
            return 0
        
        dates = sorted(daily_sessions.keys(), reverse=True)
        streak = 0
        expected_date = datetime.now().date()
        
        for date_str in dates:
            current_date = datetime.fromisoformat(date_str).date()
            
            if current_date <= expected_date:
                if daily_sessions[date_str]['sessions'] > 0:
                    streak += 1
                    expected_date = current_date - timedelta(days=1)
                else:
                    break
        
        return streak
    
    def get_container_stats(self) -> List[Dict]:
        """Get statistics per container"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                container_id,
                project_name,
                MAX(hostname) as hostname,
                SUM(total_tokens) as tokens,
                SUM(total_requests) as requests,
                COUNT(*) as reports,
                MAX(created_at) as last_seen
            FROM usage_reports
            GROUP BY container_id, project_name
            ORDER BY tokens DESC
        ''')
        
        containers = []
        for row in cursor.fetchall():
            containers.append({
                'container_id': row[0],
                'project_name': row[1],
                'hostname': row[2],
                'total_tokens': row[3],
                'total_requests': row[4],
                'report_count': row[5],
                'last_seen': row[6]
            })
        
        conn.close()
        return containers

class CollectorHTTPHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, database: UsageDatabase, api_key: str = "", **kwargs):
        self.database = database
        self.api_key = api_key
        super().__init__(*args, **kwargs)
    
    def do_POST(self):
        """Handle POST requests from collectors"""
        if self.path != '/collect':
            self.send_response(404)
            self.end_headers()
            return
        
        # Check authorization if API key is set
        if self.api_key:
            auth_header = self.headers.get('Authorization', '')
            if not auth_header.startswith(f'Bearer {self.api_key}'):
                self.send_response(401)
                self.end_headers()
                return
        
        # Read and parse data
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        
        try:
            usage_data = json.loads(post_data.decode('utf-8'))
            self.database.insert_usage_report(usage_data)
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'ok'}).encode())
            
            print(f"✓ Received usage data from {usage_data.get('container_id')} ({usage_data.get('project_name')})")
            
        except Exception as e:
            print(f"Error processing request: {e}")
            self.send_response(400)
            self.end_headers()
    
    def do_GET(self):
        """Handle GET requests for statistics"""
        if self.path == '/stats':
            stats = self.database.get_aggregated_stats()
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(stats, indent=2).encode())
            
        elif self.path == '/containers':
            containers = self.database.get_container_stats()
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(containers, indent=2).encode())
            
        elif self.path == '/export':
            # Export data in format for claude_usage_stats.py
            stats = self.database.get_aggregated_stats()
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Disposition', 'attachment; filename="claude_usage.json"')
            self.end_headers()
            self.wfile.write(json.dumps(stats, indent=2).encode())
            
        else:
            # Serve simple dashboard
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(self.get_dashboard_html().encode())
    
    def get_dashboard_html(self) -> str:
        """Simple HTML dashboard"""
        return '''
<!DOCTYPE html>
<html>
<head>
    <title>Claude Usage Dashboard</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #1a1a1a; color: #fff; }
        h1 { color: #ff6b35; }
        .container { max-width: 1200px; margin: 0 auto; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin: 20px 0; }
        .stat-box { background: #2a2a2a; padding: 20px; border-radius: 8px; }
        .stat-value { font-size: 2em; font-weight: bold; color: #ff6b35; }
        .stat-label { color: #888; margin-top: 5px; }
        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
        th, td { padding: 10px; text-align: left; border-bottom: 1px solid #333; }
        th { background: #2a2a2a; }
        .btn { background: #ff6b35; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px; display: inline-block; margin: 10px 0; }
    </style>
</head>
<body>
    <div class="container">
        <h1>Claude Usage Dashboard</h1>
        <div id="stats" class="stats">Loading...</div>
        <a href="/export" class="btn">Export Usage Data</a>
        <h2>Active Containers</h2>
        <table id="containers">
            <thead>
                <tr>
                    <th>Project</th>
                    <th>Container ID</th>
                    <th>Tokens</th>
                    <th>Requests</th>
                    <th>Last Seen</th>
                </tr>
            </thead>
            <tbody id="container-list">Loading...</tbody>
        </table>
    </div>
    <script>
        async function loadStats() {
            const stats = await (await fetch('/stats')).json();
            const containers = await (await fetch('/containers')).json();
            
            // Display main stats
            document.getElementById('stats').innerHTML = `
                <div class="stat-box">
                    <div class="stat-value">${(stats.total_sessions / 1000).toFixed(1)}K</div>
                    <div class="stat-label">Sessions</div>
                </div>
                <div class="stat-box">
                    <div class="stat-value">${(stats.total_tokens / 1000000).toFixed(1)}M</div>
                    <div class="stat-label">Tokens</div>
                </div>
                <div class="stat-box">
                    <div class="stat-value">${stats.current_streak}</div>
                    <div class="stat-label">Day Streak</div>
                </div>
                <div class="stat-box">
                    <div class="stat-value">${Object.keys(stats.daily_sessions).length}</div>
                    <div class="stat-label">Active Days</div>
                </div>
            `;
            
            // Display containers
            document.getElementById('container-list').innerHTML = containers.map(c => `
                <tr>
                    <td>${c.project_name}</td>
                    <td>${c.container_id}</td>
                    <td>${(c.total_tokens / 1000).toFixed(1)}K</td>
                    <td>${c.total_requests}</td>
                    <td>${new Date(c.last_seen).toLocaleString()}</td>
                </tr>
            `).join('');
        }
        
        loadStats();
        setInterval(loadStats, 30000); // Refresh every 30 seconds
    </script>
</body>
</html>
        '''
    
    def log_message(self, format, *args):
        """Suppress default logging"""
        pass

class CollectorServer:
    def __init__(self, port: int = 8787, api_key: str = "", db_path: str = "claude_usage.db"):
        self.port = port
        self.api_key = api_key
        self.database = UsageDatabase(db_path)
        
    def start(self):
        """Start the HTTP server"""
        handler = lambda *args, **kwargs: CollectorHTTPHandler(
            *args, 
            database=self.database, 
            api_key=self.api_key, 
            **kwargs
        )
        
        server = HTTPServer(('', self.port), handler)
        print(f"Claude Usage Collector Server started on port {self.port}")
        print(f"Dashboard: http://localhost:{self.port}")
        print(f"Collector endpoint: http://localhost:{self.port}/collect")
        print(f"Stats API: http://localhost:{self.port}/stats")
        print(f"Export data: http://localhost:{self.port}/export")
        
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            server.shutdown()

def main():
    parser = argparse.ArgumentParser(description='Claude Usage Aggregation Server')
    parser.add_argument('-p', '--port', type=int, default=8787, help='Server port')
    parser.add_argument('-k', '--api-key', default='', help='API key for authentication')
    parser.add_argument('-d', '--database', default='claude_usage.db', help='Database file path')
    
    args = parser.parse_args()
    
    server = CollectorServer(args.port, args.api_key, args.database)
    server.start()

if __name__ == '__main__':
    main()
