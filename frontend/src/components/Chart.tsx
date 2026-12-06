import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, SVGRenderer]);

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function useThemeVersion(): number {
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const observer = new MutationObserver(() => setVersion((v) => v + 1));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  return version;
}

export interface SeriesPoint {
  label: string;
  value: number | null;
  detail?: string;
}

/** Single-series time chart (bar or line). The data table below it is the accessible equivalent. */
export function TimeSeriesChart({ points, kind = "bar", height = 160, ariaLabel, valueSuffix = "" }: { points: SeriesPoint[]; kind?: "bar" | "line"; height?: number; ariaLabel: string; valueSuffix?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const theme = useThemeVersion();
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current, undefined, { renderer: "svg" });
    const accent = token("--accent");
    const muted = token("--text-tertiary");
    const border = token("--border");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    chart.setOption({
      animation: !reduced,
      animationDuration: 200,
      grid: { left: 32, right: 8, top: 12, bottom: 22 },
      tooltip: {
        trigger: "axis",
        backgroundColor: token("--elevated"),
        borderColor: border,
        textStyle: { color: token("--text"), fontSize: 12 },
        formatter: (params: { dataIndex: number }[]) => {
          const p = points[params[0].dataIndex];
          return `${p.label}<br/>${p.value ?? "—"}${valueSuffix}${p.detail ? `<br/><span style="color:${muted}">${p.detail}</span>` : ""}`;
        },
      },
      xAxis: {
        type: "category",
        data: points.map((p) => p.label),
        axisLine: { lineStyle: { color: border } },
        axisTick: { show: false },
        axisLabel: { color: muted, fontSize: 11, interval: Math.max(0, Math.ceil(points.length / 6) - 1) },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        splitLine: { lineStyle: { color: border, type: "dashed" } },
        axisLabel: { color: muted, fontSize: 11 },
      },
      series: [
        kind === "bar"
          ? { type: "bar", data: points.map((p) => p.value), itemStyle: { color: accent, borderRadius: [2, 2, 0, 0] }, barMaxWidth: 14 }
          : { type: "line", data: points.map((p) => p.value), smooth: false, symbolSize: 5, connectNulls: true, lineStyle: { color: accent, width: 1.75 }, itemStyle: { color: accent } },
      ],
    });
    const resize = new ResizeObserver(() => chart.resize());
    resize.observe(ref.current);
    return () => {
      resize.disconnect();
      chart.dispose();
    };
  }, [points, kind, theme, valueSuffix]);
  return (
    <figure className="m-0">
      <div ref={ref} style={{ height }} role="img" aria-label={ariaLabel} />
      <figcaption className="sr-only">
        <table>
          <tbody>
            {points.map((p) => (
              <tr key={p.label}>
                <th scope="row">{p.label}</th>
                <td>{p.value ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </figcaption>
    </figure>
  );
}
