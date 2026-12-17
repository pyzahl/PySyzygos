"""iotahub.py - IOTA Hub's public API (https://iota-hub.com/developers): read events and observations, and create a
draft of an own observation from its files. Standard library only (net.urlopen); the official client `iota-hub`
is not needed.

The API key lives in the user's settings folder, never in the data folder or the repository:
home.config_dir()/iota_hub.json {"api_key": ..., "base_url": ...}, mode 600 (`save_key`). Keys are made on
https://iota-hub.com/developers/keys with the permissions read and/or observations:write.

Upload (files only: the Hub reads every observation detail from the report file, here a Tangra JSON report,
tangra_report.py): `create_draft` declares the files -> each file is POSTed to its S3 upload URL with the returned
form fields (without our key) -> `finalize` -> the Hub runs its checks (`get_observation` until checks are done) ->
`submit` only on the user's click (never auto_submit_when_clean). Every POST carries an Idempotency-Key.
Facts checked 2026-11-29 with the user's key (GET only): events and observations of all observers are readable,
others' station positions (report_site) are not.
"""
from pysyzygos.version import __version__
import base64, hashlib, io, json, os, tempfile, urllib.error, urllib.parse, urllib.request, uuid
from pysyzygos import net, urls as U

FILE = "iota_hub.json"
API = "/public/v1"
AGENT = f"PySyzygos/{__version__}"


class _Parts:
    """A request body of several parts read one after the other (bytes, or a file on disk by its path), so a 500 MB
    aperture record is never in memory. len() = the whole size (Content-Length); read(n) as a file."""

    def __init__(self, *parts):
        self.parts = [p for p in parts if not isinstance(p, bytes) or p]
        self.size = sum(len(p) if isinstance(p, bytes) else os.path.getsize(p) for p in self.parts)
        self.todo, self.cur = list(self.parts), None

    def __len__(self):
        return self.size

    def read(self, n=-1):
        out = []
        while n != 0:
            if self.cur is None:
                if not self.todo:
                    break
                p = self.todo.pop(0)
                self.cur = io.BytesIO(p) if isinstance(p, bytes) else open(p, "rb")
            b = self.cur.read(n)
            if b:
                out.append(b)
                n = n - len(b) if n > 0 else n
            if not b or n < 0:
                self.cur.close()
                self.cur = None
        return b"".join(out)

    def close(self):
        if self.cur is not None:
            self.cur.close()
            self.cur = None


