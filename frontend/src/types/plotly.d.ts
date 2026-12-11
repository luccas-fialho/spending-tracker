declare module "plotly.js-dist-min" {
  export type PlotlyTrace = Record<string, unknown>;
  export type PlotlyLayout = Record<string, unknown>;
  export interface PlotlyConfig {
    responsive?: boolean;
    displaylogo?: boolean;
    displayModeBar?: boolean | "hover";
    scrollZoom?: boolean;
    locale?: string;
  }

  export function react(
    root: HTMLElement,
    data: PlotlyTrace[],
    layout?: PlotlyLayout,
    config?: PlotlyConfig,
  ): Promise<HTMLElement>;

  export function purge(root: HTMLElement): void;

  export const Plots: {
    resize: (root: HTMLElement) => void;
  };
}
