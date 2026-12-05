import "@testing-library/jest-dom/vitest";

if (!window.URL.createObjectURL) {
  window.URL.createObjectURL = () => "blob:mock-preview";
}
if (!window.URL.revokeObjectURL) {
  window.URL.revokeObjectURL = () => {};
}

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

window.ResizeObserver = ResizeObserverMock;
