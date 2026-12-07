import "@testing-library/jest-dom/vitest";

// jsdom lacks ResizeObserver (used by the chart to measure its width).
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;
