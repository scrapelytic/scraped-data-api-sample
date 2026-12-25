"""Sample dataset-delivery API for a guest article. Loopback only, standard library only, in-memory data.
Not part of the Scrapelytic app. Shows: schema with provenance, stable ids, snapshot cursors for a full fetch,
a naive time-based change feed that loses a row, and a change feed ordered by dataset version with a pinned upper bound."""
import json, base64, hmac, hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

COMMIT = {1: "2026-12-21T09:00:12.481Z", 2: "2026-12-21T15:00:07.114Z", 3: "2026-12-21T21:00:06.930Z"}  # one commit per run
KEEP = 1            # the server serves the current version and this many before it
state = {"version": 1}
H = {}              # id -> list of (version, record); "_chg" = the version in which the record last changed
def put(v, r): H.setdefault(r["id"], []).append((v, r))
def rec(i, name, price, stock, collected, v):
    return {"id": f"prd_{i}", "name": name, "price": price, "currency": "USD", "in_stock": stock,
            "source_url": f"https://shop.example.com/p/{i}", "collected_at": collected, "updated_at": COMMIT[v], "deleted_at": None, "_chg": v}
R1 = [(1001, "Trail Shoe 2", "89.00", True, "09:00:01.210"), (1002, "Trail Shoe 2 Wide", "94.00", True, "09:00:02.305"),
      (1003, "Road Shoe 5", "120.00", None, "09:00:03.150"), (1004, "Rain Shell", "149.50", False, "09:00:04.420"),
      (1005, "Wool Sock 3-Pack", "24.00", True, "09:00:05.095")]
for i, n, p, s, t in R1: put(1, rec(i, n, p, s, f"2026-12-21T{t}Z", 1))
def recollect(v, seen, changes):
    for i, t in seen.items():                       # collected_at always moves; updated_at only when a field changes
        r = dict(H[f"prd_{i}"][-1][1]); r["collected_at"] = f"2026-12-21T{t}Z"
        if i in changes: r.update(changes[i], updated_at=COMMIT[v], _chg=v)
        put(v, r)
def next_run():
    v = state["version"] + 1
    if v == 2:
        recollect(2, {1001: "15:00:01.180", 1002: "15:00:02.240", 1003: "15:00:03.330", 1005: "15:00:05.020"}, {1003: {"price": "109.00", "in_stock": True}})
        gone = dict(H["prd_1004"][-1][1]); gone.update(updated_at=COMMIT[2], deleted_at=COMMIT[2], _chg=2); put(2, gone)   # page is gone: tombstone
        put(2, rec(1006, "Trail Shoe 3", "99.00", True, "2026-12-21T15:00:06.105Z", 2))                                   # new product
    elif v == 3:
        recollect(3, {1001: "21:00:01.090", 1002: "21:00:02.110", 1003: "21:00:03.275", 1005: "21:00:04.300", 1006: "21:00:05.410"}, {1001: {"price": "85.00"}})
    else: return
    state["version"] = v
def at(v):
    out = []
    for vs in H.values():
        cur = [r for (ver, r) in vs if ver <= v]
        if cur: out.append(cur[-1])
    return out
SECRET = b"sample-key-for-the-article-only"       # a real server keeps this out of the code
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
sig = lambda body: b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest()[:9])
def enc(o):                                         # cursor = payload + "." + signature, so a client cannot build or edit one
    body = b64(json.dumps(o, separators=(",", ":")).encode())
    return body + "." + sig(body)
def dec(s):
    try:
        body, mac = s.split(".")
        if not hmac.compare_digest(mac, sig(body)): return None
        return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception: return None
def pick(r, fields):
    return {k: v for k, v in r.items() if not k.startswith("_") and (not fields or k == "id" or k in fields)}
def shape(r, fields=None):
    if r["deleted_at"]: return {"id": r["id"], "deleted": True, "deleted_at": r["deleted_at"], "updated_at": r["updated_at"]}
    return dict(pick(r, fields), deleted=False)
