"""shaperecipes.py - shape-model sources described by data (a JSON recipe) instead of code, and discovery: a draft
recipe from a web page or an archive, to be reviewed before use.

A recipe only says WHERE the files are and WHICH of PySyzygos's own parsers reads them (shapeformats.py); it never
carries code. Every model a recipe delivers passes shapeformats.check_mesh before it is stored (closed surface,
centered, volume; its unit guessed when the recipe says 'auto'). A recipe source then behaves like the built-in
ones: a switch in the System tab (Shape models), its models in the shape picture, `pysyzygos shapes add <key>`.

Where recipes are read from (a later file of the same key wins):
  <package>/data/shape_recipes/*.json     shipped with PySyzygos
  <data folder>/shapes/recipes/*.json     your own (*.draft.json are drafts: listed, never used)

Recipe (format 1), JSON:
  {"format": 1, "key": "isam", "title": "...", "text": "...", "credit": "...", "licence": "...", "size": "...",
   "kind": "per_object",                       per_object: files per asteroid, fetched the first time its picture
                                               opens; archive: one zip with all models, downloaded when switched on
   "pause_s": 1.0,                             between requests (be kind to the server; >= 0.5)
   "units": "auto",                            km | m | unit_volume | auto (shapeformats.check_mesh guesses)
   "index": {"url": "https://.../list",        per_object: which asteroids it has (fetched when switched on)
             "regex": "ast=(?P<number>\\d+)(&id=(?P<id>\\d+))?"},
   "models": {"url": "https://.../page?id={id}",        optional: a page per asteroid listing its models
              "regex": "model=(?P<model>\\d+)"},        (else one model per asteroid, model = number)
   "mesh": {"url": "https://.../{model}/shape.obj", "format": "auto"},
   "spin": {"url": "https://.../{model}/spin.txt", "format": "damit"},   damit | keyvalue, or
           {"page": "https://.../{model}", "regex": {"lambda": "...(?P<v>[-0-9.]+)", "beta": ..., "period": ...,
            "t0": ..., "phi0": ...}},                    values read from a page (spin_fields names)
   "meta": {"page": "https://.../{model}", "regex": {"d_km": "...", "version": "...", "reference": "..."}},
   "archive": {"url": "https://.../models.zip",          archive kind: the members
               "mesh": "(?P<number>\\d+)_(?P<model>\\w+)\\.obj$",
               "spin": "{number}_{model}_spin\\.txt$", "spin_format": "keyvalue"}}
Placeholders in URLs: {number} (the asteroid's number), {id} (the index's id), {model}. Addresses must be https,
http or (tests) file.

Discovery (`pysyzygos shapes discover URL`): the page (or file, or zip) is fetched, links to mesh-like files are
tried with every parser, the best one checked, the asteroid number in the link found, and a draft recipe written to
shapes/recipes/<key>.draft.json with a report of what it found and what it could not. Rename it to <key>.json after
reading it to switch it on.
"""
import datetime as dt
import glob
import html as H
import json
import os
import re
import time
import urllib.parse

from pysyzygos import shapeformats as SF
from pysyzygos.version import __version__

FORMAT = 1
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
BUILTIN = {"jpl_radar", "damit", "dart"}
KINDS = ("per_object", "archive")
UNITS = ("auto", "km", "m", "unit_volume")
SCHEMES = ("https", "http", "file")
MIN_PAUSE_S = 0.5
RECIPES = "recipes"                       # in shapes/
PACKAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "shape_recipes")
DISCOVER_TRIES = 4                        # mesh-like links tried by discover
MAX_MODELS = 50                           # models per asteroid taken from a models page


def folder(root="."):
    """The recipes folder of the data folder.

    root: str, the data folder
    Returns: str
    """
    return os.path.join(root, "shapes", RECIPES)


def _url_ok(u):
    return isinstance(u, str) and urllib.parse.urlsplit(u).scheme in SCHEMES


