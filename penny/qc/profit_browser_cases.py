"""Independent case definitions for the observed calculator interface."""
from dataclasses import dataclass
import logging
import re

from .profit_oracle import ProfitInputs, expected_profit
from .exact_numeric import compare_numbers

logger=logging.getLogger(__name__)
INPUT_IDS=("price","units","transactions","pctFee","fixedFee","expenses")
FIELDS={"outRevenue":"gross_revenue","outFees":"total_fees",
        "outProfit":"net_profit","outMargin":"margin_percent"}


@dataclass(frozen=True)
class Case:
    name: str
    values: tuple[str,...]
    valid: bool=True


CASES=(
    Case("standard",("10","100","20","10","1","100")),
    Case("per_order",("15","40","3","5","2","9")),
    Case("zero_revenue",("0","4","2","100","0.5","2.25")),
    Case("negative_profit",("10","1","1","100","1","3")),
    Case("fractional",("0.10","3","1","100","0.02","0.01")),
    Case("invalid_orders",("10","2","3","10","1","0"),False),
    Case("invalid_percent",("10","2","1","101","1","0"),False),
    Case("invalid_units",("10","1.5","1","10","1","0"),False),
)
MONEY=re.compile(r"(?P<minus>-)?\$?(?P<after>-)?(?P<num>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,12})?)")
PERCENT=re.compile(r"-?[0-9]+(?:\.[0-9]{1,12})?%")


def specifications():
    return [{"case":c.name,"inputs":[{"id":i,"value":v} for i,v in zip(INPUT_IDS,c.values)],
             "button":"calcBtn","error":"error","outputs":list(FIELDS)} for c in CASES]


def normalize(field,raw):
    if type(raw) is not str or len(raw)>200:
        raise ValueError("Invalid visible output")
    raw=raw.strip()
    if field=="outMargin":
        # Explicit no-revenue display observed in the real Chromium trial.
        # The exact oracle still rejects None when gross revenue is nonzero.
        if raw.lower() in ("n/a","not applicable","— (no revenue)"):
            return None
        if not PERCENT.fullmatch(raw):
            raise ValueError("Unknown margin display")
        return raw[:-1]
    m=MONEY.fullmatch(raw)
    if not m or (m["minus"] and m["after"]):
        raise ValueError("Unknown currency display")
    value=m["num"].replace(",","")
    return ("-" if m["minus"] or m["after"] else "")+value


def compare_observations(observations):
    try:
        if type(observations) is not list or len(observations)!=len(CASES):
            raise ValueError("Missing exact browser case results")
        reports=[]
        for case,row in zip(CASES,observations):
            if (type(row) is not dict or set(row)!={"case","outputs","error"}
                    or row["case"]!=case.name or set(row["outputs"])!=set(FIELDS)):
                raise ValueError("Browser case identities differ")
            for value in [*row["outputs"].values(),row["error"]]:
                if (type(value) is not dict or set(value)!={"visible","text"}
                        or type(value["visible"]) is not bool or type(value["text"]) is not str
                        or len(value["text"])>200):
                    raise ValueError("Malformed DOM observation")
            has_error=row["error"]["visible"] and bool(row["error"]["text"].strip())
            findings=[]
            if not case.valid:
                if not has_error:
                    findings.append({"code":"missing-visible-input-error"})
            elif has_error:
                findings.append({"code":"unexpected-visible-error"})
            else:
                p,u,o,pct,f,e=case.values
                expected=expected_profit(ProfitInputs(p,int(u),int(o),pct,f,e))
                expected={k:expected[k] for k in FIELDS.values()}
                observed={}
                for control,field in FIELDS.items():
                    cell=row["outputs"][control]
                    if not cell["visible"]:
                        findings.append({"field":field,"code":"hidden-output"})
                        continue
                    try:
                        observed[field]=normalize(control,cell["text"])
                    except ValueError:
                        findings.append({"field":field,"code":"unrecognized-display"})
                if not findings:
                    # Proposed two-decimal display tolerance, not approval.
                    tolerance={key:"0" if val is None else "0.005" for key,val in expected.items()}
                    findings.extend(compare_numbers(expected,observed,tolerance))
            reports.append({"case":case.name,"status":"failed" if findings else "passed",
                            "findings":findings})
        return {"schema":"penny.profit-browser-cases/v1","cases":reports,
                "status":"passed" if all(r["status"]=="passed" for r in reports) else "failed",
                "execution_verified":False,"product_accepted":False}
    except Exception:
        logger.exception("Independent browser case comparison refused")
        raise