class App(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body):
        b = json.dumps(body, indent=2).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def err(self, code, c, m): self.send(code, {"error": {"code": c, "message": m}})
    def kept(self, v): return state["version"] - KEEP <= v <= state["version"]
    def do_POST(self):
        if urlparse(self.path).path == "/_demo/next-run": next_run(); return self.send(200, {"dataset_version": state["version"], "committed_at": COMMIT[state["version"]]})
        self.err(404, "not_found", "No such route.")
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        fields = [f for f in q.get("fields", "").split(",") if f]
        try: limit = max(1, min(int(q.get("limit", 100)), 1000))
        except ValueError: return self.err(400, "invalid_limit", "limit must be a whole number from 1 to 1000.")
        cur = state["version"]
        if u.path == "/v1/products":              # full fetch: every page reads the version pinned by the first request
            if "cursor" in q:
                c = dec(q["cursor"])
                if not c or "v" not in c: return self.err(400, "invalid_cursor", "The cursor is not one this API issued.")
                if not self.kept(c["v"]): return self.err(410, "snapshot_expired", "This snapshot is no longer kept. Start again without a cursor.")
                v, after = c["v"], c["after"]
            else: v, after = cur, ""
            rows = sorted([r for r in at(v) if r["deleted_at"] is None and r["id"] > after], key=lambda r: r["id"])
            page = rows[:limit]; more = len(rows) > limit
            return self.send(200, {"data": [pick(r, fields) for r in page], "snapshot": {"dataset_version": v, "committed_at": COMMIT[v]},
                                   "next_cursor": enc({"v": v, "after": page[-1]["id"]}) if more else None,
                                   "changes_cursor": None if more else enc({"from": v})})
        if u.path == "/v0/products/changes":      # naive: timestamp only, strictly greater
            since = q.get("updated_since")
            if not since: return self.err(400, "missing_updated_since", "Send updated_since as an ISO 8601 UTC time.")
            rows = sorted([r for r in at(cur) if r["updated_at"] > since], key=lambda r: (r["updated_at"], r["id"]))
            page = rows[:limit]
            return self.send(200, {"data": [shape(r, fields) for r in page], "next_updated_since": page[-1]["updated_at"] if page else since})
        if u.path == "/v1/products/changes":      # ordered by (version changed, id); the first page pins the upper bound
            if "cursor" in q:
                c = dec(q["cursor"])
                if not c or "from" not in c: return self.err(400, "invalid_cursor", "The cursor is not one this API issued.")
            elif "updated_since" in q:            # recovery entry point: inclusive, maps a time to a version boundary
                c = {"from": sum(1 for v in range(1, cur + 1) if COMMIT[v] < q["updated_since"])}
            else: return self.err(400, "missing_cursor", "Send the changes_cursor from a full fetch, or updated_since as an ISO 8601 UTC time.")
            frm, upto, after = c["from"], c.get("upto", cur), tuple(c.get("after") or (0, ""))
            if frm > cur or upto > cur: return self.err(400, "invalid_cursor", "The cursor is not one this API issued.")
            expired = (not self.kept(upto)) if "upto" in c else frm < cur - KEEP      # a sync in progress keeps its pinned bound; a new sync needs a start the server still keeps
            if expired: return self.err(410, "changes_expired", "This position is no longer kept. Run a full fetch and use its changes_cursor.")
            rows = sorted([r for r in at(upto) if frm < r["_chg"] <= upto and (r["_chg"], r["id"]) > after], key=lambda r: (r["_chg"], r["id"]))
            page = rows[:limit]; more = len(rows) > limit
            nxt = {"from": frm, "upto": upto, "after": [page[-1]["_chg"], page[-1]["id"]]} if more else {"from": upto}
            return self.send(200, {"data": [shape(r, fields) for r in page], "has_more": more, "through_version": upto, "next_cursor": enc(nxt)})
        self.err(404, "not_found", "No such route.")
if __name__ == "__main__": HTTPServer(("127.0.0.1", 8791), App).serve_forever()
