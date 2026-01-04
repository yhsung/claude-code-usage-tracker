#!/bin/bash
# Quick setup script for Claude Usage Collection System

set -e

echo "🚀 Claude Usage Collection System - Quick Setup"
echo "=============================================="

# Check prerequisites
check_requirements() {
    echo "📋 Checking requirements..."
    
    if ! command -v python3 &> /dev/null; then
        echo "❌ Python 3 is required but not installed."
        exit 1
    fi
    
    if ! command -v docker &> /dev/null; then
        echo "⚠️  Docker is not installed. You can still run the server locally."
        DOCKER_AVAILABLE=false
    else
        DOCKER_AVAILABLE=true
    fi
    
    echo "✅ Requirements check passed!"
}

# Setup local directories
setup_directories() {
    echo "📁 Setting up directories..."
    
    mkdir -p ~/.claude/collector
    mkdir -p ~/.claude/data
    mkdir -p ~/.claude/logs
    
    echo "✅ Directories created!"
}

# Install collector agent
install_collector() {
    echo "📦 Installing collector agent..."
    
    # Copy collector to user's bin
    if [ -f "claude_collector_agent.py" ]; then
        cp claude_collector_agent.py ~/.claude/collector/
        chmod +x ~/.claude/collector/claude_collector_agent.py
        
        # Create symlink in local bin if exists
        if [ -d "$HOME/.local/bin" ]; then
            ln -sf ~/.claude/collector/claude_collector_agent.py ~/.local/bin/claude-collector
            echo "✅ Collector installed to ~/.local/bin/claude-collector"
        else
            echo "✅ Collector installed to ~/.claude/collector/"
        fi
    else
        echo "❌ claude_collector_agent.py not found!"
        exit 1
    fi
}

# Setup aggregation server
setup_server() {
    echo "🖥️  Setting up aggregation server..."
    
    if [ -f "claude_aggregation_server.py" ]; then
        cp claude_aggregation_server.py ~/.claude/collector/
        chmod +x ~/.claude/collector/claude_aggregation_server.py
    else
        echo "❌ claude_aggregation_server.py not found!"
        exit 1
    fi
    
    # Create systemd service for Linux
    if command -v systemctl &> /dev/null && [ "$EUID" -eq 0 ]; then
        echo "📝 Creating systemd service..."
        cat > /etc/systemd/system/claude-aggregator.service << EOF
[Unit]
Description=Claude Usage Aggregation Server
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $HOME/.claude/collector/claude_aggregation_server.py -d $HOME/.claude/data/usage.db
Restart=always
User=$USER

[Install]
WantedBy=multi-user.target
EOF
        systemctl daemon-reload
        echo "✅ Systemd service created!"
    fi
    
    # Create launch script
    cat > ~/.claude/collector/start-server.sh << 'EOF'
#!/bin/bash
echo "Starting Claude Usage Aggregation Server..."
python3 ~/.claude/collector/claude_aggregation_server.py -d ~/.claude/data/usage.db
EOF
    chmod +x ~/.claude/collector/start-server.sh
    
    echo "✅ Server setup complete!"
}

