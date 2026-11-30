#!/usr/bin/env python3
"""selftest - runs the shipped example end to end in a temporary folder and exercises one failure path.
exit code 0 = this install can read the example sources, verify, build, export (SVG / PNG / PDF) and refuse an invented element.
Usage: python3 scripts/selftest.py        (takes about 10-40 s; touches only a temp dir)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "examples")
FIGCTL = os.path.join(HERE, "figctl.py")


def run(args, env, stdin=None):
    return subprocess.run([sys.executable, FIGCTL] + args, input=stdin, capture_output=True, text=True, env=env, timeout=600)


def main():
    exp = json.load(open(os.path.join(EX, "expected.json"), encoding="utf-8"))
    tmp = tempfile.mkdtemp(prefix="figctl_selftest_")
    ok = True

    def check(cond, what):
        nonlocal ok
        print(("  ok    " if cond else "  FAIL  ") + what)
        ok = ok and bool(cond)

    try:
        inp, work, out = [os.path.join(tmp, d) for d in ("in", "work", "out")]
        shutil.copytree(os.path.join(EX, "input"), inp)
        env = dict(os.environ, FIGCTL_INPUT=inp, FIGCTL_WORK=work, FIGCTL_OUT=out)
        r = run(["prepare"], env)
        check(r.returncode == 0, "prepare runs (rc %d)" % r.returncode)
        spec = open(os.path.join(EX, "spec.txt"), encoding="utf-8").read()
        r = run(["spec"], env, spec)
        check(r.returncode == 0, "spec accepted (rc %d)" % r.returncode)
        r = run(["make"], env)
        check(r.returncode == 0, "make runs (rc %d)" % r.returncode)
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check(res.get("status") == exp["status"], "status %s (expected %s)" % (res.get("status"), exp["status"]))
        for f in ("figure.svg", "figure.png", "figure.pdf", "figure.source.json", "source_map.json", "edit_record.md", "result.json"):
            check(os.path.exists(os.path.join(out, f)) and os.path.getsize(os.path.join(out, f)) > 100, "file %s" % f)
        for k in ("case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"):
            check(k in res, "result.json has %s" % k)
        bad = [c for c in res.get("compliance_checks", []) if c["status"] == "fail"]
        check(not bad, "no failed compliance check%s" % ("" if not bad else ": " + ", ".join(c["check"] for c in bad)))
        # failure path: an invented element must be refused and left out of the figure
        r = run(["spec", "--label", "selftest: invented element"], env, open(os.path.join(EX, "bad-spec.txt"), encoding="utf-8").read())
        res2 = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check(res2.get("status") == "partial", "invented element -> status partial (got %s)" % res2.get("status"))
        check(any(exp["bad_code"] in e for e in res2.get("exceptions", [])), "exception %s reported" % exp["bad_code"])
        svg = open(os.path.join(out, "figure.svg"), encoding="utf-8").read()
        check(exp["invented"] not in svg, "invented label '%s' is NOT in the SVG" % exp["invented"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
