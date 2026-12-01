#!/bin/zsh
# Double-click to start the PromptShield web app and open it in the browser. Close this window to stop it.
cd "$(dirname "$0")" || exit 1
URL=http://127.0.0.1:8765

if curl -s -m 2 "$URL" >/dev/null; then
  echo "PromptShield is already running."; open "$URL"; exit 0
fi
# The offline demo works without Ollama; the chat page and Ollama runs need it.
if command -v ollama >/dev/null && ! curl -s -m 2 http://localhost:11434/api/tags >/dev/null; then
  open -a Ollama 2>/dev/null || (ollama serve >/dev/null 2>&1 &)
fi

(for i in {1..40}; do curl -s -m 1 "$URL" >/dev/null && { open "$URL"; break; }; sleep 0.25; done) &
python3 -m promptshield serve --port 8765 || read -r "?Failed to start. Press Enter to close."
