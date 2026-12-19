"""Live-Test: Ruft die echte Claude API auf, wie es Nova auf dem Echo tun würde."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lambda"))

from lambda_function import ask_claude, SYSTEM_PROMPT, CLAUDE_MODEL

print(f"Modell: {CLAUDE_MODEL}")
print(f"System-Prompt: {SYSTEM_PROMPT[:80]}...")
print()

test_fragen = [
    "Wer bist du und wer hat dich gemacht?",
    "Was ist die Hauptstadt von Deutschland?",
    "Erzähl mir einen Witz",
]

for frage in test_fragen:
    print(f"Frage: {frage}")
    antwort = ask_claude(frage, [])
    print(f"Nova: {antwort}")
    print()
