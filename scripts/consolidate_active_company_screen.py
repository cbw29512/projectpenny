"""Consolidate the deployed Operations screen; preserve API and native card feed."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from active_screen_install import install
from stage_active_command_center import replace

logger=logging.getLogger(__name__)
FILES=("web/index.html","web/app.js","web/style.css")


def consolidate(html,js,css):
    # Remove obsolete queue containers only after removing their render calls.
    for role in ("mac","nuc"):
        html=replace(html,f'<div class="lanes" id="{role}-lanes"></div>',"")
    js=replace(js,"lanes('mac',mac);lanes('nuc',nuc);","")
    # The single native floor already represents the complete business board.
    start=js.index("  const business=[")
    end=js.index(";rotate(el('business'),business,",start)
    old=js[start:end]
    if "d.mentorship.boards['penny-business']" not in old:
        raise ValueError("Unexpected legacy business projection")
    js=js[:start]+"""  const business=[
    {label:`Mailbox receipts · ${val(d?.mentorship?.receipts?.imported)} imported / ${val(d?.mentorship?.receipts?.questions_sent)} sent`},
    {label:'Research opportunities · feed unavailable'}
  ]"""+js[end:]
    # Header retains financial metrics; uptime is already in each host strip.
    js=replace(js,",metric('MAC UPTIME',dur(mac.host?.uptime)),metric('NUC UPTIME',dur(nuc.host?.uptime))","")
    # Actual measured token usage is shown in the dedicated company strip.
    js=replace(js,"metric('PENNY TOK/S','—'),metric('GPU LOAD','—'),","")
    # Keep distinct GPU/VRAM/vision and resident-model metrics, but prioritize cards.
    css+="\n"+"""/* One production floor; compact host and measurement strips. */
main{grid-template-rows:auto auto minmax(0,1fr) auto minmax(0,.28fr)}
.machine{grid-template-rows:auto auto}
.machine h2{font-size:1rem}
.machine .strip{min-height:0;padding:.15vh .35vw}
.penny-flex-grid{gap:.5vw}
.penny-flex-heading{font-size:clamp(.65rem,.9vw,1rem)}
.penny-flex-card{padding:.5rem}
.penny-flex-name{font-size:clamp(.8rem,1.1vw,1.2rem)}
.penny-flex-card small{font-size:.78rem}
.bottom{min-height:0}
"""
    return dict(zip(FILES,(html,js,css)))


def apply(root,previous,work):
    # Last deployed stage holds the exact verified asset bytes.
    source={name:(previous/"stage"/name).read_bytes() for name in FILES}
    for name,raw in source.items():
        if (root/name).read_bytes()!=raw:
            raise ValueError("Installed predecessor differs: "+name)
    desired=consolidate(*(source[name].decode("utf-8") for name in FILES))
    for name,value in desired.items():
        target=work/"stage"/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(value,encoding="utf-8")
    subprocess.run(["node","--check",str(work/"stage/web/app.js")],check=True,timeout=10)
    (work/"files.json").write_text(json.dumps(list(FILES)))
    install(root,work,originals={name:sha256(raw).hexdigest() for name,raw in source.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","previous","work"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    try:
        apply(*(getattr(args,k).resolve(strict=True) for k in ("root","previous","work")))
        return 0
    except Exception as exc:
        logger.error("Dashboard consolidation refused (%s): %s",type(exc).__name__,exc)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
