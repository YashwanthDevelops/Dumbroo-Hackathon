"""Keep local .env credentials out of deterministic tests and their CLI children."""
import os

for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ[key] = ""
os.environ["THREE_WITNESSES_AI_MODE"] = "recorded"
