// Renderiza figuras Plotly vindas do backend, sem barra de ferramentas e sem zoom
// acidental no toque (a figura já chega com eixos fixos).

import Plotly from "plotly.js-dist-min";
import { useEffect, useRef } from "react";
import type { PlotlyFigurePayload } from "../types/api";

interface PlotlyChartProps {
  figure: PlotlyFigurePayload;
  heightPx?: number;
  ariaLabel: string;
}

export function PlotlyChart({
  figure,
  heightPx = 200,
  ariaLabel,
}: PlotlyChartProps) {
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
      displayModeBar: false,
      scrollZoom: false,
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

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className="w-full"
      style={{ minHeight: heightPx }}
    />
  );
}
