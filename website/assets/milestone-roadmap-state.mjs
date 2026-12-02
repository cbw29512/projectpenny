// Planned progression only; official awards retain their independent review.
import {parseProgress,usd} from "./progress-state.mjs";

export const MILESTONES=Object.freeze([
  [1000,"Small Change, Big Ambitions"],
  [10000,"Officially in Business"],
  [100000,"Four Figures of Sarcasm"],
  [1000000,"The Corner Office"],
  [10000000,"Corporate Overlord"],
  [100000000,"Chapter One Complete"],
  [500000000,"Sarcastically Diversified"],
  [1000000000,"The Penny Empire"],
  [10000000000,"From Pennies to Power"],
  [100000000000,"The Billion-Dollar Penny"],
].map(([cents,title])=>Object.freeze({cents,title})));

export function roadmap(text,now) {
  const snapshot=parseProgress(text,now);
  // Reuse the reviewed snapshot. No support, founder cash, or forecasts.
  const f=snapshot.finance;
  let amount=null;
  if(snapshot.status==="reviewed" && f) {
    const expected=BigInt(f.commercial_receipts)-BigInt(f.commercial_refunds)
      -BigInt(f.operating_expenses)-BigInt(f.payment_fees);
    if(expected===BigInt(f.commercial_result_after_recorded_costs)
      && f.founder_paid_costs<=f.operating_expenses) {
      amount=f.commercial_result_after_recorded_costs;
    }
  }
  const rows=MILESTONES.map(item=>({...item,threshold:usd(item.cents),
    status:amount===null?"unverified":amount>=item.cents?"threshold_met":"not_yet"}));
  const next=amount===null?null:rows.find(row=>row.cents>amount)??null;
  return {amount,rows,next,expiresAt:amount===null?null:snapshot.expiresAt,
    status:amount===null?"unavailable":"reviewed"};
}
