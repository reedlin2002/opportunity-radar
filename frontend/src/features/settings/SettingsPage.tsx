import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed, Settings } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ErrorState, LoadingRows, PageHeader, Section, TimeAgo } from "@/components/common";
import { Badge, Button, Field, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import type { SettingsView, Usage } from "@/lib/types";

const SCHEDULE_LABELS: Record<string, string> = { process: "分析處理（保底）", analyze: "每日機會分析", report: "報告產生" };

function Panel({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-col gap-4 rounded-md border border-border bg-surface p-4">{children}</div>;
}

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["settings"], queryFn: () => api<SettingsView>("/settings") });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => api<Usage>("/usage") });
  const [values, setValues] = useState<SettingsView["values"] | null>(null);
  useEffect(() => {
    if (query.data) setValues(query.data.values);
  }, [query.data]);
  const save = useMutation({
    mutationFn: (changes: Partial<SettingsView["values"]>) => api<SettingsView>("/settings", { method: "PUT", json: { changes } }),
    onSuccess: (data, changes) => {
      queryClient.setQueryData(["settings"], data);
      queryClient.invalidateQueries({ queryKey: ["health"] });
      toast.success("scoring_weights" in changes ? "已儲存權重，重新評分工作已排入佇列" : "已儲存設定");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const schedule = useMutation({
    mutationFn: ({ key, interval_minutes, enabled }: { key: string; interval_minutes: number; enabled: boolean }) =>
      api(`/schedules/${encodeURIComponent(key)}`, { method: "PUT", json: { interval_minutes, enabled } }),
    onSuccess: () => {
      toast.success("已更新排程");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (query.isLoading || !values) return <LoadingRows rows={8} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const s = query.data!;
  const provider = s.providers.find((p) => p.key === values.llm_provider);
  const keyMap: Record<string, string> = { anthropic: "anthropic", openai: "openai", gemini: "gemini", openai_compatible: "openai_compatible" };
  const keyConfigured = keyMap[values.llm_provider] ? s.secrets_configured[keyMap[values.llm_provider]] : null;
  const weightTotal = Object.values(values.scoring_weights).reduce((a, b) => a + Number(b), 0);
  const aiRows = usage.data?.ai ?? [];

  return (
    <div>
      <PageHeader icon={Settings} title="設定" description="AI Provider、成本上限、評分權重與排程。API Key 只從後端環境變數讀取，不會儲存在資料庫或傳到瀏覽器。" />
      <div className="grid gap-6 px-4 py-4 md:px-6 xl:grid-cols-2">
        <Section title="AI Provider">
          <Panel>
            <p className="text-[13px] text-fg-2">
              不設定 LLM 時，Radar 以規則與本機 Embedding 完整運作。啟用後，LLM 只負責擷取與敘述，所有輸出都經過 Schema 驗證，痛點必須附原文逐字引述。
            </p>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Provider" htmlFor="llm-provider">
                <Select id="llm-provider" value={values.llm_provider} onChange={(e) => setValues({ ...values, llm_provider: e.target.value, llm_model: "" })}>
                  {s.providers.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
                </Select>
              </Field>
              {values.llm_provider !== "none" && (
                <Field label="模型" htmlFor="llm-model" hint={s.default_models[values.llm_provider] ? `留空使用預設：${s.default_models[values.llm_provider]}` : "這個 Provider 需要填入模型名稱"}>
                  {values.llm_provider === "anthropic" ? (
                    <Select id="llm-model" value={values.llm_model} onChange={(e) => setValues({ ...values, llm_model: e.target.value })}>
                      <option value="">預設（{s.default_models.anthropic}）</option>
                      {s.models.anthropic.map((m) => <option key={m} value={m}>{m}（輸入 US${s.default_prices[m]?.input}／輸出 US${s.default_prices[m]?.output} 每百萬 token）</option>)}
                    </Select>
                  ) : values.llm_provider === "ollama" && s.models.ollama.length ? (
                    <Select id="llm-model" value={values.llm_model} onChange={(e) => setValues({ ...values, llm_model: e.target.value })}>
                      <option value="">預設（{s.default_models.ollama}）</option>
                      {s.models.ollama.map((m) => <option key={m} value={m}>{m}</option>)}
                    </Select>
                  ) : (
                    <Input id="llm-model" autoComplete="off" spellCheck={false} value={values.llm_model} onChange={(e) => setValues({ ...values, llm_model: e.target.value })} placeholder="模型名稱…" />
                  )}
                </Field>
              )}
              {(values.llm_provider === "openai_compatible" || values.llm_provider === "ollama") && (
                <Field label="Base URL" htmlFor="llm-base" hint={values.llm_provider === "ollama" ? "留空使用 OLLAMA_BASE_URL" : "例如 http://127.0.0.1:1234/v1"}>
                  <Input id="llm-base" type="url" autoComplete="off" spellCheck={false} value={values.llm_base_url} onChange={(e) => setValues({ ...values, llm_base_url: e.target.value })} placeholder="http://127.0.0.1:11434…" />
                </Field>
              )}
            </div>
            {provider?.needs && keyConfigured !== null && (
              <p className="flex items-center gap-2 text-[13px]">
                {keyConfigured ? <CheckCircle2 size={15} className="text-success" aria-hidden /> : <CircleDashed size={15} className="text-warning" aria-hidden />}
                <span>
                  <code className="font-mono text-[12.5px]">{provider.needs}</code>
                  {keyConfigured ? " 已在後端設定" : " 尚未設定：請在後端 .env 設定後重新啟動，否則會自動退回規則模式"}
                </span>
              </p>
            )}
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="24 小時成本上限（US$）" htmlFor="ai-budget">
                <Input id="ai-budget" type="number" min={0} step={0.1} inputMode="decimal" value={values.ai_daily_budget_usd} onChange={(e) => setValues({ ...values, ai_daily_budget_usd: Number(e.target.value) })} />
              </Field>
              <Field label="24 小時呼叫上限" htmlFor="ai-calls">
                <Input id="ai-calls" type="number" min={0} inputMode="numeric" value={values.ai_max_calls_per_day} onChange={(e) => setValues({ ...values, ai_max_calls_per_day: Number(e.target.value) })} />
              </Field>
              <Field label="單次執行呼叫上限" htmlFor="ai-run">
                <Input id="ai-run" type="number" min={0} inputMode="numeric" value={values.ai_max_calls_per_run} onChange={(e) => setValues({ ...values, ai_max_calls_per_run: Number(e.target.value) })} />
              </Field>
            </div>
            <div className="flex justify-end">
              <Button
                variant="primary"
                loading={save.isPending}
                onClick={() =>
                  save.mutate({
                    llm_provider: values.llm_provider,
                    llm_model: values.llm_model,
                    llm_base_url: values.llm_base_url,
                    ai_daily_budget_usd: values.ai_daily_budget_usd,
                    ai_max_calls_per_day: values.ai_max_calls_per_day,
                    ai_max_calls_per_run: values.ai_max_calls_per_run,
                  })
                }
              >
                儲存 AI 設定
              </Button>
            </div>
          </Panel>
        </Section>

        <Section title="評分權重">
          <Panel>
            <p className="text-[13px] text-fg-2">權重會正規化；總分只平均有證據的維度。儲存後會重新評分所有機會並保留歷史。</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {Object.entries(s.scoring_dimensions).map(([key, label]) => (
                <Field key={key} label={label} htmlFor={`w-${key}`}>
                  <div className="flex items-center gap-2">
                    <input
                      id={`w-${key}`}
                      type="range"
                      min={0}
                      max={50}
                      step={1}
                      value={values.scoring_weights[key]}
                      onChange={(e) => setValues({ ...values, scoring_weights: { ...values.scoring_weights, [key]: Number(e.target.value) } })}
                      className="flex-1 accent-[var(--accent)]"
                    />
                    <span className="tabular w-10 text-right text-[13px]">{values.scoring_weights[key]}%</span>
                  </div>
                </Field>
              ))}
            </div>
            <p className="tabular text-[12.5px] text-fg-2">目前合計 {weightTotal}%{weightTotal !== 100 ? "（計算時會自動正規化）" : ""}</p>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setValues({ ...values, scoring_weights: s.defaults.scoring_weights })}>恢復預設</Button>
              <Button variant="primary" loading={save.isPending} disabled={weightTotal <= 0} onClick={() => save.mutate({ scoring_weights: values.scoring_weights })}>儲存權重</Button>
            </div>
          </Panel>
        </Section>

        <Section title="機會與聚類門檻">
          <Panel>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="建立機會的最少討論數" htmlFor="min-m">
                <Input id="min-m" type="number" min={2} inputMode="numeric" value={values.opportunity_min_mentions} onChange={(e) => setValues({ ...values, opportunity_min_mentions: Number(e.target.value) })} />
              </Field>
              <Field label="建立機會的最少獨立作者" htmlFor="min-a">
                <Input id="min-a" type="number" min={1} inputMode="numeric" value={values.opportunity_min_authors} onChange={(e) => setValues({ ...values, opportunity_min_authors: Number(e.target.value) })} />
              </Field>
              <Field label="痛點聚類相似度門檻" htmlFor="th-a" hint="越高越嚴格（0.3–0.99）">
                <Input id="th-a" type="number" min={0.3} max={0.99} step={0.01} inputMode="decimal" value={values.cluster_assign_threshold} onChange={(e) => setValues({ ...values, cluster_assign_threshold: Number(e.target.value) })} />
              </Field>
              <Field label="群組合併門檻" htmlFor="th-m">
                <Input id="th-m" type="number" min={0.5} max={0.99} step={0.01} inputMode="decimal" value={values.cluster_merge_threshold} onChange={(e) => setValues({ ...values, cluster_merge_threshold: Number(e.target.value) })} />
              </Field>
              <Field label="報告時區" htmlFor="tz">
                <Input id="tz" autoComplete="off" spellCheck={false} value={values.report_timezone} onChange={(e) => setValues({ ...values, report_timezone: e.target.value })} />
              </Field>
            </div>
            <div className="flex justify-end">
              <Button
                variant="primary"
                loading={save.isPending}
                onClick={() =>
                  save.mutate({
                    opportunity_min_mentions: values.opportunity_min_mentions,
                    opportunity_min_authors: values.opportunity_min_authors,
                    cluster_assign_threshold: values.cluster_assign_threshold,
                    cluster_merge_threshold: values.cluster_merge_threshold,
                    report_timezone: values.report_timezone,
                  })
                }
              >
                儲存門檻
              </Button>
            </div>
          </Panel>
        </Section>

        <Section title="排程">
          <Panel>
            <p className="text-[13px] text-fg-2">排程由後端 Worker 執行，關閉瀏覽器後仍會持續運作。各資料來源的蒐集頻率在「資料來源」頁設定。</p>
            <ul className="divide-y divide-border">
              {s.schedules.filter((x) => x.job_type !== "collect").map((x) => (
                <li key={x.key} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <div>
                    <p className="text-[13.5px]">{SCHEDULE_LABELS[x.key] ?? x.key}</p>
                    <p className="text-[12.5px] text-fg-3">下次執行 <TimeAgo iso={x.next_run_at} /></p>
                  </div>
                  <label htmlFor={`sch-${x.key}`} className="sr-only">{SCHEDULE_LABELS[x.key]} 頻率</label>
                  <Select id={`sch-${x.key}`} value={x.interval_minutes} onChange={(e) => schedule.mutate({ key: x.key, interval_minutes: Number(e.target.value), enabled: x.enabled })}>
                    {[30, 60, 180, 360, 720, 1440, 10080].map((m) => <option key={m} value={m}>{m < 60 ? `每 ${m} 分鐘` : m < 1440 ? `每 ${m / 60} 小時` : m === 1440 ? "每天" : "每週"}</option>)}
                  </Select>
                </li>
              ))}
            </ul>
          </Panel>
        </Section>

        <Section title="Embedding 與 AI 用量" className="xl:col-span-2">
          <Panel>
            <p className="text-[13px]">
              Embedding：<code className="font-mono text-[12.5px]">{s.embedding.provider}</code>（{s.embedding.detail === "ok" ? "運作中" : s.embedding.detail || "尚未載入"}）
              {s.embedding.provider?.startsWith("hashing") ? <Badge tone="warning" className="ml-2">語意搜尋已降級</Badge> : null}
            </p>
            {usage.data && (
              <p className="tabular text-[13px] text-fg-2">
                最近 24 小時：{formatNumber(usage.data.budget.calls_24h)} 次呼叫（上限 {formatNumber(usage.data.budget.max_calls_per_day)}），成本約 US${usage.data.budget.cost_24h.toFixed(4)}（上限 US${usage.data.budget.daily_budget_usd}）
              </p>
            )}
            {aiRows.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-[13px]">
                  <caption className="sr-only">AI 用量明細</caption>
                  <thead className="border-b border-border text-[12.5px] text-fg-2">
                    <tr><th scope="col" className="py-2 pr-3 font-medium">日期</th><th scope="col" className="py-2 pr-3 font-medium">模型</th><th scope="col" className="py-2 pr-3 text-right font-medium">呼叫</th><th scope="col" className="py-2 pr-3 text-right font-medium">失敗</th><th scope="col" className="py-2 pr-3 text-right font-medium">輸入 token</th><th scope="col" className="py-2 pr-3 text-right font-medium">輸出 token</th><th scope="col" className="py-2 text-right font-medium">成本（US$）</th></tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {aiRows.map((r) => (
                      <tr key={`${r.day}-${r.provider}-${r.model}`}>
                        <td className="tabular py-2 pr-3">{r.day}</td>
                        <td className="py-2 pr-3 font-mono text-[12px]">{r.provider}:{r.model}</td>
                        <td className="tabular py-2 pr-3 text-right">{r.calls}</td>
                        <td className="tabular py-2 pr-3 text-right">{r.failed}</td>
                        <td className="tabular py-2 pr-3 text-right">{formatNumber(r.input_tokens)}</td>
                        <td className="tabular py-2 pr-3 text-right">{formatNumber(r.output_tokens)}</td>
                        <td className="tabular py-2 text-right">{r.cost_usd.toFixed(4)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-[13px] text-fg-3">還沒有 AI 呼叫紀錄。</p>
            )}
          </Panel>
        </Section>
      </div>
    </div>
  );
}
