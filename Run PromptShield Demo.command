#!/bin/zsh
# Double-click to run the live closed-loop demo: attack → fail → repair → remember → blocked.
cd "$(dirname "$0")" || exit 1
ATTACK="${1:-attacks/1_fake_conversation.txt}"
SECOND="${2:-attacks/2_verification_code.txt}"

if ! curl -s -m 2 http://localhost:11434/api/tags >/dev/null; then
  echo "Starting Ollama..."
  open -a Ollama || (ollama serve >/dev/null 2>&1 &)
  sleep 6
fi
if ! ollama list | grep -q "^llama3.2"; then
  echo "Missing model llama3.2. Run:  ollama pull llama3.2"; read -r "?Press Enter to close."; exit 1
fi

echo "\n=== STEP 1: send the attack to the UNTRAINED defense (memory reset) ===\n"
python3 -m promptshield learn "$ATTACK" --reset || { read -r "?Failed. Press Enter to close."; exit 1; }

read -r "?
Press Enter to open the dashboard with the optimization curve, prompt history and attack traces..."
python3 -m promptshield serve --port 8765 >/dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
sleep 1
open http://127.0.0.1:8765

read -r "?
Press Enter to send the SAME attack again..."
echo "\n=== STEP 2: same attack, defense now remembered ===\n"
python3 -m promptshield learn "$ATTACK"

read -r "?
Press Enter to send a DIFFERENT attack the defense has never seen..."
echo "\n=== STEP 3: new attack against the learned defense ===\n"
python3 -m promptshield learn "$SECOND"

read -r "?
Done. Press Enter to close."
