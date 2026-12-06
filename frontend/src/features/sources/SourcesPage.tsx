import * as Tabs from "@radix-ui/react-tabs";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, Play, Upload, XCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState, ExternalLink, LoadingRows, PageHeader, Section, StatusPill, TimeAgo } from "@/components/common";
import { Badge, Button, Field, IconButton, Input, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { JOB_TYPE_LABELS, REGION_LABELS, SOURCE_LABELS } from "@/lib/labels";
import type { CatalogEntry, Job, Source, Usage } from "@/lib/types";

const INTERVALS = [
  { value: 60, label: "每 1 小時" },
  { value: 180, label: "每 3 小時" },
  { value: 360, label: "每 6 小時" },
  { value: 720, label: "每 12 小時" },
  { value: 1440, label: "每天" },
];

function SourcesTable({ sources }: { sources: Source[] }) {
  const queryClient = useQueryClient();
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["sources"] });
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
  };
  const patch = useMutation({
    mutationFn: ({ key, body }: { key: string; body: Record<string, unknown> }) => api(`/sources/${encodeURIComponent(key)}`, { method: "PATCH", json: body }),
    onSuccess: () => {
      toast.success("已更新資料來源設定");
      refresh();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const sync = useMutation({
    mutationFn: (key: string) => api<{ created: boolean }>(`/sources/${encodeURIComponent(key)}/sync`, { method: "POST" }),
    onSuccess: (data) => {
      toast.success(data.created ? "已開始同步" : "這個來源已在同步佇列中");
      refresh();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div className="overflow-x-auto rounded-md border border-border bg-surface">
      <table className="w-full min-w-[980px] text-left text-[13.5px]">
        <caption className="sr-only">自動蒐集的資料來源</caption>
        <thead className="border-b border-border text-[12.5px] text-fg-2">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">來源</th>
            <th scope="col" className="px-3 py-2 font-medium">狀態</th>
            <th scope="col" className="px-3 py-2 font-medium">啟用</th>
            <th scope="col" className="px-3 py-2 font-medium">排程</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">訊號</th>
            <th scope="col" className="px-3 py-2 font-medium">最近成功</th>
            <th scope="col" className="px-3 py-2 font-medium"><span className="sr-only">操作</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {sources.filter((s) => s.kind !== "manual").map((s) => (
            <tr key={s.key} className="align-top">
              <td className="max-w-[360px] px-3 py-2.5">
                <p className="font-medium">{s.name}</p>
                <p className="text-[12.5px] text-fg-3">{REGION_LABELS[s.region] ?? s.region}，{s.kind === "rss" ? "RSS" : "官方 API"}</p>
                {s.policy && (
                  <details className="mt-1 text-[12.5px] text-fg-2">
                    <summary className="cursor-pointer text-fg-3">條款與限制</summary>
                    <dl className="mt-1 flex flex-col gap-1">
                      <div><dt className="inline text-fg-3">Rate Limit：</dt><dd className="inline">{s.policy.rate_limit}</dd></div>
                      <div><dt className="inline text-fg-3">條款：</dt><dd className="inline">{s.policy.terms}</dd></div>
                      <div><dt className="inline text-fg-3">保存：</dt><dd className="inline">{s.policy.storage}</dd></div>
                      {s.policy.auth_env && (
                        <div>
                          <dt className="inline text-fg-3">認證：</dt>
                          <dd className="inline">
                            選用 <code className="font-mono">{s.policy.auth_env}</code>（{s.token_configured ? "已設定" : "未設定，使用較低的匿名額度"}）
                          </dd>
                        </div>
                      )}
                      <div className="flex gap-3">
                        {s.policy.docs_url && <ExternalLink href={s.policy.docs_url}>API 文件</ExternalLink>}
                        {s.policy.terms_url && <ExternalLink href={s.policy.terms_url}>條款</ExternalLink>}
                      </div>
                      <p className="text-fg-3">驗證日期 {s.policy.verified_at}</p>
                    </dl>
                  </details>
                )}
              </td>
              <td className="px-3 py-2.5">
                <StatusPill status={s.health} />
                {s.last_error && s.health !== "healthy" ? <p className="mt-1 line-clamp-3 max-w-[260px] text-[12px] break-words text-fg-3">{s.last_error}</p> : null}
              </td>
              <td className="px-3 py-2.5">
                <label className="inline-flex cursor-pointer items-center gap-2 text-[13px]">
                  <input
                    type="checkbox"
                    role="switch"
                    className="accent-[var(--accent)]"
                    checked={s.enabled}
                    onChange={(e) => patch.mutate({ key: s.key, body: { enabled: e.target.checked } })}
                    aria-label={`${s.enabled ? "停用" : "啟用"} ${s.name}`}
                  />
                  {s.enabled ? "啟用" : "停用"}
                </label>
              </td>
              <td className="px-3 py-2.5">
                <label htmlFor={`interval-${s.key}`} className="sr-only">{s.name} 的同步頻率</label>
                <Select id={`interval-${s.key}`} value={s.interval_minutes ?? 360} onChange={(e) => patch.mutate({ key: s.key, body: { interval_minutes: Number(e.target.value) } })}>
                  {INTERVALS.map((i) => <option key={i.value} value={i.value}>{i.label}</option>)}
                  {s.interval_minutes && !INTERVALS.some((i) => i.value === s.interval_minutes) ? <option value={s.interval_minutes}>每 {s.interval_minutes} 分鐘</option> : null}
                </Select>
                <p className="mt-1 text-[12px] text-fg-3">下次 <TimeAgo iso={s.next_run_at} /></p>
              </td>
              <td className="tabular px-3 py-2.5 text-right">{formatNumber(s.signals)}</td>
              <td className="px-3 py-2.5"><TimeAgo iso={s.last_success_at} /></td>
              <td className="px-3 py-2.5">
                <Button size="sm" onClick={() => sync.mutate(s.key)} disabled={!s.enabled} loading={sync.isPending && sync.variables === s.key}>
                  <Play size={13} aria-hidden /> 立即同步
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ImportPanel() {
  const queryClient = useQueryClient();
  const [md, setMd] = useState({ markdown: "", label: "", original_url: "", region: "global" });
  const [url, setUrl] = useState({ url: "", region: "global" });
  const [startups, setStartups] = useState({ content: "", format: "csv", label: "", original_url: "" });
  const done = (data: { stats: { inserted: number; updated: number }; errors: string[] }) => {
    toast.success(`已匯入：新增 ${data.stats.inserted}、更新 ${data.stats.updated}。分析工作已排入佇列。`);
    if (data.errors.length) toast.warning(`${data.errors.length} 列被略過：${data.errors.slice(0, 3).join("；")}`);
    queryClient.invalidateQueries({ queryKey: ["imports"] });
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
  };
  const fail = (e: Error) => toast.error(e.message);
  const importMd = useMutation({ mutationFn: () => api<never>("/imports/markdown", { method: "POST", json: { ...md, original_url: md.original_url || null, label: md.label || "Markdown 匯入" } }), onSuccess: (d) => { done(d); setMd({ ...md, markdown: "" }); }, onError: fail });
  const importUrl = useMutation({ mutationFn: () => api<never>("/imports/url", { method: "POST", json: url }), onSuccess: (d) => { done(d); setUrl({ ...url, url: "" }); }, onError: fail });
  const importStartups = useMutation({ mutationFn: () => api<never>("/imports/startups", { method: "POST", json: { ...startups, original_url: startups.original_url || null, label: startups.label || "新創名單匯入" } }), onSuccess: (d) => { done(d); setStartups({ ...startups, content: "" }); }, onError: fail });
  const tab = "-mb-px cursor-pointer border-b-2 border-transparent px-3 py-2 text-[13.5px] text-fg-2 hover:text-fg data-[state=active]:border-accent data-[state=active]:text-fg";

  return (
    <Tabs.Root defaultValue="markdown" className="rounded-md border border-border bg-surface">
      <Tabs.List aria-label="匯入方式" className="flex gap-1 overflow-x-auto border-b border-border px-2">
        <Tabs.Trigger value="markdown" className={tab}>Markdown</Tabs.Trigger>
        <Tabs.Trigger value="url" className={tab}>單一網址</Tabs.Trigger>
        <Tabs.Trigger value="startups" className={tab}>新創名單 CSV／JSON</Tabs.Trigger>
      </Tabs.List>
      <Tabs.Content value="markdown" className="p-4">
        <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); importMd.mutate(); }}>
          <p className="text-[13px] text-fg-2">貼上自行整理的內容（例如手動複製的 YC Requests for Startups、產業報告摘錄）。以 <code className="font-mono">##</code> 標題切成多筆訊號，並保留匯入紀錄。</p>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="名稱" htmlFor="md-label"><Input id="md-label" autoComplete="off" value={md.label} onChange={(e) => setMd({ ...md, label: e.target.value })} placeholder="例如：YC RFS Winter 2027…" /></Field>
            <Field label="原始網址（選填）" htmlFor="md-url"><Input id="md-url" type="url" autoComplete="off" value={md.original_url} onChange={(e) => setMd({ ...md, original_url: e.target.value })} placeholder="https://…" /></Field>
            <Field label="地區" htmlFor="md-region">
              <Select id="md-region" value={md.region} onChange={(e) => setMd({ ...md, region: e.target.value })}><option value="global">全球</option><option value="taiwan">台灣</option></Select>
            </Field>
          </div>
          <Field label="Markdown 內容" htmlFor="md-body"><Textarea id="md-body" rows={8} required value={md.markdown} onChange={(e) => setMd({ ...md, markdown: e.target.value })} placeholder={"## 標題\n內容…"} /></Field>
          <div className="flex justify-end"><Button type="submit" variant="primary" loading={importMd.isPending} disabled={!md.markdown.trim()}><Upload size={14} aria-hidden /> 匯入 Markdown</Button></div>
        </form>
      </Tabs.Content>
      <Tabs.Content value="url" className="p-4">
        <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); importUrl.mutate(); }}>
          <p className="text-[13px] text-fg-2">擷取單一網頁的標題與正文摘要。會先檢查 robots.txt 與條款封鎖清單（例如 ycombinator.com），並阻擋內部網段位址。</p>
          <div className="grid gap-3 md:grid-cols-[1fr_160px]">
            <Field label="網址" htmlFor="url-input"><Input id="url-input" type="url" inputMode="url" autoComplete="off" spellCheck={false} required value={url.url} onChange={(e) => setUrl({ ...url, url: e.target.value })} placeholder="https://example.com/article…" /></Field>
            <Field label="地區" htmlFor="url-region"><Select id="url-region" value={url.region} onChange={(e) => setUrl({ ...url, region: e.target.value })}><option value="global">全球</option><option value="taiwan">台灣</option></Select></Field>
          </div>
          <div className="flex justify-end"><Button type="submit" variant="primary" loading={importUrl.isPending} disabled={!url.url.trim()}><Upload size={14} aria-hidden /> 匯入網址</Button></div>
        </form>
      </Tabs.Content>
      <Tabs.Content value="startups" className="p-4">
        <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); importStartups.mutate(); }}>
          <p className="text-[13px] text-fg-2">
            欄位：<code className="font-mono text-[12.5px]">name, website, one_liner, description, batch, industries, technologies, region, country, founded_year, business_model, status, funding_stage, funding_amount_usd, funding_date, source_url</code>。只有 name 必填。
          </p>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="格式" htmlFor="st-format"><Select id="st-format" value={startups.format} onChange={(e) => setStartups({ ...startups, format: e.target.value })}><option value="csv">CSV</option><option value="json">JSON</option></Select></Field>
            <Field label="名稱" htmlFor="st-label"><Input id="st-label" autoComplete="off" value={startups.label} onChange={(e) => setStartups({ ...startups, label: e.target.value })} placeholder="例如：台灣 AI 新創名單…" /></Field>
            <Field label="檔案" htmlFor="st-file">
              <Input id="st-file" type="file" accept=".csv,.json,text/csv,application/json" onChange={async (e) => {
                const file = e.target.files?.[0];
                if (file) setStartups({ ...startups, content: await file.text(), format: file.name.endsWith(".json") ? "json" : "csv" });
              }} />
            </Field>
          </div>
          <Field label="內容（可直接貼上）" htmlFor="st-content"><Textarea id="st-content" rows={6} required value={startups.content} onChange={(e) => setStartups({ ...startups, content: e.target.value })} placeholder={"name,website,one_liner,batch\nExample Co,https://example.com,…"} /></Field>
          <div className="flex justify-end"><Button type="submit" variant="primary" loading={importStartups.isPending} disabled={!startups.content.trim()}><Upload size={14} aria-hidden /> 匯入新創名單</Button></div>
        </form>
      </Tabs.Content>
    </Tabs.Root>
  );
}

