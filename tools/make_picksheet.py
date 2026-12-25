#!/usr/bin/env python3
"""make_picksheet.py — build a self-contained interactive "pick sheet" HTML page.

For multi-candidate decisions where the USER is the QC gate (which clips are
keepers, what to name them). Renders a numbered media grid; each cell has a name
text box and a trash checkbox; Submit returns the choices via the Hermes bridge
(`window.hermes.send`) with a copy-to-clipboard fallback.

Why self-contained: the Hermes preview pane does NOT resolve relative image
paths, so every media file must be embedded as a base64 data URI. A page that
references `foo.gif` shows broken images ("they are broken").

Usage:
    python3 tools/make_picksheet.py --manifest items.json --out picks.html

Manifest JSON:
    {
      "title": "Beefy Tommy punch set — round 2",
      "columns": 4,
      "items": [
        {"id": "highpunch_s47",
         "gif": "/abs/path/beefytommy_kimodo_highpunch_s47.gif",
         "label": "highpunch_s47",
         "stats": "reach 0.68 m · leads elbow +0.24 · ends at guard"}
      ]
    }

`gif` may be any image path (gif/png/jpg); it is embedded by extension. `id`,
`label`, `stats` are optional (id defaults to the filename stem; label/stats to
empty). Only `gif` is required per item.
"""
import argparse
import base64
import html
import json
import sys
from pathlib import Path