def _sha256(path):
    """The SHA-256 digest of a file, read in blocks.

    path: str
    Returns: bytes"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.digest()


class HubError(Exception):
    """An API error: status, code (the Hub's error code), message, hint, details (dict: the fields it names)."""

    def __init__(self, status, code="", message="", hint="", details=None):
        what = detail_text(details)
        super().__init__(f"IOTA Hub {status} {code}: {message}" + (f": {what}" if what else f" ({hint})" if hint else ""))
        self.status, self.code, self.message, self.hint, self.details = status, code, message, hint, details or {}


def detail_text(details):
    """The details of an API error as text: each schema error as 'field: what is wrong', other members as 'key value'.

    details: dict or None, the error answer's details
    Returns: str ('' without any)"""
    if not isinstance(details, dict):
        return ""
    out = [f"{'.'.join(str(x) for x in e.get('loc') or [])}: {e.get('msg') or e.get('type') or '?'}"
           if isinstance(e, dict) else str(e) for e in details.get("errors") or []]
    out += [f"{k} {v}" for k, v in details.items() if k != "errors" and v not in (None, "", [], {})]
    return "; ".join(out)[:800]


def key_file():
    from pysyzygos import home
    return os.path.join(home.config_dir(), FILE)


def load_config(path=None):
    """{'api_key': ..., 'base_url': ...} or {} when not set."""
    try:
        with open(path or key_file(), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_key(api_key, base_url=None, path=None):
    """Store the key (mode 600, atomic). An empty key removes the setting. Returns the path."""
    path = path or key_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not str(api_key or "").strip():
        if os.path.exists(path):
            os.remove(path)
        return path
    d = dict(load_config(path), api_key=str(api_key).strip(), base_url=base_url or load_config(path).get(
        "base_url") or U.URL_IOTA_HUB)
    fd, tmp = tempfile.mkstemp(prefix=".iota_hub-", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


def masked(api_key):
    """The key as shown on screen: its public id part, the secret hidden ('iotahub_fd39…_****')."""
    k = str(api_key or "")
    parts = k.split("_")
    return f"{parts[0]}_{parts[1][:6]}…_****" if len(parts) >= 3 else ("****" if k else "")


class Hub:
    """A connection: Hub() reads the stored key; Hub(api_key=..., base_url=...) for tests and other keys."""

    def __init__(self, api_key=None, base_url=None, opener=None, timeout=30):
        cfg = load_config() if api_key is None else {}
        self.key = api_key if api_key is not None else cfg.get("api_key")
        self.base = (base_url or cfg.get("base_url") or U.URL_IOTA_HUB).rstrip("/")
        self.open = opener or net.urlopen
        self.timeout = timeout
        if not self.key:
            raise HubError(0, "no_key", f"no IOTA Hub API key set ({key_file()})")

    def _call(self, method, path, params=None, body=None, idem=None):
        url = self.base + API + path
        if params:
            q = []
            for k, v in params.items():
                if v is None or v == "":
                    continue
                for x in (v if isinstance(v, (list, tuple)) else [v]):
                    q.append((k, str(x).lower() if isinstance(x, bool) else str(x)))
            url += "?" + urllib.parse.urlencode(q)
        h = {"X-API-Key": self.key, "Accept": "application/json", "User-Agent": AGENT}
        data = None
        if body is not None or method == "POST":
            data = json.dumps(body if body is not None else {}).encode("utf-8") if body is not None else b""
            if body is not None:
                h["Content-Type"] = "application/json"
        if idem:
            h["Idempotency-Key"] = idem
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with self.open(req, timeout=self.timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                err = json.loads(raw)
            except ValueError:
                err = {}
            if e.code == 429:
                err.setdefault("hint", f"retry after {e.headers.get('Retry-After', '?')} s")
            raise HubError(e.code, err.get("code", ""), err.get("message", raw[:200].decode("utf-8", "replace")),
                           err.get("hint", ""), err.get("details"))
        return json.loads(raw) if raw.strip() else None

    # ---------------------------------------------------------------- read (permission: read)
    def pages(self, path, limit=100, max_items=1000, **params):
        """All items of a list endpoint, following next_cursor, at most max_items."""
        out, cursor = [], None
        while len(out) < max_items:
            d = self._call("GET", path, dict(params, limit=limit, cursor=cursor))
            out += d.get("items") or []
            cursor = d.get("next_cursor")
            if not cursor:
                break
        return out[:max_items]

    def events(self, **params):
        """Events (date_from, date_to, asteroid_id, asteroid_name, star_id, status, observer_names, ...)."""
        return self.pages("/events", **params)

    def event(self, event_id):
        return self._call("GET", f"/events/{urllib.parse.quote(event_id)}")

    def observations(self, **params):
        """Observations (observer_names, submission_status draft|submitted, asteroid_id, date_from, ...)."""
        return self.pages("/observations", **params)

    def observation(self, obs_id):
        return self._call("GET", f"/observations/{urllib.parse.quote(obs_id)}")

    def check(self, asteroid_name, star_id, observed_date, **extra):
        """Is this observation already on the Hub? -> found: observation | event | none."""
        return self._call("POST", "/observations/check", body=dict(
            {k: v for k, v in extra.items() if v not in (None, "")}, asteroid_name=asteroid_name, star_id=star_id,
            observed_date=observed_date))

    # ---------------------------------------------------------------- write (permission: observations:write)
    def create_draft(self, files, idem=None):
        """Declare the files, upload each to its S3 URL and finalize. An attachment of a kind the Hub refuses
        (blocked_extension) is left out and the rest declared again: it must not cost the whole draft.

        files: list of (slot, path), slot report | lightcurve | log | vizier | aperture_record | attachment
        idem: str or None, the idempotency key (None: a new one)
        Returns: dict, the observation; its key '_uploaded' is the list of (slot, path) sent. Raises HubError"""
        files = list(files)
        while True:
            try:
                return self._create_draft(files, idem)
            except HubError as ex:
                bad = str(ex.details.get("blocked_extension") or "").lower().lstrip(".")
                keep = [(s, p) for s, p in files if not (s == "attachment" and bad and p.lower().endswith("." + bad))]
                if not bad or len(keep) == len(files):
                    raise
                files, idem = keep, None

    def _create_draft(self, files, idem):
        """create_draft with exactly these files."""
        decl = [dict(slot=slot, filename=os.path.basename(p), size=os.path.getsize(p),
                     sha256=base64.b64encode(_sha256(p)).decode()) for slot, p in files]         # (base64, not hex)
        idem = idem or uuid.uuid4().hex     # per upload: the Hub answers a key used before (24 h) with its old answer,
        #                                     so the same files again would give a draft deleted meanwhile
        made = self._call("POST", "/observations/drafts", body=dict(files=decl, auto_submit_when_clean=False),
                          idem=idem)
        obs = made.get("observation") or {}
        ups, todo = list(made.get("uploads") or []), list(files)
        for k, up in enumerate(ups):                # each target names its file; without a name: in the order declared
            i = next((i for i, (s, p) in enumerate(todo) if up.get("filename") == os.path.basename(p)
                      and up.get("slot", s) == s), 0)
            p = todo.pop(i)[1]
            self._s3_upload(up, os.path.basename(p), p)
        self._call("POST", f"/observations/{urllib.parse.quote(obs['observation_id'])}/finalize",
                   idem=idem + "-finalize")
        return dict(self.observation(obs["observation_id"]), _uploaded=list(files))

    def _s3_upload(self, up, filename, path):
        """POST multipart/form-data to the upload URL: every form field unchanged, the file last; never our key.

        up: dict, the Hub's upload target (upload_url, fields)
        filename: str, as declared
        path: str, the file (streamed)
        Returns: None; raises HubError"""
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (up.get("fields") or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n".encode())
        body = _Parts(b"".join(parts), path, f"\r\n--{boundary}--\r\n".encode())
        req = urllib.request.Request(up["upload_url"], data=body, method="POST", headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": AGENT,
            "Content-Length": str(len(body))})
        try:
            with self.open(req, timeout=max(self.timeout, 120)) as r:
                r.read()
        except urllib.error.HTTPError as e:
            raise HubError(e.code, "upload_failed", f"{filename}: {e.read()[:200].decode('utf-8', 'replace')}")
        finally:
            body.close()

    def delete_draft(self, obs_id):
        return self._call("DELETE", f"/observations/{urllib.parse.quote(obs_id)}")

    def submit(self, obs_id):
        """Submit a draft (the user's click only)."""
        return self._call("POST", f"/observations/{urllib.parse.quote(obs_id)}/submit", body={},
                          idem=f"submit-{obs_id}")


def report_files(folder):
    """[(slot, path)] of a stored report folder (tangra_report.store): report.json, its light curve, log and
    attachments, as received.json lists them."""
    out = [("report", os.path.join(folder, "report.json"))]
    try:
        with open(os.path.join(folder, "received.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        meta = {}
    for f in meta.get("files") or []:
        out.append((f["part"], os.path.join(folder, f["name"])))
    return out
