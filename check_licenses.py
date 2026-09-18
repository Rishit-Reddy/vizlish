#!/usr/bin/env python3
"""Check dependency licenses against our Apache-2.0 open-source allowlist.

    python check_licenses.py                      # this interpreter's env
    python check_licenses.py --site-packages P    # a specific venv
    python check_licenses.py --npm node_modules   # an npm tree
    python check_licenses.py --self-test          # verify the classifier

Exits 1 if anything is DENIED or UNREVIEWED, so it works as a CI gate.
"""
import argparse
import json
import re
import sys
from importlib.metadata import distributions
from pathlib import Path

# Anything matching DENY blocks an Apache-2.0 release. Checked before ALLOW,
# and LGPL before GPL so the substring doesn't swallow it.
DENY = [
    (r"\bagpl", "network copyleft — triggers on hosting, not just shipping"),
    (r"\blgpl", "linking copyleft — unsafe in a bundled JS build"),
    (r"\bgpl", "viral copyleft — forces the whole work to GPL"),
    (r"sspl|business source|\bbusl|commons clause", "source-available, not open source"),
    (r"cc-by-nc|noncommercial|non-commercial", "field-of-use restriction — fails OSI #6"),
    (r"academic|research use|evaluation only", "field-of-use restriction — fails OSI #6"),
    (r"proprietary|all rights reserved", "not redistributable"),
]

ALLOW = [
    r"\bmit\b|mit-0|mit-cmu",
    r"\bbsd\b|bsd-2|bsd-3|3-clause|2-clause|freebsd",
    r"\bisc\b",
    r"apache",
    r"\b0bsd\b|\bzlib\b|blueoak",
    r"unlicense|public domain|\bcc0\b",
    # attribution-only; shows up on data packages (browser tables, colour palettes)
    r"cc-by-4|cc-by-3|creative commons attribution",
    r"python software foundation|\bpsf\b|python-2\.0",
    # file-level copyleft: fine unmodified, and we don't modify them
    r"\bmpl\b|mozilla public|\bepl\b|eclipse public|\bcddl\b",
]

# Packages whose metadata is wrong, missing, or needs a recorded decision.
# Every entry is a decision someone made — keep the reason honest.
# ponytail: flat dict, no config file. If this grows past ~15 entries or needs
# per-environment scoping, move it to a licenses.toml and load it here.
ACKNOWLEDGED = {
    "python-dateutil": "metadata says only 'Dual License'; it is Apache-2.0 OR BSD-3-Clause",
    "docutils": "GPL component, but dev-only (arrives via twine) — not in the runtime closure",
    "text-unidecode": "Artistic/GPL dual, dev-only (via python-slugify) — not in the runtime closure",
    "mapbox-gl": "v1.13.x is BSD-3-Clause; verified in LICENSE.txt. v2+ is proprietary — do not upgrade",
    "colorbrewer": "'Apache-Style' — Apache-2.0 terms, non-standard metadata string",
    "@mapbox/jsonlint-lines-primitives": "no license field; upstream repo is MIT",
    "atomically": "no license field; upstream repo is MIT",
    "khroma": "no license field; upstream repo is MIT",
    "stack-trace": "no license field; upstream repo is MIT",
    "stubborn-fs": "no license field; upstream repo is MIT",
}


def classify(expr):
    """-> ('allow'|'deny'|'unknown', reason). Handles SPDX OR / AND."""
    if not expr or expr.strip().lower() in {"unknown", "", "see license in license.txt"}:
        return "unknown", "no usable license metadata"
    text = expr.strip().strip("()").lower()

    # OR means we may elect a branch: allowed if any branch is allowed.
    if " or " in text:
        parts = [classify(p) for p in text.split(" or ")]
        if any(v == "allow" for v, _ in parts):
            return "allow", "dual-licensed; we elect the permissive branch"
        return parts[0]

    # AND means every branch binds us.
    if " and " in text:
        parts = [classify(p) for p in text.split(" and ")]
        for verdict, reason in parts:
            if verdict != "allow":
                return verdict, reason
        return "allow", ""

    for pattern, reason in DENY:
        if re.search(pattern, text):
            return "deny", reason
    for pattern in ALLOW:
        if re.search(pattern, text):
            return "allow", ""
    return "unknown", "unrecognised license string"


