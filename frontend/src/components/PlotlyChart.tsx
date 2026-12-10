// Componente React para renderização responsiva de figuras Plotly vindas do backend.

import Plotly from "plotly.js-dist-min";
import { useEffect, useRef } from "react";
import type { PlotlyFigurePayload } from "../types/api";

interface PlotlyChartProps {
  figure: PlotlyFigurePayload;
  heightPx?: number;
}

export function PlotlyChart({ figure, heightPx = 380 }: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) {
      return;
    }

    const mergedLayout: Record<string, unknown> = {
      ...(figure.layout ?? {}),
      autosize: true,
      height: heightPx,
    };

    void Plotly.react(element, figure.data ?? [], mergedLayout, {
      responsive: true,
      displaylogo: false,
    });

    const observer = new ResizeObserver(() => {
      Plotly.Plots.resize(element);
    });
    observer.observe(element);

    return () => {
      observer.disconnect();
      Plotly.purge(element);
    };
  }, [figure, heightPx]);

  return <div ref={containerRef} className="w-full" />;
}
