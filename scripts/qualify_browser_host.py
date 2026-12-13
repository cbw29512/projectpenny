"""Trusted browser capability probe, not product QC or sandbox certification.

Executes only fixed repository-authored data URLs. No producer HTML, external
URLs, existing browser profiles, kiosk control, or disabled browser sandbox.
"""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import quote

logger=logging.getLogger(__name__)
BROWSERS=("/snap/bin/chromium","/usr/bin/chromium-browser","/usr/bin/chromium")
FIXTURE="""<!doctype html><html><body>
<label for="amount">Amount</label><input id="amount" type="number" value="10">
<button id="run">Calculate</button><output id="result">NOT RUN</output>
<script>
document.getElementById('run').addEventListener('click',()=>{
  const amount=Number(document.getElementById('amount').value);
  document.getElementById('result').textContent=String(amount*100-220);
});
document.getElementById('run').click();
</script></body></html>"""
MAX_OUTPUT=1024*1024


class ResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.results=[]
        self.value=""

    def handle_starttag(self,tag,attrs):
        if tag=="output" and dict(attrs).get("id")=="result":
            self.active=True
            self.value=""

    def handle_data(self,data):
        if self.active:
            self.value+=data

    def handle_endtag(self,tag):
        if tag=="output" and self.active:
            self.results.append(self.value)
            self.active=False


def result_matches(raw,expected):
    parser=ResultParser()
    parser.feed(raw.decode("utf-8",errors="strict"))
    parser.close()
    return parser.results==[expected] and not parser.active


def probe(browser,profile,*,run=subprocess.run):
    """A known-good interaction and seeded incorrect output must discriminate."""
    try:
        prefix=[browser,"--headless","--disable-gpu","--no-first-run",
            "--no-default-browser-check","--disable-background-networking",
            "--disable-component-update","--disable-sync","--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--user-data-dir="+str(profile),"--dump-dom"]
        results=[]
        for name,html,should_match in (
                ("known_good",FIXTURE,True),
                ("seeded_bad",FIXTURE.replace("amount*100-220","amount*100-221"),False)):
            url="data:text/html;charset=utf-8,"+quote(html)
            result=run(prefix+[url],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,timeout=45,check=True)
            if len(result.stdout)>MAX_OUTPUT:
                raise ValueError("Browser output exceeds probe limit")
            matched=result_matches(result.stdout,"780")
            if matched!=should_match or not result_matches(result.stdout,"780" if should_match else "779"):
                raise ValueError("Browser interaction or negative control failed")
            results.append({"case":name,"correctly_classified":True,
                "dom_sha256":sha256(result.stdout).hexdigest()})
        return results
    except Exception:
        logger.exception("Trusted browser capability probe failed")
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser",choices=BROWSERS,default=BROWSERS[0])
    args=p.parse_args()
    try:
        if not Path(args.browser).is_file() or not os.access(args.browser,os.X_OK):
            raise ValueError("Installed browser executable unavailable")
        # Snap Chromium needs its profile in a snap-accessible owner directory.
        # No existing kiosk or user profile is ever reused.
        parent=Path.home()/"snap/chromium/common" if args.browser==BROWSERS[0] else Path.home()
        if not parent.is_dir() or parent.resolve(strict=True)!=parent:
            raise ValueError("Canonical browser profile parent unavailable")
        with tempfile.TemporaryDirectory(prefix="penny-qc-probe-",dir=parent) as folder:
            version=subprocess.run([args.browser,"--version"],capture_output=True,
                text=True,timeout=15,check=True).stdout.strip()[:200]
            rows=probe(args.browser,Path(folder))
        print(json.dumps({"schema":"penny.browser-host-probe/v1","browser":version,
            "checks":rows,"node_available":bool(shutil.which("node")),
            "bwrap_available":bool(shutil.which("bwrap")),
            "trusted_fixture_pass":True,"untrusted_product_isolation_verified":False,
            "product_accepted":False,"native_tasks_changed":False},indent=2))
        return 0
    except Exception:
        logger.exception("Browser host qualification stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
