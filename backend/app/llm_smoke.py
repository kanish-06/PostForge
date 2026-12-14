"""Manual LLM connectivity check: ``python -m app.llm_smoke``.

The script prints only the model's short reply. It never prints the base URL,
model name, or API key, and it does not log provider payloads.
"""

from __future__ import annotations

import sys

from app.services.errors import PostForgeError
from app.services.llm import run_smoke


def main() -> int:
    try:
        text = run_smoke()
    except PostForgeError as exc:
        print(f"LLM smoke test failed: {exc.code}: {exc.message}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"LLM smoke test failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - never echo provider payloads
        print(f"LLM smoke test failed: unexpected {type(exc).__name__}.", file=sys.stderr)
        return 1

    if not text:
        print("LLM smoke test failed: EMPTY_DRAFT: the model returned no text.", file=sys.stderr)
        return 1

    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
