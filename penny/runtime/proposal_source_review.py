"""Deterministic narrow proposal review against independently provisioned snapshots."""
from dataclasses import dataclass, field
from hashlib import sha256
import logging
from urllib.parse import urlsplit

from penny.qc.common import digest, exact_object, integer, text
from penny.qc.ollama_transport import strict_json

logger = logging.getLogger(__name__)
PROPOSAL_FIELDS = ("hypothesis","experiment","success_criterion","stop_criterion","limitations")
MAX_SOURCES = 12
MAX_SOURCE_BYTES = 128 * 1024
MAX_QUOTE_CHARS = 1000


@dataclass(frozen=True)
class SourceSnapshot:
    source_id: str
    url: str
    captured_at: int
    sha256: str
    content: str = field(repr=False)


@dataclass(frozen=True)
class SourceReview:
    sources: tuple
    max_source_age: int
    max_receipt_age: int
    key: bytes = field(repr=False)


def parse_source_review(row):
    """Trust only protected policy; never fetch a URL selected by a model."""
    try:
        exact_object(row,("sources","max_source_age","max_receipt_age","key_hex"),
                     "source review policy")
        age=integer(row["max_source_age"],"source age",30*86400)
        receipt_age=integer(row["max_receipt_age"],"receipt age",3600)
        if not age or not receipt_age:
            raise ValueError("Missing freshness bounds")
        key=bytes.fromhex(digest(row["key_hex"],"receipt key"))
        sources,seen=[],set()
        if type(row["sources"]) is not list or not 1<=len(row["sources"])<=MAX_SOURCES:
            raise ValueError("Missing bounded independent sources")
        for raw in row["sources"]:
            exact_object(raw,("source_id","url","captured_at","sha256","content"),"source snapshot")
            sid=text(raw["source_id"],"source ID",80,r"[A-Za-z0-9_.-]+")
            url=urlsplit(text(raw["url"],"source URL",2048))
            if (sid in seen or url.scheme!="https" or not url.hostname
                    or url.username is not None or url.password is not None):
                raise ValueError("Invalid source identity")
            seen.add(sid)
            integer(raw["captured_at"],"source capture time")
            body=raw["content"]
            if (type(body) is not str or not 0<len(body.encode("utf-8"))<=MAX_SOURCE_BYTES
                    or sha256(body.encode("utf-8")).hexdigest()!=digest(raw["sha256"],"source digest")):
                raise ValueError("Independent source bytes differ")
            # Require at least one line that the existing exact-quote validator
            # can accept. Never ask Research to satisfy an impossible contract.
            for line in body.splitlines():
                try:
                    text(line, "source quote", MAX_QUOTE_CHARS)
                except ValueError:
                    continue
                break
            else:
                raise ValueError("Independent source has no eligible exact quote")
            sources.append(SourceSnapshot(**raw))
        return SourceReview(tuple(sources),age,receipt_age,key)
    except Exception as exc:
        logger.warning("Independent source policy refused (%s)",type(exc).__name__)
        raise


def require_fresh_sources(review, *, now):
    """Shared admission and review prerequisite; no inference or authority."""
    try:
        if type(review) is not SourceReview:
            raise ValueError("Independent source policy required")
        integer(now,"source review time")
        if any(not 0<=now-s.captured_at<=review.max_source_age for s in review.sources):
            raise RuntimeError("Independent source snapshot stale or future")
    except Exception as exc:
        logger.warning("Independent source admission refused (%s)", type(exc).__name__)
        raise


def inspect_sources(review,revision,evidence,*,now):
    """Confirm literal quotes and complete required source coverage, not truth of hypotheses."""
    try:
        require_fresh_sources(review, now=now)
        findings,checked=[],[]
        # Keep the signed finding schema unchanged, but log a safe fixed
        # validator location rather than dumping untrusted model content.
        stage="proposal-fields"
        try:
            proposal=exact_object(strict_json(revision.decode("utf-8")),PROPOSAL_FIELDS,"proposal")
            for key in PROPOSAL_FIELDS:
                stage="proposal."+key
                text(proposal[key],key,2000)
            stage="research-claims-array"
            claims=strict_json(evidence.decode("utf-8"))
            if type(claims) is not list or not 1<=len(claims)<=MAX_SOURCES:
                raise ValueError("Invalid source quote list")
            seen=set()
            sources={s.source_id:s for s in review.sources}
            for index, claim in enumerate(claims):
                stage=f"research_claims[{index}].fields"
                exact_object(claim,("source_id","quote"),"source claim")
                stage=f"research_claims[{index}].source_id"
                sid=text(claim["source_id"],"source ID",80)
                stage=f"research_claims[{index}].quote"
                quote=text(claim["quote"],"source quote",MAX_QUOTE_CHARS)
                if sid in seen or sid not in sources:
                    findings.append({"source_id":sid,"code":"unknown-or-duplicate-source"})
                    continue
                seen.add(sid)
                source=sources[sid]
                if quote not in source.content.splitlines():
                    findings.append({"source_id":sid,"code":"exact-line-not-found"})
                else:
                    checked.append({"source_id":sid,"url":source.url,
                        "source_sha256":source.sha256,"captured_at":source.captured_at,
                        "quote_sha256":sha256(quote.encode("utf-8")).hexdigest()})
            for sid in sorted(set(sources)-seen):
                findings.append({"source_id":sid,"code":"required-source-missing"})
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:
            logger.warning("Invalid Research structure at %s (%s)",stage,type(exc).__name__)
            findings.append({"source_id":None,"code":"invalid-structured-proposal-or-claims"})
        return {"schema":"penny.proposal-source-review/v1",
                "status":"failed" if findings else "passed",
                "scope":"Exact source quotations and required coverage only",
                "hypotheses_verified":False,"production_authorized":False,
                "revision_sha256":sha256(revision).hexdigest(),
                "research_evidence_sha256":sha256(evidence).hexdigest(),
                "checked":checked,"findings":findings}
    except Exception as exc:
        logger.warning("Independent source inspection stopped (%s)",type(exc).__name__)
        raise
