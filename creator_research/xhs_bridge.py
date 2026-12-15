"""Child-process entry point for the separately installed Spider_XHS runtime."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    checkout = Path(os.environ.get("SPIDER_XHS_PATH", "")).expanduser().resolve()
    sys.path.insert(0, str(checkout))
    # The child runs with the Spider_XHS interpreter. Add the application root
    # so the shared response normalizer can be reused without copying it.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

    try:
        from apis.xhs_pc_apis import XHS_Apis
        from creator_research.xhs_adapter import normalize_search_item
        from xhs_utils.xhs_pc import XHSPcAuth

        request = json.loads(sys.stdin.read())
        cookie = os.environ.get("XHS_COOKIES", "").strip()
        if not cookie:
            raise ValueError("missing cookie")
        auth = XHSPcAuth.from_cookie(cookie)
        api = XHS_Apis(auth)
        success, _message, items = api.search_some_note(
            request["query"],
            request["limit"],
            sort_type_choice=request["sort"],
            note_type=request["note_type"],
        )
        if not success or not isinstance(items, list):
            raise RuntimeError("upstream search failed")
        notes = [
            normalized
            for item in items
            if (normalized := normalize_search_item(item)) is not None
        ]
        print(json.dumps({"ok": True, "notes": notes}, ensure_ascii=False))
        return 0
    except Exception:
        # Upstream errors can contain request data. Keep them out of the API
        # response and avoid logging cookies or signed request material.
        print(json.dumps({"ok": False, "notes": []}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
