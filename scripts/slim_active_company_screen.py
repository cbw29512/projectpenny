"""Slim the existing physical dashboard; no AI service or task changes."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import subprocess

from active_screen_install import checked, install
from stage_active_command_center import replace
from patch_active_card_evidence import patch_evidence, patch_lanes

logger=logging.getLogger(__name__)
REPO=Path(__file__).resolve().parents[1]
FILES=("web/index.html","web/app.js","web/style.css")
CARD_SOURCE="studio/active_company_cards.py"
HIDE=frozenset(("NAS CLIPS","VISION TOK/S · LAST","VISION TOK/S - LAST",
                "VISION TOK/S LAST","1D / 7D / 30D MEDIAN"))
CSS="""
/* Owner operational screen: retain one floor, role strip and critical health. */
.penny-ops-hidden{display:none!important}
.bottom.penny-ops-single{grid-template-columns:minmax(0,1fr)}
.penny-input-requests{grid-column:1/-1;min-width:0;overflow:hidden}
.penny-input-requests small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#company-measurements{grid-template-columns:repeat(3,minmax(0,1fr))}
main{grid-template-rows:auto auto minmax(0,1fr) auto}
.company-measure b{font-size:clamp(.7rem,1vw,1rem)}
.company-measure span{font-size:clamp(.8rem,1.2vw,1.15rem)}
.company-measure small{font-size:clamp(.65rem,.85vw,.85rem)}
"""


def transform(html,js,css,*,legacy,slim):
    """Refuse unknown renderer revisions instead of deleting unseen code."""
    try:
        expected=replace(legacy,"function renderCompanyMetrics(m){",
            "function renderCompanyMetrics(m){\n  renderPennyCards(m?.production_cards);")
        if "pennyOpsProject" in js:
            raise ValueError("Operational screen is already patched")
        js=replace(js,expected,slim)
        html=replace(html,"NUCBOX <span>RESEARCH &amp; QC</span>",
                     "NUCBOX <span>RESEARCH</span>")
        html=replace(html,"MACBOOK AI <span>PRODUCTION</span>",
                     "MACBOOK AI <span>PENNY &amp; QC</span>")
        html=replace(html,"OWNER ATTENTION","BLOCKERS / ALERTS")
        # Existing metric helper keeps backend values and all other cards.
        # Only exact labels from the observed old screen are hidden.
        hidden=[]
        def hide(match):
            if match.group(2).strip().upper() not in HIDE:
                return match.group(0)
            hidden.append(match.group(2))
            return "pennyOpsHiddenMetric("+match.group(1)+match.group(2)+match.group(1)
        js=re.sub(r"\bmetric\(\s*(['\"])([^'\"]+)\1",hide,js)
        if "feed.cards.length+' native cards · '" in js:
            js=replace(js,"feed.cards.length+' native cards · '",
                       "feed.cards.length+' production cards · '")
        return dict(zip(FILES,(html,js,css+"\n"+CSS))),hidden
    except Exception:
        logger.exception("Operational screen source refused")
        raise


def stage(root,work,*,apply=False):
    try:
        if root==work or work.is_relative_to(root) or root.is_relative_to(work):
            raise ValueError("Use a separate private stage directory")
        original={name:checked(root,name).read_bytes() for name in FILES}
        desired,hidden=transform(*(original[name].decode("utf-8") for name in FILES),
            legacy=(REPO/"scripts/active_company_review.js").read_text(),
            slim=(REPO/"scripts/slim_active_company_screen.js").read_text())
        original[CARD_SOURCE]=checked(root,CARD_SOURCE).read_bytes()
        desired[CARD_SOURCE]=patch_evidence(original[CARD_SOURCE].decode("utf-8"),
            (REPO/"scripts/active_card_evidence.py").read_text())
        desired["web/app.js"]=patch_lanes(desired["web/app.js"])
        folder=work/"stage"
        folder.mkdir(mode=0o700)
        for name,value in desired.items():
            path=folder/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(value,encoding="utf-8")
        subprocess.run(["node","--check",str(folder/"web/app.js")],check=True,timeout=15)
        (work/"files.json").write_text(json.dumps(list(desired)))
        if apply:
            install(root,work,originals={name:sha256(raw).hexdigest()
                                        for name,raw in original.items()})
        return {"status":"installed" if apply else "staged","hidden_metric_labels":hidden,
                "files":list(desired),"ai_services_changed":False,"native_tasks_changed":False}
    except Exception:
        logger.exception("Operational screen staging stopped")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--work",required=True,type=Path)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    try:
        print(json.dumps(stage(args.root.resolve(strict=True),args.work.resolve(strict=True),
                               apply=args.apply),sort_keys=True))
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
