"""iotahub.py against a stand-in of IOTA Hub's public API (the real call contracts: X-API-Key, cursor pages,
draft -> S3 form upload without the key -> finalize, errors with code/message/hint); the key file (mode 600,
masked display). No network."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import base64, io, json, os, stat, sys, tempfile, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import iotahub as H

calls = []


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(req, timeout=30, context=None):
    url, h = req.full_url, {k.lower(): v for k, v in req.header_items()}
    calls.append((req.get_method(), url, h, req.data))
    if url.startswith("https://s3.example/"):
        assert "x-api-key" not in h, "the key must never go to the upload URL"
        body_ = b"".join(iter(lambda: req.data.read(7), b""))                     # the body is streamed from disk
        assert len(body_) == len(req.data) == int(h["content-length"])
        assert b'name="key"' in body_ and (b'filename="report.json"' in body_ or b'filename="lc.csv"' in body_)
        return Resp(b"")
    assert h.get("x-api-key") == "iotahub_abcdef123456_SECRET"
    if url.endswith("/public/v1/events?limit=2") or "cursor=c1" in url:
        page = 2 if "cursor=c1" in url else 1
        return Resp(json.dumps(dict(items=[dict(event_id=f"e{page}a"), dict(event_id=f"e{page}b")],
                                    next_cursor="c1" if page == 1 else None)).encode())
    if url.endswith("/observations/drafts"):
        body = json.loads(req.data)
        assert body["auto_submit_when_clean"] is False and body["files"][0]["slot"] == "report"
        assert h.get("idempotency-key")
        for x in body["files"]:
            assert len(base64.b64decode(x["sha256"], validate=True)) == 32, x            # base64 of the digest, not hex
        return Resp(json.dumps(dict(observation=dict(observation_id="o1"), uploads=[
            dict(slot=f["slot"], upload_url="https://s3.example/up", fields=dict(key="k/" + f["filename"]))
            for f in body["files"]])).encode())
    if url.endswith("/observations/o1/finalize"):
        return Resp(b"")
    if url.endswith("/observations/o1"):
        return Resp(json.dumps(dict(observation_id="o1", submission_status="draft")).encode())
    if url.endswith("/observations/missing"):
        raise urllib.error.HTTPError(url, 404, "nf", {}, io.BytesIO(json.dumps(
            dict(code="not_found", message="No such observation", hint="check the id")).encode()))
    raise AssertionError(url)


hub = H.Hub(api_key="iotahub_abcdef123456_SECRET", base_url="https://api.example", opener=opener)
ev = hub.pages("/events", limit=2)
assert [e["event_id"] for e in ev] == ["e1a", "e1b", "e2a", "e2b"], ev
try:
    hub.observation("missing")
    raise AssertionError("no error")
except H.HubError as ex:
    assert ex.status == 404 and ex.code == "not_found" and ex.hint == "check the id"

d = tempfile.mkdtemp()
rep = os.path.join(d, "report.json")
open(rep, "w").write("{}")
lc = os.path.join(d, "lc.csv")
open(lc, "w").write("t,f\n")
obs = hub.create_draft([("report", rep), ("lightcurve", lc)])
assert obs["observation_id"] == "o1" and obs["submission_status"] == "draft"
assert [c[1].split("/public/v1")[-1] if "/public/v1" in c[1] else c[1] for c in calls[-5:]] == [
    "/observations/drafts", "https://s3.example/up", "https://s3.example/up", "/observations/o1/finalize",
    "/observations/o1"], calls[-5:]

k1 = next(c[2]["idempotency-key"] for c in calls if c[1].endswith("/drafts"))
hub.create_draft([("report", rep)])                                   # the same file again: a new draft, not a replay
assert [c for c in calls if c[1].endswith("/drafts")][-1][2]["idempotency-key"] != k1
ex = H.HubError(422, "validation_error", "no match", "see details",
                dict(errors=[dict(loc=["body", "files", 0, "sha256"], msg="not base64")], slot="report"))
assert str(ex) == "IOTA Hub 422 validation_error: no match: body.files.0.sha256: not base64; slot report", str(ex)
assert str(H.HubError(404, "x", "m", "h")) == "IOTA Hub 404 x: m (h)"

# a kind of attachment the Hub refuses is left out, the rest is uploaded; each target gets the file it names
svg, png = os.path.join(d, "a.svg"), os.path.join(d, "a.png")
open(svg, "w").write("<svg/>"), open(png, "w").write("png")
hb, sent, asked = H.Hub(api_key="k", base_url="http://x"), [], []


def call(method, path, params=None, body=None, idem=None):
    if path.endswith("/drafts"):
        asked.append([f["filename"] for f in body["files"]])
        if "a.svg" in asked[-1]:
            raise H.HubError(422, "validation_error", "blocked attachment type", "", dict(blocked_extension=".svg"))
        return dict(observation=dict(observation_id="o2"), uploads=[dict(slot=f["slot"], filename=f["filename"])
                                                                     for f in body["files"]][::-1])
    return dict(observation_id="o2")


hb._call = call
hb._s3_upload = lambda up, filename, path: sent.append((up["filename"], path))
obs = hb.create_draft([("report", rep), ("lightcurve", lc), ("attachment", svg), ("attachment", png)])
assert len(asked) == 2 and obs["_uploaded"] == [("report", rep), ("lightcurve", lc), ("attachment", png)], (asked, obs)
assert sorted(sent) == sorted((os.path.basename(p), p) for p in (rep, lc, png)), sent
try:
    hb.create_draft([("report", svg)])                                              # (the report itself: an error)
    raise AssertionError("no error")
except H.HubError:
    pass

# the streamed upload over real HTTP: a local server gets the whole body, the file's bytes unchanged
import http.server, threading
got = {}


class Srv(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        got.update(body=self.rfile.read(int(self.headers["Content-Length"])), te=self.headers.get("Transfer-Encoding"))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), Srv)
threading.Thread(target=srv.serve_forever, daemon=True).start()
big = os.path.join(d, "big.lc")
blob = os.urandom(3_000_001)
open(big, "wb").write(blob)
H.Hub(api_key="k", base_url="http://x")._s3_upload(dict(upload_url=f"http://127.0.0.1:{srv.server_port}/up", fields=dict(
    key="a/b", policy="p")), "big.lc", big)
srv.shutdown()
assert got["te"] is None and got["body"].count(blob) == 1 and got["body"].index(b'name="policy"') < got["body"].index(blob)
assert got["body"].endswith(b"--\r\n") and b"X-API-Key" not in got["body"]

# the key file: mode 600, masked display, removal
kf = os.path.join(d, "cfg", "iota_hub.json")
H.save_key("iotahub_fd3915aa_SECRETPART", path=kf)
assert stat.S_IMODE(os.stat(kf).st_mode) == 0o600 and H.load_config(kf)["api_key"].endswith("SECRETPART")
assert "SECRET" not in H.masked("iotahub_fd3915aa_SECRETPART") and H.masked("") == ""
H.save_key("", path=kf)
assert not os.path.exists(kf)
print("test_iotahub: ok")
