"""Extract per-action scopes and args from the tinyMediaManager HTTP API doc page.

Usage: python docs/extract_scopes.py [URL | local.html]
Writes docs/scopes_per_action.json, then diffs the action list against docs/tmm_api.json.
"""

import html as htmllib
import json
import re
import sys
import urllib.request
from pathlib import Path

DOC_URL = "https://www.tinymediamanager.org/docs/http-api"
HERE = Path(__file__).parent
MODULES = {"movies": "movie", "tv-shows": "tvshow", "movie-sets": "movieset", "system": "system"}
SCOPE_NAMES = {
    "new", "all", "unscraped", "path", "dataSource",
    "tmdbId", "imdbId", "tvdbId", "name", "single", "show",
}


def balanced_ul(chunk: str, offset: int) -> str:
    start = chunk.find("<ul>", offset)
    if start < 0:
        return ""
    depth = 0
    for m in re.finditer(r"<(/?)ul>", chunk[start:]):
        depth += 1 if not m.group(1) else -1
        if depth == 0:
            return chunk[start : start + m.end()]
    return ""


def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def codes(fragment: str) -> list[str]:
    return re.findall(r'<code[^>]*>([^<]+)</code>', fragment)


def parse_args(ul: str) -> list[dict]:
    out = []
    for li in re.findall(r"<li>(.*?)</li>", ul, re.S):
        raw = plain(li)
        name = (codes(li) or [""])[0]
        m = re.match(r"(\w+)\s*\(([^)]*)\)\s*[-\u2013]\s*(.*)", raw)
        default = re.search(r"defaults? to ([^,.)]+)", raw)
        desc = m.group(3) if m else re.sub(rf"^{re.escape(name)}\s*[-\u2013]\s*", "", raw)
        out.append(
            {
                "name": name,
                "type": m.group(2) if m else None,
                "default": default.group(1).strip() if default else None,
                "description": desc,
            }
        )
    return out


def scope_list(ul: str) -> tuple[list[str], bool]:
    """Scope names + whether the scope may be omitted, from a <ul> of scope bullets."""
    scopes, empty_ok = [], False
    for li in re.findall(r"<li>(.*?)</li>", ul, re.S):
        # only the part before the description dash ("new or empty - ...")
        head = li.split(" - ")[0]
        scopes += [c for c in codes(head) if c in SCOPE_NAMES]
        empty_ok |= "empty" in plain(head)
    return scopes, empty_ok


def parse(page: str) -> dict:
    page = page[page.find('class="page__content"') :]
    sections = list(re.finditer(r'<h([23]) id="([^"]+)"[^>]*>(.*?)</h\1>', page, re.S))
    result: dict[str, dict] = {}
    module, module_scopes = None, []
    for i, sec in enumerate(sections):
        level, anchor, title = sec.group(1), sec.group(2), plain(sec.group(3))
        end = sections[i + 1].start() if i + 1 < len(sections) else len(page)
        body = page[sec.end() : end]
        if level == "2":
            module = MODULES.get(anchor)
            # movie sets declare their scopes once for the whole module
            module_scopes, _ = scope_list(balanced_ul(body, 0)) if module == "movieset" else ([], False)
            continue
        if module not in MODULES.values():
            continue
        action = re.search(r"<li><strong>action</strong>[^<]*<code[^>]*>([^<]+)</code>", body)
        if not action:  # sections that only show an example (status): read the prose
            action = re.search(r"[Tt]rigger the (\w+) action", plain(body))
        if not action:
            continue
        scopes, empty_ok = scope_list(balanced_ul(body, body.find("<li><strong>scope</strong>")))
        args_ul = balanced_ul(body, body.find("<li><strong>args</strong>"))
        result.setdefault(module, {})[action.group(1)] = {
            "title": title,
            "scopes": scopes or module_scopes,
            "scope_optional": empty_ok or (not scopes and bool(module_scopes)),
            "args": parse_args(args_ul),
        }
    return result


def json_actions() -> dict:
    doc = json.loads((HERE / "tmm_api.json").read_text())
    out = {}
    for path, ops in doc["paths"].items():
        for op in ops.values():
            if "| action |" not in op.get("description", ""):
                continue
            rows = re.findall(r"^\| `(\w+)` \|", op["description"], re.M)
            out[path.removeprefix("/api/")] = rows
    return out


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else DOC_URL
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 (tmm-sdk doc extractor)"})
        page = urllib.request.urlopen(req).read().decode("utf-8", "replace")
    else:
        page = Path(src).read_text(encoding="utf-8")
    data = parse(page)
    (HERE / "scopes_per_action.json").write_text(json.dumps(data, indent=2) + "\n")

    print(f"{sum(len(a) for a in data.values())} actions extracted from {src}\n")
    problems = 0
    ref = json_actions()
    for module, actions in data.items():
        print(f"{module}: {len(actions)} actions")
        only_html = set(actions) - set(ref.get(module, []))
        only_json = set(ref.get(module, [])) - set(actions)
        for label, diff in (("in doc page only", only_html), ("in tmm_api.json only", only_json)):
            if diff:
                problems += 1
                print(f"  !! {label}: {', '.join(sorted(diff))}")
        for name, a in actions.items():
            print(f"   {name:<24} scopes: {', '.join(a['scopes']) or '(none)'}"
                  + ("  [empty ok]" if a["scope_optional"] else "")
                  + (f"  args: {', '.join(x['name'] for x in a['args'])}" if a["args"] else ""))
    print(f"\n{problems} disagreement(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