def validate(r):
    """What is wrong with a recipe.

    r: dict, the recipe
    Returns: list of str (empty: usable)
    """
    p = []
    if not isinstance(r, dict):
        return ["not a JSON object"]
    if r.get("format") != FORMAT:
        p.append(f"format must be {FORMAT}")
    key = r.get("key", "")
    if not KEY_RE.match(str(key)):
        p.append("key: lower-case letters, digits and _ (2-31), starting with a letter")
    elif key in BUILTIN:
        p.append(f"key {key!r} is a built-in source")
    for k in ("title", "credit"):
        if not str(r.get(k, "")).strip():
            p.append(f"{k} missing")
    holes = []

    def walk(v, where):
        if isinstance(v, str) and "(fill in" in v:
            holes.append(where)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{where}.{k}" if where else k)
    walk({k: v for k, v in r.items() if not str(k).startswith("_")}, "")
    if holes:
        p.append("still to fill in: " + ", ".join(holes))
    if r.get("kind") not in KINDS:
        p.append(f"kind must be one of {', '.join(KINDS)}")
    if r.get("units", "auto") not in UNITS:
        p.append(f"units must be one of {', '.join(UNITS)}")
    try:
        if float(r.get("pause_s", 1.0)) < MIN_PAUSE_S:
            p.append(f"pause_s below {MIN_PAUSE_S}")
    except (TypeError, ValueError):
        p.append("pause_s is no number")

    def url(where, d, key="url"):
        if not isinstance(d, dict) or not _url_ok(d.get(key)):
            p.append(f"{where}.{key}: an https, http or file address")

    def rx(where, s):
        try:
            re.compile(s)
        except (re.error, TypeError) as e:
            p.append(f"{where}: bad regular expression ({e})")
    if r.get("kind") == "per_object":
        url("index", r.get("index"))
        rx("index.regex", (r.get("index") or {}).get("regex"))
        if "number" not in str((r.get("index") or {}).get("regex", "")):
            p.append("index.regex needs a group (?P<number>...)")
        if r.get("models"):
            url("models", r["models"])
            rx("models.regex", r["models"].get("regex"))
        url("mesh", r.get("mesh"))
        sp = r.get("spin")
        if not isinstance(sp, dict):
            p.append("spin missing (a shape without its pole and period cannot be turned to the event)")
        elif "url" in sp:
            url("spin", sp)
            if sp.get("format") not in SF.SPIN_PARSERS:
                p.append(f"spin.format must be one of {', '.join(SF.SPIN_PARSERS)}")
        elif "page" in sp:
            url("spin", sp, "page")
            for k, s in (sp.get("regex") or {}).items():
                rx(f"spin.regex.{k}", s)
        else:
            p.append("spin: url + format, or page + regex")
        fmt = (r.get("mesh") or {}).get("format", "auto")
        if fmt not in ("auto",) + tuple(SF.PARSERS):
            p.append(f"mesh.format must be auto or one of {', '.join(SF.PARSERS)}")
    elif r.get("kind") == "archive":
        a = r.get("archive")
        url("archive", a)
        if isinstance(a, dict):
            rx("archive.mesh", a.get("mesh"))
            if "number" not in str(a.get("mesh", "")):
                p.append("archive.mesh needs a group (?P<number>...)")
            if not a.get("spin"):
                p.append("archive.spin missing (a member name pattern of the spin file)")
            if a.get("spin_format") not in SF.SPIN_PARSERS:
                p.append(f"archive.spin_format must be one of {', '.join(SF.SPIN_PARSERS)}")
    return p


_CACHE = {}


def load(root=".", log=None):
    """The usable recipes (shipped, then the data folder's; drafts left out), each validated.

    root: str, the data folder
    log: callable(str) or None, told about recipes left out
    Returns: dict {key: recipe}
    """
    files = sorted(glob.glob(os.path.join(PACKAGE, "*.json"))) + sorted(glob.glob(os.path.join(folder(root), "*.json")))
    files = [f for f in files if not f.endswith(".draft.json")]
    sig = tuple((f, os.stat(f).st_mtime_ns) for f in files if os.path.isfile(f))
    if _CACHE.get("sig") == sig and log is None:
        return _CACHE["recipes"]
    out = {}
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                r = json.load(fh)
        except (OSError, ValueError) as e:
            if log:
                log(f"shapes: recipe {os.path.basename(f)} not read ({e})")
            continue
        bad = validate(r)
        if bad:
            if log:
                log(f"shapes: recipe {os.path.basename(f)} left out: " + "; ".join(bad))
            continue
        r["_file"] = f
        out[r["key"]] = r
    _CACHE.update(sig=sig, recipes=out)
    return out