MIME = {".gif": "image/gif", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def embed(path: Path) -> str:
    mime = MIME.get(path.suffix.lower())
    if mime is None:
        raise ValueError(f"unsupported image type for {path} (use gif/png/jpg)")
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_html(manifest: dict) -> str:
    title = html.escape(str(manifest.get("title", "Pick sheet")))
    cols = int(manifest.get("columns", 4))
    items = manifest.get("items", [])
    if not items:
        raise ValueError("manifest has no items")

    cells = []
    for i, it in enumerate(items, 1):
        gif = Path(it["gif"])
        if not gif.is_file():
            raise FileNotFoundError(f"item {i}: gif not found: {gif}")
        ident = html.escape(str(it.get("id", gif.stem)))
        label = html.escape(str(it.get("label", gif.stem)))
        stats = html.escape(str(it.get("stats", "")))
        src = embed(gif)
        cells.append(f"""
    <div class="cell" data-id="{ident}">
      <div class="num">{i}</div>
      <img src="{src}" alt="{label}" loading="lazy">
      <div class="meta">
        <div class="label">{label}</div>
        <div class="stats">{stats}</div>
        <input class="name" type="text" placeholder="name this move…">
        <label class="trash"><input type="checkbox" class="trashbox"> trash / delete</label>
      </div>
    </div>""")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 16px; background: #14161a; color: #e8eaed;
         font: 14px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
  h1 {{ font-size: 18px; margin: 0 0 4px; }}
  .hint {{ color: #9aa0a6; margin: 0 0 16px; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat({cols}, minmax(0, 1fr)); gap: 14px; }}
  .cell {{ position: relative; background: #1e2126; border: 1px solid #2c3138;
          border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .cell .num {{ position: absolute; top: 8px; left: 8px; z-index: 2; width: 26px; height: 26px;
               border-radius: 50%; background: #ffb020; color: #14161a; font-weight: 700;
               display: flex; align-items: center; justify-content: center; font-size: 14px; }}
  .cell img {{ width: 100%; height: auto; display: block; background: #000; }}
  .meta {{ padding: 10px; display: flex; flex-direction: column; gap: 6px; }}
  .label {{ font-weight: 600; font-size: 13px; word-break: break-word; }}
  .stats {{ color: #9aa0a6; font-size: 12px; }}
  .name {{ background: #14161a; border: 1px solid #3a4048; border-radius: 6px;
          color: #e8eaed; padding: 7px 9px; font-size: 13px; width: 100%; }}
  .name:focus {{ outline: none; border-color: #ffb020; }}
  .trash {{ display: flex; align-items: center; gap: 6px; color: #9aa0a6; font-size: 12px; cursor: pointer; }}
  .trashbox {{ accent-color: #ff5d5d; }}
  .cell.trashed {{ opacity: 0.45; }}
  .bar {{ position: sticky; bottom: 0; margin: 18px -16px -16px; padding: 14px 16px;
         background: #1a1d22; border-top: 1px solid #2c3138; display: flex; gap: 10px; align-items: center; }}
  button {{ background: #ffb020; color: #14161a; border: 0; border-radius: 8px;
           padding: 10px 18px; font-weight: 700; font-size: 14px; cursor: pointer; }}
  button.secondary {{ background: #2c3138; color: #e8eaed; }}
  button:disabled {{ opacity: 0.5; cursor: default; }}
  #status {{ color: #9aa0a6; font-size: 13px; }}
  textarea {{ width: 100%; height: 120px; background: #14161a; color: #e8eaed;
             border: 1px solid #3a4048; border-radius: 8px; font-family: ui-monospace, monospace; font-size: 12px; }}
  @media (max-width: 720px) {{ .grid {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="hint">Type a name for each move you're keeping, tick <b>trash</b> on the ones to delete, then hit <b>Submit</b>. Keepers get honest names for what they actually look like.</p>
<div class="grid">{''.join(cells)}
</div>
<div class="bar">
  <button id="submit">Submit picks</button>
  <button id="copy" class="secondary">Copy as text</button>
  <span id="status"></span>
</div>
<textarea id="fallback" style="display:none" readonly></textarea>
<script>
(function () {{
  var cells = Array.prototype.slice.call(document.querySelectorAll('.cell'));
  cells.forEach(function (c) {{
    var box = c.querySelector('.trashbox');
    box.addEventListener('change', function () {{ c.classList.toggle('trashed', box.checked); }});
  }});
  function collect() {{
    return cells.map(function (c) {{
      return {{
        id: c.getAttribute('data-id'),
        name: c.querySelector('.name').value.trim(),
        trash: c.querySelector('.trashbox').checked
      }};
    }});
  }}
  function payload() {{ return JSON.stringify({{ type: 'picksheet', results: collect() }}, null, 2); }}
  var sent = false;
  document.getElementById('submit').addEventListener('click', function () {{
    if (sent) return;
    var p = payload();
    var status = document.getElementById('status');
    if (window.hermes && typeof window.hermes.send === 'function') {{
      window.hermes.send(p);
      sent = true;
      document.getElementById('submit').disabled = true;
      status.textContent = 'Submitted ✓ — you can close this.';
    }} else {{
      var fb = document.getElementById('fallback');
      fb.style.display = 'block';
      fb.value = p;
      fb.select();
      try {{ document.execCommand('copy'); }} catch (e) {{}}
      status.textContent = 'No bridge here — text copied, paste it back to the agent.';
    }}
  }});
  document.getElementById('copy').addEventListener('click', function () {{
    var p = payload();
    var fb = document.getElementById('fallback');
    fb.style.display = 'block';
    fb.value = p;
    fb.select();
    try {{ document.execCommand('copy'); document.getElementById('status').textContent = 'Copied ✓'; }}
    catch (e) {{ document.getElementById('status').textContent = 'Select the text and copy manually.'; }}
  }});
}})();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Build a self-contained interactive pick sheet HTML.")
    ap.add_argument("--manifest", required=True, help="JSON manifest (title, columns, items[])")
    ap.add_argument("--out", required=True, help="output .html path")
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text())
    html_text = build_html(manifest)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text)
    n = len(manifest.get("items", []))
    size_mb = out.stat().st_size / 1e6
    print(f"wrote {out} ({n} items, {size_mb:.1f} MB)")
    if size_mb > 60:
        print("WARNING: page is large (>60 MB); consider fewer/smaller GIFs", file=sys.stderr)


if __name__ == "__main__":
    main()