def scan_python(site_packages):
    """Yield (name, license_string) from installed distributions."""
    dists = distributions(path=[str(site_packages)]) if site_packages else distributions()
    for dist in dists:
        name = dist.metadata["Name"]
        if not name:
            continue
        lic = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
        classifiers = [c for c in dist.metadata.get_all("Classifier") or [] if "License" in c]
        if (not lic or len(lic) > 60) and classifiers:
            lic = "; ".join(c.split("::")[-1].strip() for c in classifiers)
        yield name, lic.strip().replace("\n", " ")


def scan_npm(root):
    """Yield (name, license_string) from every package.json under a node_modules tree."""
    for pkg_json in Path(root).rglob("package.json"):
        # only package roots: <node_modules>/name/ or <node_modules>/@scope/name/
        parents = pkg_json.parents
        if not (parents[1].name == "node_modules"
                or (parents[1].name.startswith("@") and parents[2].name == "node_modules")):
            continue
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if not pkg.get("name"):
            continue
        lic = pkg.get("license") or pkg.get("licenses") or ""
        if isinstance(lic, list):
            lic = " OR ".join(x.get("type", str(x)) if isinstance(x, dict) else str(x) for x in lic)
        elif isinstance(lic, dict):
            lic = lic.get("type", "")
        yield pkg["name"], str(lic).strip()


def report(items):
    denied, unknown, acknowledged, allowed = [], [], [], 0
    for name, lic in sorted(set(items)):
        verdict, reason = classify(lic)
        if verdict == "allow":
            allowed += 1
        elif name in ACKNOWLEDGED:
            acknowledged.append((name, lic, ACKNOWLEDGED[name]))
        elif verdict == "deny":
            denied.append((name, lic, reason))
        else:
            unknown.append((name, lic, reason))

    print(f"\n  scanned {allowed + len(denied) + len(unknown) + len(acknowledged)} packages"
          f"  |  {allowed} clear  |  {len(acknowledged)} acknowledged"
          f"  |  {len(unknown)} to review  |  {len(denied)} blocking\n")

    if denied:
        print("  BLOCKING — incompatible with an Apache-2.0 open-source release")
        for name, lic, reason in denied:
            print(f"    {name:<34} {lic}\n      -> {reason}")
        print()
    if unknown:
        print("  NEEDS REVIEW — unrecognised or missing license metadata")
        for name, lic, reason in unknown:
            print(f"    {name:<34} {lic or '(none)'}  -> {reason}")
        print("    Check the upstream repo, then add it to ACKNOWLEDGED with a reason.\n")
    if acknowledged:
        print("  ACKNOWLEDGED — reviewed, recorded, not a blocker")
        for name, _, note in acknowledged:
            print(f"    {name:<34} {note}")
        print()

    ok = not denied and not unknown
    print("  PASS — stack is clear for Apache-2.0" if ok else "  FAIL — resolve the items above")
    return ok


def self_test():
    cases = [
        ("MIT", "allow"), ("BSD-3-Clause", "allow"), ("Apache-2.0", "allow"),
        ("BSD License", "allow"), ("Python Software Foundation License", "allow"),
        ("MPL-2.0", "allow"),                              # file-level copyleft is fine
        ("(MIT OR GPL-3.0-or-later)", "allow"),            # jszip: we elect MIT
        ("(MPL-2.0 OR Apache-2.0)", "allow"),
        ("Apache-2.0 OR BSD-2-Clause", "allow"),
        ("BSD-3-Clause AND MIT", "allow"),
        ("GPL-3.0", "deny"), ("AGPL-3.0", "deny"), ("LGPL-2.1", "deny"),
        ("GNU General Public License (GPL)", "deny"),
        ("CC-BY-NC-4.0", "deny"), ("Academic Use Only", "deny"), ("SSPL-1.0", "deny"),
        ("MIT AND GPL-3.0", "deny"),                       # AND binds us to both
        ("", "unknown"), ("SEE LICENSE IN LICENSE.txt", "unknown"), ("Weird-1.0", "unknown"),
    ]
    for expr, expected in cases:
        got, _ = classify(expr)
        assert got == expected, f"{expr!r}: expected {expected}, got {got}"
    print(f"self-test ok ({len(cases)} cases)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site-packages", action="append", default=[], metavar="PATH")
    ap.add_argument("--npm", action="append", default=[], metavar="PATH")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return 0

    items = []
    if not args.site_packages and not args.npm:
        items += list(scan_python(None))
    for path in args.site_packages:
        items += list(scan_python(path))
    for path in args.npm:
        items += list(scan_npm(path))

    return 0 if report(items) else 1


if __name__ == "__main__":
    sys.exit(main())
