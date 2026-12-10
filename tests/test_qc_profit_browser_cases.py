"""Independent case comparison rejects hidden and incorrect outputs."""
import unittest
from penny.qc.profit_browser_cases import CASES,FIELDS,compare_observations,specifications
from penny.qc.profit_oracle import ProfitInputs,expected_profit


def fixture():
    rows=[]
    for case in CASES:
        outputs={k:{"visible":True,"text":"$0.00"} for k in FIELDS}
        if case.valid:
            p,u,o,pct,f,e=case.values
            values=expected_profit(ProfitInputs(p,int(u),int(o),pct,f,e))
            for k,v in FIELDS.items():
                n=values[v]
                outputs[k]["text"]="N/A" if n is None else (
                    format(float(n),".2f")+"%" if k=="outMargin" else "$"+format(float(n),",.2f"))
        rows.append({"case":case.name,"outputs":outputs,
                     "error":{"visible":not case.valid,"text":"" if case.valid else "Invalid input"}})
    return rows


class ProfitBrowserTests(unittest.TestCase):
    def test_case_identity_and_positive(self):
        self.assertEqual(specifications()[0]["inputs"][2],{"id":"transactions","value":"20"})
        report=compare_observations(fixture())
        self.assertEqual(report["status"],"passed")
        self.assertFalse(report["product_accepted"])
        self.assertFalse(report["execution_verified"])

    def test_seeded_order_fee_and_zero_margin_defects(self):
        rows=fixture()
        rows[0]["outputs"]["outFees"]["text"]="$200.00"
        rows[2]["outputs"]["outMargin"]["text"]="0%"
        rows[5]["error"]["visible"]=False
        report=compare_observations(rows)
        self.assertEqual([r["case"] for r in report["cases"] if r["status"]=="failed"],
                         ["standard","zero_revenue","invalid_orders"])
        self.assertEqual(report["cases"][0]["findings"][0]["field"],"total_fees")

    def test_hidden_unknown_and_wrong_case(self):
        rows=fixture()
        rows[0]["outputs"]["outProfit"]["visible"]=False
        rows[1]["outputs"]["outMargin"]["text"]="not calculated"
        self.assertEqual(compare_observations(rows)["status"],"failed")
        rows[0]["case"]="different"
        with self.assertRaises(ValueError):
            compare_observations(rows)
