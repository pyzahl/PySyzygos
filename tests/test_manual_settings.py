"""The manual's reference appendix (docs/manual/ch_reference.tex) documents every setting of the config template
and every site key: a new setting without its line in the manual fails here."""
import _testtmp  # noqa: F401  (temporary files in one folder, removed at exit)
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

TEMPLATE = os.path.join(ROOT, "src", "pysyzygos", "templates", "pysyzygos_config.py")
SITES = os.path.join(ROOT, "src", "pysyzygos", "templates", "sites_example.py")
MANUAL = os.path.join(ROOT, "docs", "manual", "ch_reference.tex")
SKIP = {"sites", "default_site"}        # imported from sites.py (described in the site section's text)


def template_names():
    """Top-level names the template assigns (not private _names)."""
    tree = ast.parse(open(TEMPLATE, encoding="utf-8").read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                out |= {n.id for n in ast.walk(t) if isinstance(n, ast.Name)}
        elif isinstance(node, ast.ImportFrom) and node.module == "targets":
            out |= {a.asname or a.name for a in node.names}
    return {n for n in out if not n.startswith("_")} - SKIP


def site_keys():
    """Site keys the code knows: the GUI's site fields, the horizon keys and the keys config.py and the template read."""
    from pysyzygos.gui_common import SITE_KEYS
    keys = {k for k, *_ in SITE_KEYS} - {"sensor_w_mm", "sensor_h_mm"} | {"sensor_mm"}
    src = open(os.path.join(ROOT, "src", "pysyzygos", "gui_site.py"), encoding="utf-8").read()
    keys |= set(re.findall(r'"(\w+)"', re.search(r"HZ_KEYS = \(([^)]*)\)", src).group(1)))
    for f in (TEMPLATE, os.path.join(ROOT, "src", "pysyzygos", "config.py")):
        keys |= set(re.findall(r'\bsite\.get\("(\w+)"', open(f, encoding="utf-8").read()))
        keys |= set(re.findall(r'\b_site\.get\("(\w+)"', open(f, encoding="utf-8").read()))
    return keys | {"lat", "lon", "ele", "name", "mpc_code"}


def documented():
    tex = open(MANUAL, encoding="utf-8").read()
    return {k.replace("\\_", "_") for k in re.findall(r"\\key\{([^}]*)\}", tex)}


def main():
    doc = documented()
    missing = sorted(template_names() - doc)
    assert not missing, f"settings not in docs/manual/ch_reference.tex: {missing}"
    missing = sorted(site_keys() - doc)
    assert not missing, f"site keys not in docs/manual/ch_reference.tex: {missing}"
    print(f"ok: {len(template_names())} settings and {len(site_keys())} site keys documented")


if __name__ == "__main__":
    main()