def drafts(root="."):
    """The draft recipes (discover's output, not used).

    root: str, the data folder
    Returns: list of str, paths
    """
    return sorted(glob.glob(os.path.join(folder(root), "*.draft.json")))


def sources(root="."):
    """The recipes as entries of shapemodels.SOURCES.

    root: str, the data folder
    Returns: dict {key: dict(title, text, size, credit, recipe=True)}
    """
    return {k: dict(title=r["title"], text=r.get("text", ""), size=r.get("size", ""), credit=r["credit"],
                    recipe=True) for k, r in load(root).items()}


def _fill(template, **kw):
    """A URL or pattern with its placeholders filled ({number}, {id}, {model}; others left as they are).

    template: str
    kw: values (str)
    Returns: str
    """
    return re.sub(r"\{(number|id|model)\}", lambda m: str(kw.get(m.group(1), "")), template)


def _get_text(get, url):
    return get(url).decode("utf-8", "replace")


def _index_file(root, key):
    return os.path.join(root, "shapes", f"{key}_index.json")


def index(root, key):
    """A per_object recipe's asteroids (installed list).

    root: str, the data folder
    key: str
    Returns: dict {number str: id str ('' none)}, empty when not installed
    """
    try:
        with open(_index_file(root, key), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def parse_index(text, regex):
    """Asteroid numbers (and ids) from an index page.

    text: str, the page
    regex: str, with a group 'number' and optionally 'id'
    Returns: dict {number str: id str}
    """
    out = {}
    for m in re.finditer(regex, H.unescape(text)):
        gd = m.groupdict()
        n = str(int(gd["number"])) if (gd.get("number") or "").isdigit() else None
        if n and n not in out:
            out[n] = gd.get("id") or ""
    return out


def _meta_from_page(text, spec):
    out = {}
    t = H.unescape(text)
    for k, s in (spec or {}).items():
        m = re.search(s, t, flags=re.S)
        if m:
            v = m.groupdict().get("v", m.group(1) if m.groups() else m.group(0))
            out[k] = v.strip() if isinstance(v, str) else v
    if "d_km" in out:
        try:
            out["d_km"] = float(out["d_km"])
        except ValueError:
            out.pop("d_km")
    return out


def store(root, r, number, model, mesh_bytes, mesh_name, spin, extra=None, log=print):
    """Parse, check and store one model of a recipe.

    root: str, the data folder
    r: dict, the recipe
    number: str, the asteroid's number
    model: str, the model's id within the source
    mesh_bytes: bytes
    mesh_name: str, the file name (format detection)
    spin: dict, the own spin
    extra: dict or None, more model.json fields (d_km, version, reference, ...)
    log: callable(str)
    Returns: str (the model's folder) or None when the mesh fails the checks
    """
    from pysyzygos import shapemodels as SM
    V, F, fmt = SF.read_mesh(mesh_bytes, (r.get("mesh") or {}).get("format", "auto"), mesh_name)
    chk = SF.check_mesh(V, F)
    if not chk["ok"]:
        log(f"shapes: {r['key']} ({number}) model {model} not stored: " + "; ".join(chk["problems"]))
        return None
    units = r.get("units", "auto")
    units = chk["units"] if units == "auto" else units
    if units == "m":
        V, units = V / 1000.0, "km"
    V, F = SF.thin(V, F)
    meta = dict(source=r["key"], model_id=f"{number}_{model}" if str(model) != str(number) else str(number),
                target=str(number), name="", label="" if str(model) == str(number) else str(model),
                component="primary", units=units, spin=spin, reference=r.get("credit", ""),
                licence=r.get("licence", ""), url="", format=fmt, checks=chk["notes"],
                recipe=os.path.basename(r.get("_file", "")))
    meta.update(extra or {})
    return SM.save_model(root, meta, V, F)


def install(root, key, log=print, get=None):
    """Switch-on work of a recipe: the index (per_object) or every model (archive).

    root: str, the data folder
    key: str
    log: callable(str)
    get: callable(url) -> bytes, or None (shapemodels._get)
    Returns: int, asteroids listed or models stored
    """
    from pysyzygos import shapemodels as SM
    r = load(root)[key]
    get = get or SM._get
    if r["kind"] == "per_object":
        idx = parse_index(_get_text(get, r["index"]["url"]), r["index"]["regex"])
        if not idx:
            raise ValueError(f"{key}: no asteroid found in the index")
        SM._write_json(_index_file(root, key), idx)
        log(f"shapes: {r['title']}: {len(idx)} asteroids listed")
        return len(idx)
    a = r["archive"]
    members = SF.zip_members(get(a["url"]))
    names = {n: b for n, b in members}
    n_ok = 0
    for name, data in members:
        m = re.search(a["mesh"], name)
        if not m:
            continue
        gd = m.groupdict()
        number, model = str(int(gd["number"])), gd.get("model") or gd["number"]
        pat = _fill(a["spin"], number=gd["number"], model=gd.get("model") or "")
        sp = next((b for nm, b in names.items() if re.search(pat, nm)), None)
        if sp is None:
            log(f"shapes: {key} ({number}) {name}: no spin file, left out")
            continue
        try:
            if store(root, r, number, model, data, name, SF.SPIN_PARSERS[a["spin_format"]](sp), log=log):
                n_ok += 1
        except ValueError as e:
            log(f"shapes: {key} ({number}) {name}: {e}")
    log(f"shapes: {r['title']}: {n_ok} model(s) stored")
    return n_ok


def fetch(root, key, number, log=print, get=None):
    """A per_object recipe's models of one asteroid, fetched now (skipped when stored or not listed).

    root: str, the data folder
    key: str
    number: str
    log: callable(str)
    get: callable(url) -> bytes, or None
    Returns: int, models stored now
    """
    from pysyzygos import shapemodels as SM
    r = load(root).get(key)
    number = str(number).strip()
    if not r or r["kind"] != "per_object":
        return 0
    idx = index(root, key)
    if number not in idx or [p for p in SM.local_models(root, number) if os.sep + key + os.sep in p]:
        return 0
    get = get or SM._get
    pause = float(r.get("pause_s", 1.0))
    ids = dict(number=number, id=idx[number])
    if r.get("models"):
        page = _get_text(get, _fill(r["models"]["url"], **ids))
        models = []
        for m in re.finditer(r["models"]["regex"], H.unescape(page)):
            v = m.groupdict().get("model")
            if v and v not in models:
                models.append(v)
        models = models[:MAX_MODELS]
    else:
        models = [number]
    n = 0
    for model in models:
        kw = dict(ids, model=model)
        time.sleep(pause)
        try:
            sp = r["spin"]
            if "url" in sp:
                spin = SF.SPIN_PARSERS[sp["format"]](get(_fill(sp["url"], **kw)))
            else:
                spin = SF.spin_fields(_meta_from_page(_get_text(get, _fill(sp["page"], **kw)), sp["regex"]))
            extra = {}
            if r.get("meta"):
                extra = _meta_from_page(_get_text(get, _fill(r["meta"]["page"], **kw)), r["meta"].get("regex"))
            mesh_url = _fill(r["mesh"]["url"], **kw)
            extra["url"] = mesh_url
            if store(root, r, number, model, get(mesh_url), mesh_url.rsplit("/", 1)[-1], spin, extra, log):
                n += 1
        except (OSError, ValueError, KeyError) as e:
            log(f"shapes: {key} ({number}) model {model} not stored: {e}")
    log(f"shapes: {r['title']} ({number}): {n} model(s) stored")
    return n


# ------------------------------------------------------------------------------------------------- discovery
LINK_RE = re.compile(r"""(?:href|src)\s*=\s*["']([^"'#]+)["']""", re.I)


def links(page, base):
    """Absolute addresses of a page's links.

    page: str, HTML
    base: str, the page's address
    Returns: list of str (in order, once each)
    """
    out = []
    for h in LINK_RE.findall(page):
        u = urllib.parse.urljoin(base, H.unescape(h.strip()))
        if _url_ok(u) and u not in out:
            out.append(u)
    return out


def template_of(url, number):
    """A link as a URL template: the asteroid's number replaced by {number}.

    url: str
    number: str or None
    Returns: str (the URL itself when the number is not in it)
    """
    if not number:
        return url
    return re.sub(rf"(?<!\d){re.escape(number)}(?!\d)", "{number}", url, count=1)


def guess_number(text):
    """The asteroid number most likely meant in a link or file name: the first run of 1-6 digits outside dates
    (YYYY-MM-DD, YYYYMMDD) and version numbers ('v003').

    text: str
    Returns: str or None
    """
    text = re.sub(r"(?<!\d)(19|20)\d\d[-_]?[01]\d[-_]?[0-3]\d(?!\d)", " ", text)      # dates out
    for m in re.finditer(r"(?<![\dvV])(?<!\d\.)(\d{1,6})(?!\d|\.\d)", text):
        return str(int(m.group(1)))
    return None


def check_file(data, name="", r_km=None):
    """Read a file with every parser and check it: what discover and `shapes check` report.

    data: bytes
    name: str
    r_km: float or None, the asteroid's radius for the unit guess
    Returns: dict(ok, format, n_vertices, n_facets, check dict or None, error str)
    """
    try:
        V, F, fmt = SF.read_mesh(data, "auto", name)
    except (ValueError, IndexError) as e:
        for fmt in SF.PARSERS:                                    # sniff failed: try each
            try:
                V, F = SF.PARSERS[fmt](data)
                break
            except (ValueError, IndexError):
                continue
        else:
            return dict(ok=False, format="", n_vertices=0, n_facets=0, check=None, error=str(e))
    chk = SF.check_mesh(V, F, r_km)
    return dict(ok=chk["ok"], format=fmt, n_vertices=int(len(V)), n_facets=int(len(F)), check=chk, error="")


def _key_from(url):
    host = urllib.parse.urlsplit(url).netloc.split(":")[0]
    parts = [p for p in host.split(".") if p not in ("www", "com", "org", "edu", "net", "gov", "ac", "uk", "de", "pl",
                                                    "cz", "fr", "it")]
    k = re.sub(r"[^a-z0-9_]", "_", (parts[0] if parts else "source").lower())
    k = k if KEY_RE.match(k) and k not in BUILTIN else f"src_{k}"[:31]
    return k if KEY_RE.match(k) else "new_source"


def discover(url, get=None, log=print):
    """A draft recipe from an address: a page with links to shape files, a shape file itself, or a zip of them.

    url: str
    get: callable(url) -> bytes, or None (shapemodels._get)
    log: callable(str), the report as it goes
    Returns: dict(recipe dict (a draft: review before use), report list of str, ok bool)
    """
    from pysyzygos import shapemodels as SM
    get = get or SM._get
    rep = []

    def say(s):
        rep.append(s)
        log(s)
    data = get(url)
    name = url.rsplit("/", 1)[-1]
    key = _key_from(url)
    draft = dict(format=FORMAT, key=key, title=f"(draft) shapes from {urllib.parse.urlsplit(url).netloc}",
                 text="Drafted by `pysyzygos shapes discover`: check every field against the source's own "
                      "documentation (units, spin convention, time scale) before use.",
                 credit="(fill in: who made the models, how to cite them)", licence="(fill in)", size="",
                 pause_s=1.0, units="auto", drafted=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 drafted_by=f"PySyzygos {__version__}", source_url=url)
    if data[:4] == b"PK\x03\x04":                                 # a zip archive
        members = SF.zip_members(data)
        meshes = []
        for n, b in members:
            if n.lower().endswith(SF.MESH_EXT) and len(meshes) < 50:
                c = check_file(b, n)
                if c["format"]:
                    meshes.append((n, c))
        say(f"zip: {len(members)} files, {len(meshes)} readable as meshes")
        for n, c in meshes[:5]:
            say(f"  {n}: {c['format']}, {c['n_facets']:,} facets, "
                + ("checks passed" if c["ok"] else "; ".join(c["check"]["problems"])))
        spins = [n for n, _ in members if re.search(r"spin|pole|rot", n, re.I)]
        say(f"  spin-like files: {', '.join(spins[:5]) or 'none found'}")
        if meshes:
            n0 = meshes[0][0]
            num = guess_number(os.path.basename(n0))
            pat = re.escape(n0).replace(re.escape(num), "(?P<number>\\d+)", 1) if num else re.escape(n0)
            draft.update(kind="archive", archive=dict(url=url, mesh=pat + "$",
                                                      spin="(fill in: the spin file's name, {number})",
                                                      spin_format="keyvalue"))
        return dict(recipe=draft, report=rep, ok=bool(meshes))
    c = check_file(data, name)
    if c["format"] and c["n_facets"] >= 20:                      # the address is a shape file itself
        say(f"{name}: a {c['format']} mesh, {c['n_vertices']:,} vertices, {c['n_facets']:,} facets; "
            + ("checks passed" if c["ok"] else "problems: " + "; ".join(c["check"]["problems"])))
        if c["check"]:
            say(f"  size {2 * c['check']['r_eq']:.4g} (volume-equivalent diameter, in the file's unit); "
                f"unit guess: {c['check']['units']}" + "".join(f"; {x}" for x in c["check"]["notes"]))
        num = guess_number(name)
        draft.update(kind="per_object", mesh=dict(url=template_of(url, num), format=c["format"]),
                     index=dict(url="(fill in: a page listing the asteroids)", regex="(?P<number>\\d+)"),
                     spin=dict(url="(fill in)", format="keyvalue"))
        say(f"  asteroid number in the address: {num or 'not found'}")
        return dict(recipe=draft, report=rep, ok=c["ok"])
    page = data.decode("utf-8", "replace")
    found = links(page, url)
    cand = [u for u in found if urllib.parse.urlsplit(u).path.lower().endswith(SF.MESH_EXT)]
    say(f"page: {len(found)} links, {len(cand)} to mesh-like files")
    best = None
    for u in cand[:DISCOVER_TRIES]:
        try:
            c = check_file(get(u), u.rsplit("/", 1)[-1])
        except OSError as e:
            say(f"  {u}: not fetched ({e})")
            continue
        say(f"  {u}: " + (f"{c['format']}, {c['n_facets']:,} facets, "
                          + ("checks passed" if c["ok"] else "; ".join(c["check"]["problems"]))
                          if c["format"] else f"no mesh ({c['error']})"))
        if c["ok"] and best is None:
            best = (u, c)
    spin_links = [u for u in found if re.search(r"spin|pole|rotation", u, re.I)]
    say(f"  spin-like links: {len(spin_links)}" + (f" (e.g. {spin_links[0]})" if spin_links else ""))
    numbers = sorted({n for n in (guess_number(urllib.parse.urlsplit(u).path + "?" + urllib.parse.urlsplit(u).query)
                                  for u in found) if n}, key=int)
    say(f"  asteroid numbers seen in links: {len(numbers)}" + (f" ({', '.join(numbers[:8])} ...)" if numbers else ""))
    if best:
        u, c = best
        num = guess_number(u.rsplit("/", 1)[-1]) or guess_number(u)
        tmpl = template_of(u, num)
        rx = re.escape(tmpl).replace(re.escape("{number}"), "(?P<number>\\d+)")
        draft.update(kind="per_object", index=dict(url=url, regex=rx),
                     mesh=dict(url=tmpl, format=c["format"]),
                     spin=dict(url=template_of(spin_links[0], num) if spin_links else "(fill in)",
                               format="keyvalue"))
        say(f"  draft: meshes at {tmpl}")
    elif not cand:
        say("  no shape files linked from this page: try the page of one asteroid, or the download page")
    return dict(recipe=draft, report=rep, ok=best is not None)


def save_draft(root, result):
    """Write discover's draft next to the recipes (never used until renamed to <key>.json).

    root: str, the data folder
    result: dict from discover
    Returns: str, the draft's path
    """
    from pysyzygos import shapemodels as SM
    r = dict(result["recipe"], _report=result["report"])
    path = os.path.join(folder(root), f"{r['key']}.draft.json")
    SM._write_json(path, r)
    return path
