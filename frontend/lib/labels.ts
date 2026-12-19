export const MODEL_NAMES: Record<string, string> = { delay: "Late delivery", failure: "Supplier failure", price: "Price forecast", demand: "Demand forecast", sudden: "Demand spikes", phantom_inv: "Phantom stock", phantom_demand: "Duplicate demand", counterfeit: "Counterfeit risk", news: "News relevance", composite: "Expected loss", alt_ranker: "Supplier ranking", mro_rul: "Remaining asset life" };
const LABELS: Record<string,string> = { ...MODEL_NAMES, crit_spend: "Critical part spend", spend90: "Spend in the last 90 days", n_parts: "Number of parts", n90: "Orders in the last 90 days", rej90: "Recent rejection rate", ece: "Calibration error", mae: "Mean absolute error", pr_auc: "Precision–recall area", auc: "Ranking discrimination", brier: "Probability error", wape: "Weighted absolute percentage error", ndcg5: "Top five ranking quality", spearman: "Rank correlation", precision_at_k: "Precision among top alerts", recall_at_2k: "Recall among twice the top alerts" };
export const label = (key: string) => LABELS[key] || key.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
export function driversOf(value: unknown): {feature: string; contribution: number; value?: number}[] {
  try { const a = typeof value === "string" ? JSON.parse(value) : value; return Array.isArray(a) ? a.filter(d => typeof d?.feature === "string" && Number.isFinite(d.contribution)) : []; } catch { return []; }
}
export function quality(name: string, m: Record<string, any>): string {
  if (m.error || m.skipped) return "Training did not produce a usable quality report.";
  if (name === "delay" && Number.isFinite(m.mae)) return `Delivery estimates miss by ${m.mae.toFixed(1)} days on average on synthetic test orders.`;
  if (name === "price" && Number.isFinite(m.coverage_80)) return `The forecast interval contained ${Math.round(m.coverage_80*100)}% of held-out prices.`;
  if (name === "demand" && Number.isFinite(m.wape)) return `Total absolute forecast error was ${Math.round(m.wape*100)}% of observed demand.`;
  if (Number.isFinite(m.precision_at_k)) return `About ${Math.round(m.precision_at_k*100)}% of the top flagged cases were labelled anomalies in the synthetic test.`;
  return m.gate?.passed ? "Outperformed the specified baseline on held-out synthetic data." : "Did not meet its baseline quality check.";
}
