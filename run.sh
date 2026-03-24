#!/bin/bash

# Define cleanup function to kill both background processes on exit
cleanup() {
    echo ""
    echo "Stopping services..."
    if kill -0 $BACKEND_PID 2>/dev/null; then
        kill $BACKEND_PID
    fi
    if kill -0 $FRONTEND_PID 2>/dev/null; then
        kill $FRONTEND_PID
    fi
    exit 0
}

# Stop any process currently listening on a TCP port.
free_port() {
    local port=$1
    local pids
    pids=$(lsof -ti tcp:"$port" 2>/dev/null | tr '\n' ' ')
    if [ -n "$pids" ]; then
        echo "Port ${port} is busy. Stopping existing process(es): $pids"
        kill $pids 2>/dev/null || true
        sleep 1

        # If anything survived SIGTERM, force kill.
        pids=$(lsof -ti tcp:"$port" 2>/dev/null | tr '\n' ' ')
        if [ -n "$pids" ]; then
            echo "Force stopping process(es) on port ${port}: $pids"
            kill -9 $pids 2>/dev/null || true
            sleep 1
        fi
    fi
}

# Set trap to catch SIGINT and SIGTERM and run cleanup
trap cleanup SIGINT SIGTERM

# Get the local IP address for network testing
if [[ "$OSTYPE" == "darwin"* ]]; then
    LOCAL_IP=$(ipconfig getifaddr en0 || ipconfig getifaddr en1 || echo "localhost")
else
    LOCAL_IP=$(hostname -I | awk '{print $1}')
fi

# Ensure required ports are available before launching.
free_port 8000
free_port 3000

echo "Starting Backend API on port 8000..."
# Start the backend binding to 0.0.0.0 so it is accessible on the network
BACKEND_PY="apps/api/.venv/bin/python"
if [ ! -x "$BACKEND_PY" ]; then
    echo "Backend virtualenv python not found at $BACKEND_PY"
    echo "Create it with: python3 -m venv apps/api/.venv && apps/api/.venv/bin/pip install -r apps/api/requirements.txt"
    exit 1
fi
echo "Backend Python: $BACKEND_PY ($($BACKEND_PY -V 2>&1))"
(cd apps/api && .venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload) &
BACKEND_PID=$!

echo "Starting Frontend Web App on port 3000..."
# Start the frontend bound to 0.0.0.0, injecting the local network IP for the API
(cd apps/web && NEXT_PUBLIC_API_URL="http://${LOCAL_IP}:8000" npm run dev -- -H 0.0.0.0) &
FRONTEND_PID=$!

echo "=================================================="
echo "🚀 Both services are running on the network!"
echo "📡 Backend API: http://${LOCAL_IP}:8000"
echo "🖥️  Frontend UI: http://${LOCAL_IP}:3000   <-- OPEN THIS ON YOUR PHONE"
echo "Press Ctrl+C to stop both services."
echo "=================================================="

# Wait for background processes
wait $BACKEND_PID
wait $FRONTEND_PID
