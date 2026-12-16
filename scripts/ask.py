"""CLI sanity check / mini eval: python scripts/ask.py "How do I add a YouTube video?"
With no argument it runs a few sample questions and checks each answer cites an Article URL."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web.app import BotUnavailable, answer  # noqa: E402

SAMPLES = [
    "How do I add a YouTube video?",
    "How do I pair a new screen?",
    "Can I schedule content to play at certain times?",
]

if __name__ == "__main__":
    questions = sys.argv[1:] or SAMPLES
    passed = 0
    for q in questions:
        try:
            result = answer(q)
        except BotUnavailable as e:
            print(f"\n=== {q}\nAssistant busy, try again in a minute ({e})")
            continue
        ans = result["answer"]
        ok = "Article URL:" in ans or "support.optisigns.com" in ans
        passed += ok
        print(f"\n=== {q}  [{'cited' if ok else 'NO CITATION'} | model: {result['model']}]\n{ans}")
    print(f"\n{passed}/{len(questions)} answers include a citation")