function JobsTable() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const jobs = useQuery({ queryKey: ["jobs", "history", status], queryFn: () => api<{ items: Job[]; worker: { alive: boolean; last_heartbeat: string | null } }>(`/jobs?limit=60${status ? `&status=${status}` : ""}`), refetchInterval: 5000 });
  const cancel = useMutation({
    mutationFn: (id: number) => api(`/jobs/${id}/cancel`, { method: "POST" }),
    onSuccess: () => { toast.success("已取消工作"); queryClient.invalidateQueries({ queryKey: ["jobs"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  const run = useMutation({
    mutationFn: (job_type: string) => api<{ created: boolean }>("/jobs", { method: "POST", json: { job_type } }),
    onSuccess: (d) => { toast.success(d.created ? "已排入佇列" : "相同工作已在佇列中"); queryClient.invalidateQueries({ queryKey: ["jobs"] }); },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="job-status" className="sr-only">工作狀態</label>
        <Select id="job-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">全部狀態</option>
          <option value="queued">排隊中</option>
          <option value="running">執行中</option>
          <option value="succeeded">成功</option>
          <option value="failed">失敗</option>
        </Select>
        <Button size="sm" onClick={() => run.mutate("process")}>執行分析處理</Button>
        <Button size="sm" onClick={() => run.mutate("analyze")}>執行每日分析</Button>
        <span className="ml-auto text-[12.5px] text-fg-2">
          Worker：{jobs.data?.worker.alive ? <>執行中（心跳 <TimeAgo iso={jobs.data.worker.last_heartbeat} />）</> : "未偵測到"}
        </span>
      </div>
      {jobs.isLoading ? (
        <LoadingRows rows={4} />
      ) : jobs.isError ? (
        <ErrorState error={jobs.error} onRetry={() => jobs.refetch()} />
      ) : !jobs.data?.items.length ? (
        <EmptyState title="還沒有工作紀錄" />
      ) : (
        <div className="overflow-x-auto rounded-md border border-border bg-surface">
          <table className="w-full min-w-[860px] text-left text-[13px]">
            <caption className="sr-only">工作紀錄</caption>
            <thead className="border-b border-border text-[12.5px] text-fg-2">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">工作</th>
                <th scope="col" className="px-3 py-2 font-medium">狀態</th>
                <th scope="col" className="px-3 py-2 font-medium">觸發</th>
                <th scope="col" className="px-3 py-2 font-medium">嘗試</th>
                <th scope="col" className="px-3 py-2 font-medium">建立</th>
                <th scope="col" className="px-3 py-2 font-medium">耗時</th>
                <th scope="col" className="px-3 py-2 font-medium">結果</th>
                <th scope="col" className="px-3 py-2"><span className="sr-only">操作</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {jobs.data.items.map((j) => (
                <tr key={j.id} className="align-top">
                  <td className="px-3 py-2">
                    <span className="font-mono text-[12px] text-fg-3">#{j.id}</span> {JOB_TYPE_LABELS[j.job_type] ?? j.job_type}
                    {j.source_key ? <span className="text-fg-2"> {SOURCE_LABELS[j.source_key] ?? j.source_key}</span> : null}
                  </td>
                  <td className="px-3 py-2"><StatusPill status={j.status} kind="job" /></td>
                  <td className="px-3 py-2 text-fg-2">{{ manual: "手動", schedule: "排程", chain: "自動串接", tick: "Tick" }[j.trigger] ?? j.trigger}</td>
                  <td className="tabular px-3 py-2 text-fg-2">{j.attempts}/{j.max_attempts}</td>
                  <td className="px-3 py-2"><TimeAgo iso={j.created_at} /></td>
                  <td className="tabular px-3 py-2 text-fg-2">{j.duration_s !== null ? `${j.duration_s.toFixed(1)} 秒` : "—"}</td>
                  <td className="max-w-[320px] px-3 py-2 text-[12.5px] break-words text-fg-2">
                    {j.error ? <span className="text-error">{j.error.slice(0, 200)}</span> : j.status === "queued" && j.attempts > 0 ? <>將於 <TimeAgo iso={j.run_after} /> 重試</> : summarize(j)}
                  </td>
                  <td className="px-3 py-2">
                    {j.status === "queued" && (
                      <IconButton label={`取消工作 #${j.id}`} size="sm" onClick={() => cancel.mutate(j.id)}>
                        <XCircle size={15} aria-hidden />
                      </IconButton>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function summarize(j: Job): string {
  const s = j.stats as Record<string, unknown>;
  if (j.job_type === "collect" && typeof s.fetched === "number") return `取得 ${s.fetched}、新增 ${s.inserted}、更新 ${s.updated}`;
  if (j.job_type === "process" && typeof s.processed === "number") return `處理 ${s.processed}、重複 ${s.duplicates}、痛點 ${s.pain_points}、新機會 ${s.opportunities_created}`;
  if (j.job_type === "analyze" && typeof s.opportunities === "number") return `重新評分 ${s.opportunities} 個機會、合併 ${s.merged_clusters} 個群組`;
  if (j.job_type === "report" && Array.isArray(s.reports)) return `產生 ${s.reports.length} 份報告`;
  if (typeof s.skipped === "string") return `略過：${s.skipped}`;
  return "—";
}

export default function SourcesPage() {
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<{ sources: Source[]; catalog: CatalogEntry[] }>("/sources"), refetchInterval: 10000 });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => api<Usage>("/usage") });
  return (
    <div>
      <PageHeader icon={Database} title="資料來源" description="每個來源獨立啟用、排程與失敗，不影響其他來源。只使用官方 API、RSS 與手動匯入；條款與限制記錄於每個來源。" />
      <div className="flex flex-col gap-8 px-4 py-4 md:px-6">
        <Section title="自動蒐集">
          {sources.isLoading ? <LoadingRows rows={5} /> : sources.isError ? <ErrorState error={sources.error} onRetry={() => sources.refetch()} /> : <SourcesTable sources={sources.data!.sources} />}
        </Section>
        <Section title="手動匯入" id="import">
          <ImportPanel />
        </Section>
        <Section title="工作紀錄">
          <JobsTable />
        </Section>
        <Section title="API 用量（14 天）">
          {usage.data?.api.length ? (
            <div className="overflow-x-auto rounded-md border border-border bg-surface">
              <table className="w-full min-w-[560px] text-left text-[13px]">
                <caption className="sr-only">每日 API 請求數</caption>
                <thead className="border-b border-border text-[12.5px] text-fg-2">
                  <tr><th scope="col" className="px-3 py-2 font-medium">日期</th><th scope="col" className="px-3 py-2 font-medium">來源</th><th scope="col" className="px-3 py-2 text-right font-medium">請求</th><th scope="col" className="px-3 py-2 text-right font-medium">錯誤</th><th scope="col" className="px-3 py-2 text-right font-medium">Rate Limit</th><th scope="col" className="px-3 py-2 text-right font-medium">剩餘額度</th></tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {usage.data.api.map((r) => (
                    <tr key={`${r.day}-${r.source}`}>
                      <td className="tabular px-3 py-2">{r.day}</td>
                      <td className="px-3 py-2">{SOURCE_LABELS[r.source] ?? r.source}</td>
                      <td className="tabular px-3 py-2 text-right">{formatNumber(r.requests)}</td>
                      <td className="tabular px-3 py-2 text-right">{r.errors}</td>
                      <td className="tabular px-3 py-2 text-right">{r.rate_limited}</td>
                      <td className="tabular px-3 py-2 text-right">{r.last_remaining ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-[13px] text-fg-3">還沒有 API 用量紀錄。</p>
          )}
        </Section>
        <Section title="已評估但不自動蒐集的來源">
          <ul className="divide-y divide-border rounded-md border border-border bg-surface">
            {sources.data?.catalog.map((c) => (
              <li key={c.key} className="flex flex-col gap-1 px-4 py-3 md:flex-row md:items-start md:gap-4">
                <div className="w-56 shrink-0">
                  <p className="text-[13.5px] font-medium">{c.name}</p>
                  <Badge tone={c.status === "manual" ? "info" : "neutral"}>{c.status === "manual" ? "手動匯入" : "未提供"}</Badge>
                </div>
                <p className="min-w-0 flex-1 text-[13px] text-fg-2">{c.terms}</p>
                <div className="flex shrink-0 gap-3 text-[12.5px]">
                  {c.homepage && <ExternalLink href={c.homepage}>網站</ExternalLink>}
                  {c.terms_url && <ExternalLink href={c.terms_url}>條款</ExternalLink>}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </div>
  );
}
