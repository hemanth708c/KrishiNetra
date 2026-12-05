import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../App";
import { ApiError, apiClient, readStoredToken, writeStoredToken } from "../api/client";
import type {
  CurrentUserResponse,
  FarmerInsightsResponse,
  GeospatialHotspotsResponse,
  GeospatialSummaryResponse,
} from "../api/types";
import { AuthProvider } from "../auth/AuthContext";
import { I18nProvider } from "../i18n/I18nContext";

const MOCK_USER: CurrentUserResponse = {
  user_id: "00000000-0000-0000-0000-000000000001",
  display_name: "Ramesh Gowda",
  phone_number: "+919876543210",
  phone_verified: false,
  preferred_language: "en",
  roles: ["farmer"],
};

const EMPTY_SUMMARY: GeospatialSummaryResponse = {
  status: "insufficient_data",
  window_days: 30,
  window_start: "2026-11-04T00:00:00Z",
  window_end: "2026-12-04T00:00:00Z",
  total_reports_current_window: 0,
  total_reports_previous_window: 0,
  reports_with_spatial_location: 0,
  district_summaries: [],
  crop_frequencies: [],
  persisted_prediction_frequencies: [],
  note: "Insufficient reported disease activity in the selected window.",
};

const MOCK_INSIGHTS: FarmerInsightsResponse = {
  district: "Bengaluru Rural",
  state: "Karnataka",
  weather_status: "location_unavailable",
  weather_note: "No verified farm or report coordinates are available.",
  current_weather: null,
  forecast_weather: null,
  farmer_reports: [],
  persisted_predictions: [],
  regional_activity: EMPTY_SUMMARY,
  environmental_risk_assessments: [],
};

