from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from run_stage2_38_flag_and_vada_pav import OUT_REVIEW_CSV, S38_ROOT
from sync_stage2_8b_review_progress import read_csv_rows, write_csv_rows


LOCK = threading.Lock()
ALLOWED = {"KEEP", "FLAG", "REJECT"}

HTML_PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>NutriScan Stage 2.38 — Vada Pav Human Review</title>
<style>
  body { margin:0; font-family:system-ui,sans-serif; background:#0f172a; color:#f8fafc; padding:18px; }
  .top { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin-bottom:14px; }
  .pill { background:#1e293b; border:1px solid #334155; padding:4px 10px; border-radius:999px; font-size:13px; }
  .wrap { display:flex; gap:18px; align-items:flex-start; }
  .imgbox { flex:1.3; background:#020617; border:1px solid #334155; border-radius:12px; padding:12px; text-align:center; }
  .imgbox img { max-width:100%; max-height:72vh; object-fit:contain; }
  .meta { flex:1; background:#1e293b; border:1px solid #334155; border-radius:12px; padding:16px; display:flex; flex-direction:column; gap:9px; font-size:13px; }
  a { color:#60a5fa; word-break:break-all; }
  button { border:0; border-radius:8px; padding:10px 14px; color:#fff; font-weight:700; cursor:pointer; }
  .k { background:#16a34a; flex:1; } .f { background:#d97706; flex:1; } .r { background:#dc2626; flex:1; } .n { background:#334155; }
  textarea { background:#0f172a; color:#f8fafc; border:1px solid #334155; border-radius:6px; padding:8px; width:100%; }
</style></head>
<body>
  <div class="top">
    <h2 style="margin:0;">Stage 2.38 — Vada Pav Completion Review (48 / 50 Baseline -> Need >= 2 KEEP)</h2>
    <span class="pill" id="prog">Loading...</span>
    <span class="pill">Keys: K=KEEP | F=FLAG | R=REJECT | &larr;/&rarr;=Nav</span>
  </div>
  <div id="main" class="wrap"></div>
<script>
let ITEMS = [];
let IDX = 0;

async function load() {
  const res = await fetch('/api/queue');
  ITEMS = await res.json();
  const firstUnrev = ITEMS.findIndex(x => !x.human_decision);
  if (firstUnrev >= 0) IDX = firstUnrev;
  render();
}

async function decide(cid, dec) {
  const notes = document.getElementById('notes').value.trim();
  const res = await fetch('/api/decide', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({candidate_id:cid, human_decision:dec, reviewer_notes:notes})
  });
  if (!res.ok) { alert('Save error'); return; }
  ITEMS = await res.json();
  if (IDX < ITEMS.length - 1) IDX++;
  render();
}

function render() {
  const keeps = ITEMS.filter(x => x.human_decision === 'KEEP').length;
  const rev = ITEMS.filter(x => x.human_decision).length;
  document.getElementById('prog').textContent = `Reviewed: ${rev}/${ITEMS.length} | New KEEP: ${keeps} (Vada Pav Total = ${48 + keeps}/50)`;
  const m = document.getElementById('main');
  if (!ITEMS.length) { m.textContent = 'No items in queue.'; return; }
  const it = ITEMS[IDX];
  m.innerHTML = `
    <div class="imgbox">
      <img src="/image?candidate_id=${encodeURIComponent(it.candidate_id)}">
      <div style="margin-top:10px;display:flex;gap:10px;justify-content:center;align-items:center;">
        <button class="n" onclick="if(IDX>0){IDX--;render();}">&larr; Prev</button>
        <span class="pill">Item ${IDX+1} of ${ITEMS.length}</span>
        <button class="n" onclick="if(IDX<ITEMS.length-1){IDX++;render();}">Next &rarr;</button>
      </div>
    </div>
    <div class="meta">
      <div><b>Candidate ID:</b> ${it.candidate_id}</div>
      <div><b>Filename:</b> ${it.filename}</div>
      <div><b>Status:</b> ${it.human_decision || it.collection_status}</div>
      <div><b>Dimensions & Blur:</b> ${it.image_dimensions} | blur=${it.blur_score}</div>
      <div><b>License:</b> ${it.license} (<a href="${it.license_url}" target="_blank">terms</a>)</div>
      <div><b>Creator:</b> ${it.creator}</div>
      <div><b>Source URL:</b> <a href="${it.source_url}" target="_blank">${it.source_url}</a></div>
      <div><b>Notes:</b><textarea id="notes" rows="3">${it.reviewer_notes || ''}</textarea></div>
      <div style="display:flex;gap:10px;">
        <button class="k" onclick="decide('${it.candidate_id}','KEEP')">KEEP (K)</button>
        <button class="f" onclick="decide('${it.candidate_id}','FLAG')">FLAG (F)</button>
        <button class="r" onclick="decide('${it.candidate_id}','REJECT')">REJECT (R)</button>
      </div>
    </div>`;
}
document.addEventListener('keydown', e => {
  if (document.activeElement.tagName === 'TEXTAREA') return;
  if (!ITEMS.length) return;
  if (e.key === 'ArrowLeft' && IDX > 0) { IDX--; render(); }
  else if (e.key === 'ArrowRight' && IDX < ITEMS.length - 1) { IDX++; render(); }
  else if (e.key.toLowerCase() === 'k') decide(ITEMS[IDX].candidate_id, 'KEEP');
  else if (e.key.toLowerCase() === 'f') decide(ITEMS[IDX].candidate_id, 'FLAG');
  else if (e.key.toLowerCase() === 'r') decide(ITEMS[IDX].candidate_id, 'REJECT');
});
load();
</script></body></html>
"""


def make_handler(queue_csv: Path):
    rows_init = read_csv_rows(queue_csv)
    paths_by_id = {r["candidate_id"]: Path(r["local_image_path"]) for r in rows_init}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _json(self, code: int, data) -> None:
            raw = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            p = urllib.parse.urlparse(self.path)
            if p.path in ("/", "/index.html"):
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if p.path == "/api/queue":
                with LOCK:
                    self._json(200, read_csv_rows(queue_csv))
                return
            if p.path == "/image":
                cid = (urllib.parse.parse_qs(p.query).get("candidate_id") or [""])[0]
                ip = paths_by_id.get(cid)
                if not ip or not ip.is_file():
                    self.send_error(404)
                    return
                raw = ip.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(str(ip))[0] or "image/jpeg")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_error(404)

        def do_POST(self):
            if self.path != "/api/decide":
                self.send_error(404)
                return
            ln = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(ln).decode("utf-8"))
            cid = str(payload.get("candidate_id") or "")
            dec = str(payload.get("human_decision") or "").upper()
            notes = str(payload.get("reviewer_notes") or "").strip()
            if dec not in ALLOWED:
                self._json(400, {"error": "Invalid decision"})
                return
            with LOCK:
                rows = read_csv_rows(queue_csv)
                for r in rows:
                    if r["candidate_id"] == cid:
                        r["human_decision"] = dec
                        r["reviewer_notes"] = notes
                        break
                write_csv_rows(queue_csv, list(rows[0].keys()), rows)
                self._json(200, rows)

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8738)
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), make_handler(OUT_REVIEW_CSV))
    print(f"Stage 2.38 Vada Pav Review UI at http://{args.host}:{args.port}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
