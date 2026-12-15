"use client";

import { CandlestickSeries, ColorType, createChart, CrosshairMode, HistogramSeries, LineSeries, type Time } from "lightweight-charts";
import { useEffect, useId, useRef } from "react";
import type { Candle } from "./api";

export type Curve = { name: string; points: { date: string; value: number }[] };
const chartTime = (value: string) => (value.includes("T") ? Date.parse(value) / 1000 : value) as Time;
const colors = ["#43e8b1", "#8fa5ff", "#f4bd67", "#fa788b", "#67cff4", "#f499d9", "#bdd273"];

export function MarketChart({ candles, curves, height = 335, simple = false, label = "Daily candlestick and volume chart" }:
  { candles?: Candle[]; curves?: Curve[]; height?: number; simple?: boolean; label?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => {
    const element = ref.current;
    if (!element || (!candles?.length && !curves?.length)) return;
    const chart = createChart(element, {
      autoSize: true, height,
      layout: { background: { type: ColorType.Solid, color: "#0e1726" }, textColor: "#8494ae", attributionLogo: true },
      grid: { vertLines: { color: "#192537" }, horzLines: { color: "#192537" } },
      rightPriceScale: { borderColor: "#243247" },
      timeScale: { borderColor: "#243247", rightOffset: 4, timeVisible: candles?.[0]?.date.includes("T") ?? false },
      crosshair: { mode: CrosshairMode.Normal },
    });
    if (candles?.length) {
      const prices = chart.addSeries(CandlestickSeries, {
        upColor: "#46d9aa", downColor: "#f27588", borderVisible: false, wickUpColor: "#46d9aa", wickDownColor: "#f27588",
      });
      prices.priceScale().applyOptions({ scaleMargins: { top: 0.1, bottom: simple ? 0.12 : 0.2 } });
      prices.setData(candles.map(({ date, ...candle }) => ({ time: chartTime(date), ...candle })));
      if (!simple) {
        const volumes = chart.addSeries(HistogramSeries, {
          priceScaleId: "", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false,
        });
        volumes.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
        volumes.setData(candles.map(row => ({ time: chartTime(row.date), value: row.volume,
          color: row.close >= row.open ? "#276b62" : "#743c55" })));
      }
    }
    curves?.forEach((curve, index) => {
      const line = chart.addSeries(LineSeries, { title: curve.name, color: colors[index % colors.length], lineWidth: 2 });
      line.setData(curve.points.map(point => ({ time: chartTime(point.date), value: point.value })));
    });
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [candles, curves, height, simple]);

  return <div className="chart" role="img" aria-labelledby={id} style={{ minHeight: height }}>
    <span className="sr-only" id={id}>{label}</span><div ref={ref} style={{ height }} />
  </div>;
}
