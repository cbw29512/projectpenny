"""Switch only named classic-script renderer declarations, preserving extensions."""
import logging
import re

logger=logging.getLogger(__name__)


def replace_renderer(source, name, replacement):
    """Retire one top-level renderer without guessing its edited function body.

    The installed classic script may have owner-added banners and formatting.
    Keep its original bytes under a retired name; ordinary callers resolve the
    replacement. Refuse absent, duplicate, or already retired declarations.
    The caller syntax-checks the complete staged script before installation.
    """
    try:
        if name not in ("renderCompanyMetrics","renderPennyCards"):
            raise ValueError("Unapproved renderer")
        retired="pennyOpsRetired"+name[0].upper()+name[1:]
        if re.search(r"\b"+retired+r"\b",source):
            raise ValueError("Renderer already retired: "+name)
        pattern=r"(?m)^function[ \t]+"+name+r"[ \t]*\("
        matches=list(re.finditer(pattern,source))
        if len(matches)!=1:
            raise ValueError("Expected one top-level "+name+" declaration; found "+str(len(matches)))
        match=matches[0]
        # Replace just the declaration name. No brace scanning, whole-function
        # comparison, nested template parsing, or deletion of adjacent code.
        start=match.start()
        declaration=match.group().replace(name,retired,1)
        return source[:start]+replacement.rstrip()+"\n\n"+declaration+source[match.end():]
    except Exception:
        logger.exception("Renderer switch refused: %s",name)
        raise


def relabel(html):
    """Correct visible legacy headings without requiring exact element markup."""
    html,n=re.subn(r"RESEARCH\s*(?:&amp;|&)\s*QC","RESEARCH",html,flags=re.I)
    # Limit this change to a host heading, not the production floor labels.
    html,m=re.subn(r"(MACBOOK\s+AI\s*(?:<[^>]+>\s*)*)PRODUCTION",
                   r"\1PENNY &amp; QC",html,flags=re.I)
    html=html.replace("OWNER ATTENTION","BLOCKERS / ALERTS")
    if not n or not m:
        logger.warning("Legacy host heading already changed or not found (NucBox=%d MacBook=%d)",n,m)
    return html
