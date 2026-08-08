#!/bin/bash
# run.sh - Mac/Linux launcher

echo "============================================================"
echo "J.A.R.V.I.S. AI Assistant"
echo "============================================================"
echo

# Activate virtual environment
if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo "⚠️ Virtual environment not found. Running without venv..."
fi

# Load environment variables
if [ -f ".env" ]; then
    export $(cat .env | grep -v '^#' | xargs)
else
    echo "❌ .env file not found!"
    echo "Create .env with: GROQ_API_KEY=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
    exit 1
fi

# Check API key
if [ -z "$GROQ_API_KEY" ] || [ "$GROQ_API_KEY" = "YOUR_NEW_API_KEY_HERE" ]; then
    echo "❌ Please set your API key in .env file"
    echo "Get one at: https://console.groq.com/api-keys"
    exit 1
fi

echo "🚀 Starting J.A.R.V.I.S. GUI..."
echo

# Run the GUI
python3 jarvis_hud_v3_secure.py
