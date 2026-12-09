"""Stage the six-lane floor against the exact known active screen predecessor."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import sys

from active_review_screen import REPO, screen_files
from active_screen_install import install
from stage_active_command_center import replace
from active_company_cards import observe_cards

logger=logging.getLogger(__name__)


def prepare(root, previous, work):
    # Reconstruct prior deployments, not guessed source anchors or a new site.
    prior, review=screen_files(root,previous)
    expected={**prior,**review}
    html=expected["web/index.html"]
    css=expected["web/style.css"]
    js=expected["web/app.js"]
    py=expected["studio/active_company_metrics.py"]
    html=replace(html,'<section id="company-measurements"',
        '<section id="penny-flex-floor" aria-label="Native production floor"></section>\n<section id="company-measurements"')
    js=(REPO/"scripts/active_company_cards.js").read_text()+"\n"+replace(
        js,"function renderCompanyMetrics(m){",
        "function renderCompanyMetrics(m){\n  renderPennyCards(m?.production_cards);")
    css+="\n"+(REPO/"scripts/active_company_cards.css").read_text()
    py=replace(py,"logger = logging.getLogger(__name__)",
        "from active_company_cards import observe_cards\n\nlogger = logging.getLogger(__name__)")
    py=replace(py,'            "schema": 1,',
        '            "schema": 1,\n            "production_cards": observe_cards(),')
    return expected,{"web/index.html":html,"web/app.js":js,"web/style.css":css,
        "studio/active_company_metrics.py":py,
        "studio/active_company_cards.py":(REPO/"scripts/active_company_cards.py").read_text()}


def apply(root,previous,work):
    if observe_cards() is None:
        raise ValueError("Existing headless MacBook board route unavailable")
    expected,desired=prepare(root,previous,work)
    originals={name:sha256(expected[name].encode()).hexdigest()
               for name in desired if name in expected}
    stage=work/"stage"
    stage.mkdir(mode=0o700)
    for name,raw in desired.items():
        path=stage/name
        path.parent.mkdir(parents=True,exist_ok=True)
        if name.endswith(".py"):
            compile(raw,name,"exec")
        path.write_text(raw,encoding="utf-8")
    subprocess.run(["node","--check",str(stage/"web/app.js")],check=True,timeout=10)
    (work/"files.json").write_text(json.dumps(sorted(desired)))
    install(root,work,originals=originals)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","previous","work"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    try:
        apply(*(getattr(args,k).resolve(strict=True) for k in ("root","previous","work")))
        print("Production floor installed; service restart and readback required")
        return 0
    except Exception as exc:
        logger.error("Production floor staging stopped (%s): %s",type(exc).__name__,exc)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
