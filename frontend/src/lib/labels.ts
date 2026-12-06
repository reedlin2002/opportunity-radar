import type { Confidence } from "./types";

export const SIGNAL_TYPES: Record<string, string> = {
  startup_launch: "新創發表",
  funding: "募資",
  user_pain_point: "使用者痛點",
  feature_request: "功能請求",
  technology_release: "技術發布",
  open_source_project: "開源專案",
  research_paper: "研究論文",
  market_demand: "市場需求",
  government_procurement: "政府採購",
  product_update: "產品更新",
  other: "其他動態",
};

export const SOURCE_LABELS: Record<string, string> = {
  hackernews: "Hacker News",
  github: "GitHub",
  huggingface: "Hugging Face",
  arxiv: "arXiv",
  "rss:ithome": "iThome",
  manual: "手動匯入",
};

export const REGION_LABELS: Record<string, string> = { global: "全球", taiwan: "台灣" };

export const CONFIDENCE_LABELS: Record<Confidence, string> = {
  high: "高",
  medium: "中",
  low: "低",
  insufficient: "證據不足",
};

export const WORKSPACE_STATUSES = [
  { key: "discovered", label: "已發現" },
  { key: "researching", label: "研究中" },
  { key: "validating", label: "驗證中" },
  { key: "planned", label: "已規劃" },
  { key: "building", label: "開發中" },
  { key: "launched", label: "已上線" },
  { key: "rejected", label: "已放棄" },
] as const;

export const VALIDATION_STATUSES: Record<string, string> = {
  unvalidated: "未驗證",
  evidence_found: "找到佐證",
  validated: "已驗證",
  invalidated: "驗證失敗",
};

export const EVIDENCE_KINDS: Record<string, string> = {
  demand: "需求",
  competition: "競品",
  feasibility: "技術",
};

export const HEALTH_LABELS: Record<string, string> = {
  healthy: "正常",
  degraded: "部分失敗",
  failing: "持續失敗",
  disabled: "已停用",
  unknown: "尚未執行",
};

export const JOB_STATUS_LABELS: Record<string, string> = {
  queued: "排隊中",
  running: "執行中",
  succeeded: "成功",
  failed: "失敗",
  cancelled: "已取消",
};

export const JOB_TYPE_LABELS: Record<string, string> = {
  collect: "蒐集",
  process: "分析處理",
  analyze: "每日分析",
  report: "產生報告",
};

export const ASSESSMENT_LABELS: Record<string, string> = {
  solo_fit: "適合單人開發",
  capital_need: "資金需求",
  special_data: "需要特殊資料",
  data_restrictions: "資料取得限制",
  edge_ai: "可用 Edge AI",
  open_models: "可用開源模型",
  long_term_maintenance: "長期維護價值",
  social_value: "社會或公益價值",
};

export const VALUE_LABELS: Record<string, string> = {
  yes: "是",
  no: "否",
  unknown: "未知",
  low: "低",
  high: "高",
  draft: "草案",
};

export const MATURITY_LABELS: Record<string, string> = {
  research: "研究階段",
  experimental: "實驗性",
  emerging: "成長中",
  production: "成熟",
  unknown: "未知",
};

export const TECH_KIND_LABELS: Record<string, string> = { model: "模型", repository: "開源專案", paper: "論文" };

export const WATCH_KIND_LABELS: Record<string, string> = {
  keyword: "關鍵字",
  technology: "技術",
  entity: "實體",
  startup: "新創",
  pain_cluster: "痛點",
  opportunity: "產品機會",
};

export function methodLabel(method: string | null | undefined): string {
  if (!method) return "未分類";
  if (method === "rules" || method === "template" || method === "medoid") return "規則";
  if (method.startsWith("llm:")) return `AI（${method.split(":").slice(1).join(":")}）`;
  return method;
}