function renderAt(route: string) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <I18nProvider>
          <AppRoutes />
        </I18nProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("KrishiNetra Frontend", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    writeStoredToken(null);
    localStorage.removeItem("krishinetra_preferred_language");
  });

  it("redirects unauthenticated users from protected routes to login", async () => {
    renderAt("/dashboard");
    expect(
      await screen.findByRole("heading", { name: /sign in to your farm account/i }),
    ).toBeInTheDocument();
  });

  it("validates registration password length and preserves enumeration-safe confirmation", async () => {
    const user = userEvent.setup();
    const regSpy = vi
      .spyOn(apiClient, "register")
      .mockResolvedValue({ message: "Registration request received." });

    renderAt("/register");
    await user.type(screen.getByLabelText(/full name/i), "Ramesh Gowda");
    await user.type(screen.getByLabelText(/phone number/i), "+919876543210");
    await user.type(screen.getByLabelText(/password/i), "short");
    await user.click(screen.getByRole("button", { name: /^register$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/at least 12 characters/i);
    expect(regSpy).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText(/password/i));
    await user.type(screen.getByLabelText(/password/i), "VeryStrongPass123!");
    await user.click(screen.getByRole("button", { name: /^register$/i }));

    expect(await screen.findByText(/registration request received\./i)).toBeInTheDocument();
    expect(regSpy).toHaveBeenCalledTimes(1);
  });

  it("logs in, stores token in sessionStorage, and renders dashboard + mobile navigation", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "login").mockResolvedValue({
      access_token: "test-jwt",
      token_type: "bearer",
      expires_in: 900,
    });
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getMyProfile").mockRejectedValue(new ApiError(404, "Not found"));
    vi.spyOn(apiClient, "listReports").mockResolvedValue({
      items: [],
      total: 0,
      limit: 5,
      offset: 0,
    });
    vi.spyOn(apiClient, "listCrops").mockResolvedValue({
      items: [{ id: "c1", code: "tomato", name_en: "Tomato", name_kn: "ಟೊಮೆಟೊ" }],
      total: 1,
      limit: 6,
      offset: 0,
    });
    vi.spyOn(apiClient, "getMyInsights").mockResolvedValue(MOCK_INSIGHTS);

    renderAt("/login");
    await user.type(screen.getByLabelText(/phone number/i), "+919876543210");
    await user.type(screen.getByLabelText(/password/i), "VeryStrongPass123!");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByText(/welcome, ramesh gowda/i)).toBeInTheDocument();
    expect(readStoredToken()).toBe("test-jwt");

    // Verify fixed top navigation has Overview, Reports, Crops, Weather, More (and no left sidebar).
    const primaryNav = screen.getByRole("navigation", { name: /primary navigation/i });
    expect(primaryNav).toBeInTheDocument();
    expect(primaryNav).toHaveTextContent("Weather");
    await user.click(screen.getByRole("button", { name: /^more$/i }));
    expect(screen.getByRole("menuitem", { name: /disease map/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /insights/i })).toBeInTheDocument();

    const menuButton = screen.getByRole("button", { name: /open navigation menu/i });
    await user.click(menuButton);
    expect(screen.getByRole("navigation", { name: /mobile navigation/i })).toBeInTheDocument();
  });

  it("handles report submission with image upload and confirmation dialog", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "listCrops").mockResolvedValue({
      items: [{ id: "crop-1", code: "tomato", name_en: "Tomato", name_kn: "ಟೊಮೆಟೊ" }],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.spyOn(apiClient, "listCropVarieties").mockResolvedValue({
      crop_id: "crop-1",
      items: [
        { id: "var-1", crop_id: "crop-1", code: "arka", name_en: "Arka", name_kn: "ಅರ್ಕಾ" },
      ],
      total: 1,
      limit: 100,
      offset: 0,
    });
    const createdStub = {
      id: "rep-1",
      crop_id: "crop-1",
      crop_code: "tomato",
      crop_name_en: "Tomato",
      crop_name_kn: "ಟೊಮೆಟೊ",
      crop_variety_id: "var-1",
      crop_variety_code: "arka",
      crop_variety_name_en: "Arka",
      crop_variety_name_kn: "ಅರ್ಕಾ",
      submission_type: "disease" as const,
      status: "submitted" as const,
      description: "Brown spots",
      has_image: true,
      submitted_at: "2026-12-04T12:00:00Z",
      created_at: "2026-12-04T12:00:00Z",
      updated_at: "2026-12-04T12:00:00Z",
    };
    const createSpy = vi.spyOn(apiClient, "createReport").mockResolvedValue(createdStub);
    const uploadSpy = vi.spyOn(apiClient, "uploadReportImage").mockResolvedValue({
      report_id: "rep-1",
      has_image: true,
      content_type: "image/png",
      size_bytes: 120,
      width: 10,
      height: 10,
    });
    vi.spyOn(apiClient, "getReport").mockResolvedValue(createdStub);

    renderAt("/report/new");
    const cropSelect = await screen.findByLabelText(/^crop$/i);
    expect(cropSelect).toBeInTheDocument();
    expect(cropSelect).toHaveTextContent("Tomato");
    expect(cropSelect).not.toHaveTextContent("ಟೊಮೆಟೊ");
    expect(screen.queryByLabelText(/variety/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/observation type/i)).not.toBeInTheDocument();

    const predSpy = vi.spyOn(apiClient, "runPrediction").mockResolvedValue({
      id: "pred-1",
      report_id: "rep-1",
      task: "disease",
      model_name: "krishinetra-resnet50",
      model_version: "1.0.0",
      status: "completed",
      predicted_class: "tomato__early_blight",
      crop_code: "tomato",
      detected_crop_code: "tomato",
      crop_mismatch: false,
      detected_condition_kind: "disease",
      disease_name: "early_blight",
      top_candidate_class: "tomato__early_blight",
      confidence: 0.98,
      confidence_threshold: 0.7,
      is_uncertain: false,
      is_calibrated: true,
      ranked_probabilities: [],
      severity: { status: "not_assessed", level: "unknown", method: null, affected_area_percent: null, note: "N/A" },
      recommendations: {
        available: true,
        guidance_level: "curated",
        summary: "Preliminary screening indicates possible tomato early blight.",
        preventive_practices: ["Rotate crops."],
        crop_management: [],
        monitoring: [],
        expert_consultation: "Consult KVK.",
        disclaimer: "Preliminary only.",
      },
      disclaimer: "Preliminary only.",
      created_at: "2026-12-05T00:00:00Z",
    });

    const file = new File([new Uint8Array([137, 80, 78, 71])], "leaf.png", { type: "image/png" });
    await user.upload(screen.getByLabelText(/upload a clear photograph/i), file);
    await user.click(screen.getByRole("button", { name: /submit & run ai screening/i }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^submit & screen$/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
      expect(uploadSpy).toHaveBeenCalledTimes(1);
      expect(predSpy).toHaveBeenCalledWith("rep-1");
    });
  });

  it("displays AI unavailable 503 message honestly without fabricating predictions", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getReport").mockResolvedValue({
      id: "rep-503",
      crop_id: "crop-1",
      crop_code: "tomato",
      crop_name_en: "Tomato",
      crop_name_kn: "ಟೊಮೆಟೊ",
      crop_variety_id: null,
      crop_variety_code: null,
      crop_variety_name_en: null,
      crop_variety_name_kn: null,
      submission_type: "disease",
      status: "submitted",
      description: null,
      has_image: true,
      submitted_at: "2026-12-04T12:00:00Z",
      created_at: "2026-12-04T12:00:00Z",
      updated_at: "2026-12-04T12:00:00Z",
    });
    vi.spyOn(apiClient, "fetchReportImageBlob").mockResolvedValue(new Blob(["img"], { type: "image/png" }));
    vi.spyOn(apiClient, "getPrediction").mockRejectedValue(new ApiError(404, "Prediction not found."));
    vi.spyOn(apiClient, "runPrediction").mockRejectedValue(
      new ApiError(503, "Disease classification model is unavailable."),
    );

    renderAt("/reports/rep-503");
    const runBtn = await screen.findByRole("button", { name: /run ai screening/i });
    await user.click(runBtn);

    expect(
      await screen.findByText(/ai disease detection is temporarily unavailable/i),
    ).toBeInTheDocument();
  });

  it("renders weather unavailable state when coordinates are missing", async () => {
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getCurrentWeather").mockRejectedValue(
      new ApiError(422, "No verified farm or report coordinates are available."),
    );
    vi.spyOn(apiClient, "getWeatherForecast").mockRejectedValue(
      new ApiError(422, "No verified farm or report coordinates are available."),
    );

    renderAt("/weather");
    expect(
      await screen.findByText(/verified farm coordinates unavailable/i),
    ).toBeInTheDocument();
  });

  it("validates and saves farm coordinates on Weather page then loads weather", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getMyProfile").mockResolvedValue({
      id: "prof-1",
      user_id: "user-1",
      display_name: "Test Farmer",
      phone_number: "+919876543210",
      phone_verified: true,
      preferred_language: "en",
      farm_name: null,
      village: null,
      taluk: null,
      district: "Bengaluru Urban",
      state: "Karnataka",
      farm_latitude: null,
      farm_longitude: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });
    const currentSpy = vi
      .spyOn(apiClient, "getCurrentWeather")
      .mockRejectedValueOnce(new ApiError(422, "No verified farm or report coordinates are available."))
      .mockResolvedValueOnce({
        provider: "open-meteo",
        data_kind: "current_observation",
        location_source: "verified_farm_location",
        district: "Bengaluru Urban",
        state: "Karnataka",
        observed_at: "2026-12-05T10:00",
        timezone: "Asia/Kolkata",
        timezone_abbreviation: "IST",
        temperature_c: 28.4,
        relative_humidity_percent: 62,
        precipitation_mm: 0.0,
        wind_speed_kmh: 11.2,
        weather_code: 1,
        weather_condition: "Mainly clear",
        cache_hit: false,
        fetched_at: new Date().toISOString(),
        limitations: "Ambient macro-weather only.",
      });
    const forecastSpy = vi
      .spyOn(apiClient, "getWeatherForecast")
      .mockRejectedValueOnce(new ApiError(422, "No verified farm or report coordinates are available."))
      .mockResolvedValueOnce({
        provider: "open-meteo",
        data_kind: "forecast",
        location_source: "verified_farm_location",
        district: "Bengaluru Urban",
        state: "Karnataka",
        issued_at: new Date().toISOString(),
        timezone: "Asia/Kolkata",
        timezone_abbreviation: "IST",
        days: [
          {
            forecast_date: "2026-12-05",
            temperature_max_c: 30,
            temperature_min_c: 19,
            precipitation_sum_mm: 1.5,
            relative_humidity_mean_percent: 64,
            weather_code: 2,
            weather_condition: "Partly cloudy",
          },
        ],
        cache_hit: false,
        fetched_at: new Date().toISOString(),
        limitations: "Ambient macro-weather only.",
      });
    const saveLocSpy = vi.spyOn(apiClient, "updateMyFarmLocation").mockResolvedValue({
      id: "prof-1",
      user_id: "user-1",
      display_name: "Test Farmer",
      phone_number: "+919876543210",
      phone_verified: true,
      preferred_language: "en",
      farm_name: null,
      village: null,
      taluk: null,
      district: "Bengaluru Urban",
      state: "Karnataka",
      farm_latitude: 12.9716,
      farm_longitude: 77.5946,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    renderAt("/weather");
    const latInput = await screen.findByLabelText(/latitude/i);
    const lonInput = screen.getByLabelText(/longitude/i);

    await user.type(latInput, "95");
    await user.type(lonInput, "77.5946");
    await user.click(screen.getByRole("button", { name: /save farm location/i }));
    expect(await screen.findByText(/valid latitude/i)).toBeInTheDocument();
    expect(saveLocSpy).not.toHaveBeenCalled();

    await user.clear(latInput);
    await user.type(latInput, "12.9716");
    await user.click(screen.getByRole("button", { name: /save farm location/i }));

    await waitFor(() => {
      expect(saveLocSpy).toHaveBeenCalledWith({ latitude: 12.9716, longitude: 77.5946 });
      expect(currentSpy).toHaveBeenCalledTimes(2);
      expect(forecastSpy).toHaveBeenCalledTimes(2);
    });
    expect(await screen.findByText("28.4°C")).toBeInTheDocument();
  });

  it("renders insufficient-data privacy state on Disease Intelligence without coordinates", async () => {
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getGeospatialSummary").mockResolvedValue(EMPTY_SUMMARY);
    const hotspots: GeospatialHotspotsResponse = {
      status: "insufficient_data",
      method: "postgis_st_snaptogrid",
      window_days: 30,
      min_report_threshold: 5,
      min_distinct_farmers: 2,
      grid_resolution_degrees: 0.25,
      total_spatial_reports: 2,
      hotspots: [],
      note: "Insufficient georeferenced reports (2) to identify regional activity clusters.",
    };
    vi.spyOn(apiClient, "getGeospatialHotspots").mockResolvedValue(hotspots);

    renderAt("/intelligence");
    await waitFor(() => {
      expect(
        screen.getByText(/no regional clusters meet privacy thresholds/i),
      ).toBeInTheDocument();
    });
  });

  it("renders scroll-controlled hero video without autoplay and scrubs proportionally on scroll", async () => {
    const rafCallbacks: FrameRequestCallback[] = [];
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      rafCallbacks.push(cb);
      return rafCallbacks.length;
    });
    vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => {});

    const { container } = renderAt("/");
    expect(
      screen.getByRole("heading", { level: 1, name: /krishinetra/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /explore krishinetra/i })).toBeInTheDocument();

    const video = container.querySelector("video") as HTMLVideoElement;
    expect(video).not.toBeNull();
    expect(video.hasAttribute("autoplay")).toBe(false);
    expect(video.loop).toBe(false);
    expect(video.muted).toBe(true);
    expect(video.playsInline).toBe(true);
    expect(video.getAttribute("preload")).toBe("metadata");

    const playSpy = vi.spyOn(video, "play").mockResolvedValue(undefined);
    Object.defineProperty(video, "readyState", { configurable: true, value: 1 });
    Object.defineProperty(video, "duration", { configurable: true, value: 10 });
    Object.defineProperty(video, "paused", { configurable: true, value: true });
    Object.defineProperty(video, "seeking", { configurable: true, value: false });

    const section = container.querySelector(
      'section[aria-label="KrishiNetra crop field showcase"]',
    ) as HTMLElement;
    const heading = screen.getByRole("heading", { level: 1, name: /krishinetra/i });
    let mockTop = 0;
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 1000 });
    vi.spyOn(section, "getBoundingClientRect").mockImplementation(
      () =>
        ({
          top: mockTop,
          height: 2650,
          bottom: mockTop + 2650,
          left: 0,
          right: 1280,
          width: 1280,
          x: 0,
          y: mockTop,
          toJSON: () => ({}),
        }) as DOMRect,
    );

    const flushRafs = (maxFrames = 60) => {
      let count = 0;
      while (rafCallbacks.length && count < maxFrames) {
        count += 1;
        rafCallbacks.shift()!(count * 16);
      }
    };

    video.dispatchEvent(new Event("loadedmetadata"));
    flushRafs();
    expect(video.currentTime).toBe(0);
    expect(heading.style.transform).toContain("scale(1.0000)");
    expect(Number.parseFloat(heading.style.opacity)).toBeCloseTo(0.85, 2);

    // Scroll down 50% through the 1650px sticky travel -> settles near 5.0s, scales up, full opacity.
    mockTop = -825;
    window.dispatchEvent(new Event("scroll"));
    flushRafs();
    expect(video.currentTime).toBeCloseTo(5.0, 1);
    expect(heading.style.transform).toContain("scale(1.5250)");
    expect(Number.parseFloat(heading.style.opacity)).toBeCloseTo(1.0, 2);

    // Scroll to 100% -> video reaches end, title fades out cleanly.
    mockTop = -1650;
    window.dispatchEvent(new Event("scroll"));
    flushRafs();
    expect(video.currentTime).toBeCloseTo(10.0, 1);
    expect(Number.parseFloat(heading.style.opacity)).toBeCloseTo(0, 2);

    // Scroll up to 25% -> reverses smoothly toward 2.5s and title reappears.
    mockTop = -412.5;
    window.dispatchEvent(new Event("scroll"));
    flushRafs();
    expect(video.currentTime).toBeCloseTo(2.5, 1);
    expect(Number.parseFloat(heading.style.opacity)).toBeCloseTo(1.0, 2);
    expect(playSpy).not.toHaveBeenCalled();
  });

  it("toggles clear vs 6px glass navbar at hero boundary and keeps glass on other routes", async () => {
    let observerCallback: ((entries: IntersectionObserverEntry[]) => void) | null = null;
    class MockIntersectionObserver {
      constructor(cb: (entries: IntersectionObserverEntry[]) => void) {
        observerCallback = cb;
      }
      observe() {}
      disconnect() {}
    }
    vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);

    const { container } = renderAt("/");
    const header = container.querySelector("header") as HTMLElement;
    expect(header.className).toContain("kn-nav-clear");
    expect(header.className).not.toContain("kn-nav-glass");

    // Simulate scrolling past the hero video into #platform-overview.
    await waitFor(() => expect(observerCallback).not.toBeNull());
    observerCallback!([{ isIntersecting: false } as IntersectionObserverEntry]);
    await waitFor(() => expect(header.className).toContain("kn-nav-glass"));

    // Simulate scrolling back up into the hero video.
    observerCallback!([{ isIntersecting: true } as IntersectionObserverEntry]);
    await waitFor(() => expect(header.className).toContain("kn-nav-clear"));

    // Auth route always uses kn-nav-glass and exposes Back to home link.
    const loginView = renderAt("/login");
    const loginHeader = loginView.container.querySelector("header") as HTMLElement;
    expect(loginHeader.className).toContain("kn-nav-glass");
    const backLink = loginView.getByRole("link", { name: /back to home/i });
    expect(backLink).toHaveAttribute("href", "/");
    vi.unstubAllGlobals();
  });

  it("displays all 14 crops on one page, opens crop guide modal on click, and closes with button or Escape", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);

    const fourteenCrops = [
      { id: "c1", code: "apple", name_en: "Apple", name_kn: "ಸೇಬು" },
      { id: "c2", code: "bell_pepper", name_en: "Bell Pepper", name_kn: "ದೊಣ್ಣೆ ಮೆಣಸಿನಕಾಯಿ" },
      { id: "c3", code: "blueberry", name_en: "Blueberry", name_kn: "ಬ್ಲೂಬೆರಿ" },
      { id: "c4", code: "cherry", name_en: "Cherry", name_kn: "ಚೆರ್ರಿ" },
      { id: "c5", code: "grape", name_en: "Grape", name_kn: "ದ್ರಾಕ್ಷಿ" },
      { id: "c6", code: "maize", name_en: "Maize", name_kn: "ಮೆಕ್ಕೆಜೋಳ" },
      { id: "c7", code: "orange", name_en: "Orange", name_kn: "ಕಿತ್ತಳೆ" },
      { id: "c8", code: "peach", name_en: "Peach", name_kn: "ಪೀಚ್" },
      { id: "c9", code: "potato", name_en: "Potato", name_kn: "ಆಲೂಗಡ್ಡೆ" },
      { id: "c10", code: "raspberry", name_en: "Raspberry", name_kn: "ರಾಸ್ಪ್ಬೆರಿ" },
      { id: "c11", code: "soybean", name_en: "Soybean", name_kn: "ಸೋಯಾಬೀನ್" },
      { id: "c12", code: "squash", name_en: "Squash", name_kn: "ಕುಂಬಳಕಾಯಿ" },
      { id: "c13", code: "strawberry", name_en: "Strawberry", name_kn: "ಸ್ಟ್ರಾಬೆರಿ" },
      { id: "c14", code: "tomato", name_en: "Tomato", name_kn: "ಟೊಮೆಟೊ" },
    ];
    const listSpy = vi.spyOn(apiClient, "listCrops").mockResolvedValue({
      items: fourteenCrops,
      total: 14,
      limit: 50,
      offset: 0,
    });

    renderAt("/crops");
    expect(await screen.findByText("14 active crop(s)")).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalledWith({ q: undefined, limit: 50, offset: 0 });
    expect(screen.queryByRole("button", { name: /inspect varieties/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/variety details/i)).not.toBeInTheDocument();

    for (const crop of fourteenCrops) {
      expect(screen.getByText(crop.name_en)).toBeInTheDocument();
    }

    // Click Tomato card -> opens modal with Tomato details including pest badge
    await user.click(screen.getByRole("button", { name: /tomato/i }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(document.body.style.overflow).toBe("hidden");
    expect(screen.getByText(/pest: two-spotted spider mite/i)).toBeInTheDocument();
    expect(screen.getByText(/disease: early blight/i)).toBeInTheDocument();

    // Close with Escape
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(document.body.style.overflow).not.toBe("hidden");

    // Click Apple card -> opens modal, then close with X button
    await user.click(screen.getByRole("button", { name: /apple/i }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/disease: apple scab/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /close crop details/i }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("places Weather in primary navigation and keeps Disease Map and Insights inside More", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getCurrentWeather").mockRejectedValue(
      new ApiError(422, "No verified farm or report coordinates are available."),
    );
    vi.spyOn(apiClient, "getWeatherForecast").mockRejectedValue(
      new ApiError(422, "No verified farm or report coordinates are available."),
    );

    renderAt("/weather");
    const nav = await screen.findByRole("navigation", { name: /primary navigation/i });
    const weatherLink = Array.from(nav.querySelectorAll("a")).find(
      (el) => el.textContent === "Weather",
    );
    expect(weatherLink).toBeDefined();
    expect(weatherLink?.getAttribute("href")).toBe("/weather");
    expect(weatherLink?.className).toContain("text-[#e8d5b7]");

    const moreBtn = screen.getByRole("button", { name: /more/i });
    await user.click(moreBtn);
    const menu = screen.getByRole("menu");
    expect(menu).toHaveTextContent("Disease Map");
    expect(menu).toHaveTextContent("Insights");
    expect(menu).not.toHaveTextContent("Weather");
  });

  it("displays Kannada UI and Kannada-only crop names when preferred_language is kn", async () => {
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue({
      ...MOCK_USER,
      preferred_language: "kn",
    });
    vi.spyOn(apiClient, "listCrops").mockResolvedValue({
      items: [
        { id: "c1", code: "apple", name_en: "Apple", name_kn: "ಸೇಬು" },
        { id: "c14", code: "tomato", name_en: "Tomato", name_kn: "ಟೊಮೆಟೊ" },
      ],
      total: 2,
      limit: 50,
      offset: 0,
    });

    renderAt("/crops");
    expect(await screen.findByText("ಸೇಬು")).toBeInTheDocument();
    expect(screen.getByText("ಟೊಮೆಟೊ")).toBeInTheDocument();
    expect(screen.queryByText("Apple")).not.toBeInTheDocument();
    expect(screen.queryByText("Tomato")).not.toBeInTheDocument();

    const nav = screen.getByRole("navigation", { name: /primary navigation/i });
    expect(nav).toHaveTextContent("ಹವಾಮಾನ");
    expect(nav).toHaveTextContent("ಬೆಳೆಗಳು");
  });

  it("handles crop mismatch on ReportDetailPage and allows confirming detected crop", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getReport").mockResolvedValue({
      id: "rep-mismatch",
      crop_id: "c1",
      crop_code: "apple",
      crop_name_en: "Apple",
      crop_name_kn: "ಸೇಬು",
      crop_variety_id: null,
      crop_variety_code: null,
      crop_variety_name_en: null,
      crop_variety_name_kn: null,
      submission_type: "disease",
      status: "submitted",
      description: null,
      has_image: true,
      submitted_at: "2026-12-05T00:00:00Z",
      created_at: "2026-12-05T00:00:00Z",
      updated_at: "2026-12-05T00:00:00Z",
    });
    vi.spyOn(apiClient, "fetchReportImageBlob").mockResolvedValue(new Blob(["img"]));
    vi.spyOn(apiClient, "getPrediction").mockResolvedValue({
      id: "pred-m",
      report_id: "rep-mismatch",
      task: "disease",
      model_name: "krishinetra-resnet50",
      model_version: "1.0.0",
      status: "completed",
      predicted_class: "crop_mismatch",
      crop_code: "apple",
      detected_crop_code: "tomato",
      crop_mismatch: true,
      detected_condition_kind: "disease",
      disease_name: null,
      top_candidate_class: "tomato__early_blight",
      confidence: 0.95,
      confidence_threshold: 0.7,
      is_uncertain: false,
      is_calibrated: true,
      ranked_probabilities: [],
      severity: { status: "not_assessed", level: "unknown", method: null, affected_area_percent: null, note: "N/A" },
      recommendations: {
        available: false,
        guidance_level: "general_precautionary",
        summary: "General precautions only.",
        preventive_practices: [],
        crop_management: [],
        monitoring: [],
        expert_consultation: "Consult KVK.",
        disclaimer: "Preliminary only.",
      },
      disclaimer: "Preliminary only.",
      created_at: "2026-12-05T00:00:00Z",
    });
    vi.spyOn(apiClient, "listCrops").mockResolvedValue({
      items: [
        { id: "c1", code: "apple", name_en: "Apple", name_kn: "ಸೇಬು" },
        { id: "c14", code: "tomato", name_en: "Tomato", name_kn: "ಟೊಮೆಟೊ" },
      ],
      total: 2,
      limit: 100,
      offset: 0,
    });
    const updateCropSpy = vi.spyOn(apiClient, "updateReportCrop").mockResolvedValue({
      id: "rep-mismatch",
      crop_id: "c14",
      crop_code: "tomato",
      crop_name_en: "Tomato",
      crop_name_kn: "ಟೊಮೆಟೊ",
      crop_variety_id: null,
      crop_variety_code: null,
      crop_variety_name_en: null,
      crop_variety_name_kn: null,
      submission_type: "disease",
      status: "submitted",
      description: null,
      has_image: true,
      submitted_at: "2026-12-05T00:00:00Z",
      created_at: "2026-12-05T00:00:00Z",
      updated_at: "2026-12-05T00:00:00Z",
    });
    const rerunSpy = vi.spyOn(apiClient, "runPrediction").mockResolvedValue({
      id: "pred-fixed",
      report_id: "rep-mismatch",
      task: "disease",
      model_name: "krishinetra-resnet50",
      model_version: "1.0.0",
      status: "completed",
      predicted_class: "tomato__early_blight",
      crop_code: "tomato",
      detected_crop_code: "tomato",
      crop_mismatch: false,
      detected_condition_kind: "disease",
      disease_name: "early_blight",
      top_candidate_class: "tomato__early_blight",
      confidence: 0.96,
      confidence_threshold: 0.7,
      is_uncertain: false,
      is_calibrated: true,
      ranked_probabilities: [],
      severity: { status: "not_assessed", level: "unknown", method: null, affected_area_percent: null, note: "N/A" },
      recommendations: {
        available: true,
        guidance_level: "curated",
        summary: "Early blight guidance.",
        preventive_practices: [],
        crop_management: [],
        monitoring: [],
        expert_consultation: "Consult KVK.",
        disclaimer: "Preliminary only.",
      },
      disclaimer: "Preliminary only.",
      created_at: "2026-12-05T00:00:00Z",
    });

    renderAt("/reports/rep-mismatch");
    const confirmBtn = await screen.findByRole("button", { name: /confirm detected crop/i });
    expect((await screen.findAllByText(/crop mismatch detected/i)).length).toBeGreaterThanOrEqual(1);
    await user.click(confirmBtn);
    await waitFor(() => {
      expect(updateCropSpy).toHaveBeenCalledWith("rep-mismatch", "c14");
      expect(rerunSpy).toHaveBeenCalledWith("rep-mismatch");
    });
    expect(await screen.findByText(/early blight guidance/i)).toBeInTheDocument();
  });

  it("filters supported diseases by selected crop on Insights in English and Kannada", async () => {
    const user = userEvent.setup();
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    const insightsSpy = vi.spyOn(apiClient, "getMyInsights").mockResolvedValue({
      ...MOCK_INSIGHTS,
      environmental_risk_assessments: [
        {
          crop_code: "maize",
          disease_name: "northern_leaf_blight",
          rule_available: true,
          risk_level: "moderate",
          is_environmental_suitability_only: true,
          summary: "Moderate humidity may favour northern leaf blight.",
          contributing_factors: ["Humidity above 70%"],
          rule_source: "Extension pathology",
          limitations: "Environmental suitability only.",
          disclaimer: "Not a disease diagnosis.",
        },
      ],
    });

    const { unmount } = renderAt("/insights");
    const cropSelect = await screen.findByLabelText(/^crop$/i);
    const diseaseSelect = screen.getByLabelText(/^disease$/i);

    expect(cropSelect).toHaveTextContent("Apple");
    expect(cropSelect).toHaveTextContent("Bell Pepper");
    expect(cropSelect).toHaveTextContent("Cherry");
    expect(cropSelect).toHaveTextContent("Grape");
    expect(cropSelect).toHaveTextContent("Maize");
    expect(cropSelect).toHaveTextContent("Peach");
    expect(cropSelect).toHaveTextContent("Potato");
    expect(cropSelect).toHaveTextContent("Squash");
    expect(cropSelect).toHaveTextContent("Strawberry");
    expect(cropSelect).toHaveTextContent("Tomato");
    expect(diseaseSelect).toHaveTextContent("Late Blight");
    expect(diseaseSelect).toHaveTextContent("Early Blight");
    expect(diseaseSelect).toHaveTextContent("Leaf Mold");
    expect(diseaseSelect).toHaveTextContent("Bacterial Spot");
    expect(diseaseSelect).toHaveTextContent("Septoria Leaf Spot");
    expect(diseaseSelect).toHaveTextContent("Target Spot");

    await user.selectOptions(cropSelect, "apple");
    expect(diseaseSelect).toHaveTextContent("Apple Scab");
    expect(diseaseSelect).toHaveTextContent("Black Rot");
    expect(diseaseSelect).toHaveTextContent("Cedar Apple Rust");
    expect(diseaseSelect).not.toHaveTextContent("Late Blight");

    await user.selectOptions(cropSelect, "grape");
    expect(diseaseSelect).toHaveTextContent("Black Rot");
    expect(diseaseSelect).toHaveTextContent("Leaf Blight (Isariopsis Leaf Spot)");
    expect(diseaseSelect).not.toHaveTextContent("Esca (Black Measles)");

    await user.selectOptions(cropSelect, "maize");
    expect(diseaseSelect).toHaveTextContent("Northern Leaf Blight");
    expect(diseaseSelect).toHaveTextContent("Common Rust");
    expect(diseaseSelect).toHaveTextContent("Cercospora (Gray) Leaf Spot");
    expect(diseaseSelect).not.toHaveTextContent("Late Blight");

    await user.click(screen.getByRole("button", { name: /update insights/i }));
    await waitFor(() => {
      expect(insightsSpy).toHaveBeenLastCalledWith({
        crop_code: "maize",
        disease_name: "northern_leaf_blight",
      });
    });
    expect(await screen.findByText(/risk: moderate/i)).toBeInTheDocument();
    expect(screen.getByText(/practical preventive measures/i)).toBeInTheDocument();
    unmount();

    // Kannada interface
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue({
      ...MOCK_USER,
      preferred_language: "kn",
    });
    renderAt("/insights");
    const knCropSelect = await screen.findByLabelText(/^ಬೆಳೆ$/i);
    const knDiseaseSelect = screen.getByLabelText(/^ರೋಗ$/i);
    expect(knCropSelect).toHaveTextContent("ಸೇಬು");
    expect(knCropSelect).toHaveTextContent("ದ್ರಾಕ್ಷಿ");
    expect(knCropSelect).toHaveTextContent("ಟೊಮೆಟೊ");
    expect(knCropSelect).toHaveTextContent("ಮೆಕ್ಕೆಜೋಳ");
    expect(knCropSelect).not.toHaveTextContent("Tomato");
    expect(knDiseaseSelect).toHaveTextContent("ಹಿಂಗಾರು ಕಮಟು ರೋಗ (ಲೇಟ್ ಬ್ಲೈಟ್)");
    expect(
      screen.getByText(/ಪರಿಶೀಲಿತ ಹವಾಮಾನ ನಿಯಮಗಳಿರುವ 10 ಬೆಳೆಗಳಿಗೆ/i),
    ).toBeInTheDocument();
    expect(await screen.findByText(/ಅಪಾಯ: ಮಧ್ಯಮ/i)).toBeInTheDocument();
    unmount();

    // Insufficient-data / location-unavailable state
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "getMyInsights").mockResolvedValue({
      ...MOCK_INSIGHTS,
      weather_status: "location_unavailable",
      current_weather: null,
      forecast_weather: null,
      environmental_risk_assessments: [
        {
          crop_code: "grape",
          disease_name: "esca_black_measles",
          rule_available: false,
          risk_level: "unknown",
          is_environmental_suitability_only: true,
          summary: "No validated rule.",
          contributing_factors: [],
          rule_source: null,
          limitations: "Trunk disease.",
          disclaimer: "Not a diagnosis.",
        },
      ],
    });
    renderAt("/insights");
    expect(await screen.findByText(/set farm location on weather page/i)).toBeInTheDocument();
    expect(
      screen.getByText(/verified environmental risk information is not yet available/i),
    ).toBeInTheDocument();
  });

  it("explains Disease Map privacy thresholds in English and Kannada when data is insufficient", async () => {
    writeStoredToken("valid-token");
    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue(MOCK_USER);
    vi.spyOn(apiClient, "listCrops").mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
    vi.spyOn(apiClient, "getGeospatialSummary").mockResolvedValue(EMPTY_SUMMARY);
    vi.spyOn(apiClient, "getGeospatialHotspots").mockResolvedValue({
      status: "insufficient_data",
      method: "postgis_st_snaptogrid",
      window_days: 30,
      min_report_threshold: 5,
      min_distinct_farmers: 2,
      grid_resolution_degrees: 0.25,
      total_spatial_reports: 1,
      hotspots: [],
      note: "Insufficient georeferenced reports.",
    });

    const { unmount } = renderAt("/intelligence");
    expect(
      await screen.findByText(/at least 5 reports from at least 2 different farmers/i),
    ).toBeInTheDocument();
    unmount();

    vi.spyOn(apiClient, "getCurrentUser").mockResolvedValue({
      ...MOCK_USER,
      preferred_language: "kn",
    });
    renderAt("/intelligence");
    expect(await screen.findByText(/ಕನಿಷ್ಠ 2 ವಿಭಿನ್ನ ರೈತರಿಂದ ಕನಿಷ್ಠ 5 ವರದಿಗಳು/i)).toBeInTheDocument();
  });
});
