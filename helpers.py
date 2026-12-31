"""Small helpers: gemma3:1b through local Ollama, and Telegram alerts."""
import json, os, random, subprocess, time, urllib.request

MODEL = os.environ.get("CX_MODEL", "gemma3:1b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")

def ensure_ollama():
    try:
        urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=3)
        return True
    except Exception:
        try:
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            time.sleep(5)
            urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=3)
            return True
        except Exception:
            return False

def ask(prompt, max_tokens=200):
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0, "num_predict": max_tokens}}).encode()
    req = urllib.request.Request(f"{OLLAMA}/api/generate", body, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=180))["response"].strip()

def summarise_spike(tag, reviews, jumped, n=15):
    sample = random.Random(0).sample(reviews, min(n, len(reviews)))
    text = "\n".join(f"- {r['review'][:200]}" for r in sample)
    hint = (jumped.get("top") or {}).get("reason", "none")
    prompt = (f"Myntra complaints tagged '{tag}' from one week. The sub-reason that rose most: {hint}.\n{text}\n\n"
              "In ONE sentence of at most 25 words, name the single most common specific problem. "
              "No list, no advice, no intro.")
    return ask(prompt, max_tokens=60).split("\n")[0].strip("* ")

def send_telegram(message):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    body = json.dumps({"chat_id": chat, "text": message}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", body,
                                 {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20)
    return True