# Configure environment
configure_environment() {
    echo "⚙️  Configuring environment..."
    
    # Ask for configuration
    read -p "Enter aggregation server endpoint [http://localhost:8787/collect]: " ENDPOINT
    ENDPOINT=${ENDPOINT:-http://localhost:8787/collect}
    
    read -p "Enter collection interval in seconds [300]: " INTERVAL
    INTERVAL=${INTERVAL:-300}
    
    read -p "Enter API key (optional, press enter to skip): " API_KEY
    
    # Create config file
    cat > ~/.claude/collector/config.json << EOF
{
    "collector_endpoint": "$ENDPOINT",
    "collection_interval": $INTERVAL,
    "api_key": "$API_KEY",
    "enabled": true
}
EOF
    
    # Add to shell profile
    SHELL_PROFILE=""
    if [ -f "$HOME/.bashrc" ]; then
        SHELL_PROFILE="$HOME/.bashrc"
    elif [ -f "$HOME/.zshrc" ]; then
        SHELL_PROFILE="$HOME/.zshrc"
    fi
    
    if [ -n "$SHELL_PROFILE" ]; then
        echo "" >> "$SHELL_PROFILE"
        echo "# Claude Usage Collector Configuration" >> "$SHELL_PROFILE"
        echo "export CLAUDE_COLLECTOR_ENDPOINT='$ENDPOINT'" >> "$SHELL_PROFILE"
        echo "export CLAUDE_COLLECTION_INTERVAL='$INTERVAL'" >> "$SHELL_PROFILE"
        [ -n "$API_KEY" ] && echo "export CLAUDE_COLLECTOR_KEY='$API_KEY'" >> "$SHELL_PROFILE"
        echo "✅ Environment variables added to $SHELL_PROFILE"
    fi
}

# Create helper scripts
create_helpers() {
    echo "🛠️  Creating helper scripts..."
    
    # Status check script
    cat > ~/.claude/collector/check-status.sh << 'EOF'
#!/bin/bash
echo "🔍 Claude Usage Collection System Status"
echo "======================================="

# Check server
if pgrep -f "claude_aggregation_server.py" > /dev/null; then
    echo "✅ Aggregation server is running"
    echo "   Dashboard: http://localhost:8787"
else
    echo "❌ Aggregation server is not running"
    echo "   Start with: ~/.claude/collector/start-server.sh"
fi

# Check collector
if pgrep -f "claude_collector_agent.py" > /dev/null; then
    echo "✅ Collector agent is running"
else
    echo "❌ Collector agent is not running"
    echo "   Start with: claude-collector --daemon"
fi

# Show recent stats
if [ -f ~/.claude/data/usage.db ]; then
    echo ""
    echo "📊 Quick Stats:"
    sqlite3 ~/.claude/data/usage.db "SELECT COUNT(*) || ' total reports' FROM usage_reports;"
    sqlite3 ~/.claude/data/usage.db "SELECT SUM(total_tokens) || ' total tokens' FROM usage_reports;"
fi
EOF
    chmod +x ~/.claude/collector/check-status.sh
    
    # Export script
    cat > ~/.claude/collector/export-usage.sh << 'EOF'
#!/bin/bash
echo "📤 Exporting usage data..."
curl -s http://localhost:8787/export -o ~/.claude/data/claude_usage_export.json
echo "✅ Exported to ~/.claude/data/claude_usage_export.json"
echo ""
echo "View with: ./claude_usage_stats.py -f ~/.claude/data/claude_usage_export.json"
EOF
    chmod +x ~/.claude/collector/export-usage.sh
    
    echo "✅ Helper scripts created!"
}

# Docker setup option
setup_docker() {
    if [ "$DOCKER_AVAILABLE" = true ]; then
        echo "🐳 Docker setup option..."
        read -p "Would you like to use Docker Compose? (y/n): " USE_DOCKER
        
        if [ "$USE_DOCKER" = "y" ]; then
            if [ -f "docker-compose.yml" ]; then
                cp docker-compose.yml ~/.claude/collector/
                echo "✅ Docker Compose file copied!"
                echo ""
                echo "To start with Docker:"
                echo "  cd ~/.claude/collector"
                echo "  docker-compose up -d"
            fi
        fi
    fi
}

# Main setup flow
main() {
    check_requirements
    setup_directories
    install_collector
    setup_server
    configure_environment
    create_helpers
    setup_docker
    
    echo ""
    echo "🎉 Setup complete!"
    echo ""
    echo "📚 Quick Start Guide:"
    echo "==================="
    echo ""
    echo "1. Start the aggregation server:"
    echo "   ~/.claude/collector/start-server.sh &"
    echo ""
    echo "2. Start collector in current shell:"
    echo "   claude-collector --once"
    echo ""
    echo "3. Start collector as daemon:"
    echo "   claude-collector --daemon"
    echo ""
    echo "4. View dashboard:"
    echo "   http://localhost:8787"
    echo ""
    echo "5. Check status:"
    echo "   ~/.claude/collector/check-status.sh"
    echo ""
    echo "6. Export usage data:"
    echo "   ~/.claude/collector/export-usage.sh"
    echo ""
    echo "📁 Files installed to: ~/.claude/collector/"
    echo ""
    echo "For devcontainer setup, add to your .devcontainer/devcontainer.json:"
    echo '  "remoteEnv": {'
    echo '    "CLAUDE_COLLECTOR_ENDPOINT": "http://host.docker.internal:8787/collect"'
    echo '  },'
    echo '  "postStartCommand": "claude-collector --daemon &"'
    echo ""
    echo "Happy tracking! 📊"
}

# Run main setup
main
