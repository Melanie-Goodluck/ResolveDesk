"""Check configured model connectivity; no inference or database changes."""
import json
import os
import sys
import urllib.request
from urllib.error import URLError


def main():
    base = (os.environ.get('RESOLVEDESK_OLLAMA_URL') or 'http://localhost:11434').rstrip('/')
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(base + '/api/tags', timeout=10) as response:
            models = json.load(response).get('models', [])
        if not any(m.get('name') == 'qwen3:1.7b' for m in models):
            print('Ollama reachable, but qwen3:1.7b is missing. Run ollama pull qwen3:1.7b on the host.')
            return 1
    except (URLError, TimeoutError, ValueError) as exc:
        print('Ollama connection check failed:', exc)
        return 1
    print('PASS: Ollama reachable and qwen3:1.7b listed. Live inference has not been tested.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
