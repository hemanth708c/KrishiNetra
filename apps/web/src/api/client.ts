import axios, { AxiosError, type AxiosInstance, type AxiosRequestConfig } from "axios";

import type {
  CropListResponse,
  CropResponse,
  CropVarietyListResponse,
  CurrentUserResponse,
  ErrorResponse,
  FarmerInsightsResponse,
  FarmerLocationUpdateRequest,
  FarmerProfileRequest,
  FarmerProfileResponse,
  FarmerProfileUpdateRequest,
  GeospatialHotspotsResponse,
  GeospatialSummaryResponse,
  LoginRequest,
  LoginResponse,
  PredictionResponse,
  RegistrationRequest,
  RegistrationResponse,
  ReportCreateRequest,
  ReportImageUploadResponse,
  ReportListResponse,
  ReportResponse,
  WeatherCurrentResponse,
  WeatherForecastResponse,
} from "./types";

const TOKEN_STORAGE_KEY = "krishinetra_access_token";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (!configured || typeof configured !== "string") {
    return "";
  }
  return configured.replace(/\/+$/, "");
}

export function readStoredToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function writeStoredToken(token: string | null): void {
  try {
    if (token === null) {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    }
  } catch {
    // Ignore storage errors in restricted contexts.
  }
}

function defaultDetailForStatus(status: number): string {
  switch (status) {
    case 401:
      return "Your session has expired or is invalid. Please sign in again.";
    case 403:
      return "Your account does not have farmer access for this action.";
    case 404:
      return "The requested resource was not found.";
    case 409:
      return "This action conflicts with an existing record.";
    case 413:
      return "The selected file exceeds the maximum allowed upload size.";
    case 415:
      return "Unsupported file format. Please upload a JPEG, PNG, or WebP image.";
    case 422:
      return "Please check the submitted details and try again.";
    case 429:
      return "Too many requests. Please wait a moment before trying again.";
    case 502:
    case 503:
      return "This service is temporarily unavailable. Please try again later.";
    default:
      return "An unexpected error occurred while communicating with the server.";
  }
}

export function extractApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<ErrorResponse>;
    const status = axiosErr.response?.status ?? 0;
    const serverDetail = axiosErr.response?.data?.detail;
    const detail =
      typeof serverDetail === "string" && serverDetail.trim().length > 0
        ? serverDetail
        : status > 0
          ? defaultDetailForStatus(status)
          : "Network error: unable to reach the KrishiNetra API.";
    return new ApiError(status, detail);
  }
  return new ApiError(0, "An unexpected error occurred.");
}

type UnauthorizedListener = () => void;

export class KrishiNetraApiClient {
  private readonly http: AxiosInstance;
  private readonly inFlightGets = new Map<string, Promise<unknown>>();
  private unauthorizedListener: UnauthorizedListener | null = null;

  constructor(baseURL: string = getApiBaseUrl()) {
    this.http = axios.create({
      baseURL,
      timeout: 15000,
    });

    this.http.interceptors.request.use((config) => {
      const token = readStoredToken();
      if (token) {
        config.headers = config.headers ?? {};
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    });

    this.http.interceptors.response.use(
      (response) => response,
      (error: unknown) => {
        const apiError = extractApiError(error);
        if (apiError.status === 401 && readStoredToken() !== null) {
          writeStoredToken(null);
          this.unauthorizedListener?.();
        }
        return Promise.reject(apiError);
      },
    );
  }

  setUnauthorizedListener(listener: UnauthorizedListener | null): void {
    this.unauthorizedListener = listener;
  }

  private async getDeduplicated<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
    const key = `${url}:${JSON.stringify(config?.params ?? {})}:${config?.responseType ?? "json"}`;
    const existing = this.inFlightGets.get(key) as Promise<T> | undefined;
    if (existing) {
      return existing;
    }
    const promise = this.http
      .get<T>(url, config)
      .then((res) => res.data)
      .finally(() => {
        this.inFlightGets.delete(key);
      });
    this.inFlightGets.set(key, promise);
    return promise;
  }

  // Auth
  async register(payload: RegistrationRequest): Promise<RegistrationResponse> {
    const { data } = await this.http.post<RegistrationResponse>("/api/v1/auth/register", payload);
    return data;
  }

  async login(payload: LoginRequest): Promise<LoginResponse> {
    const { data } = await this.http.post<LoginResponse>("/api/v1/auth/login", payload);
    return data;
  }

  async getCurrentUser(): Promise<CurrentUserResponse> {
    return this.getDeduplicated<CurrentUserResponse>("/api/v1/auth/me");
  }

  // Farmer profile
  async getMyProfile(): Promise<FarmerProfileResponse> {
    return this.getDeduplicated<FarmerProfileResponse>("/api/v1/farmers/me");
  }

  async createMyProfile(payload: FarmerProfileRequest): Promise<FarmerProfileResponse> {
    const { data } = await this.http.post<FarmerProfileResponse>("/api/v1/farmers/me", payload);
    return data;
  }

  async updateMyProfile(payload: FarmerProfileUpdateRequest): Promise<FarmerProfileResponse> {
    const { data } = await this.http.put<FarmerProfileResponse>("/api/v1/farmers/me", payload);
    return data;
  }

  async updateMyFarmLocation(
    payload: FarmerLocationUpdateRequest,
  ): Promise<FarmerProfileResponse> {
    const { data } = await this.http.put<FarmerProfileResponse>(
      "/api/v1/farmers/me/location",
      payload,
    );
    return data;
  }

  // Crop catalogue
  async listCrops(params?: { q?: string; limit?: number; offset?: number }): Promise<CropListResponse> {
    return this.getDeduplicated<CropListResponse>("/api/v1/crops", { params });
  }

  async getCrop(cropId: string): Promise<CropResponse> {
    return this.getDeduplicated<CropResponse>(`/api/v1/crops/${cropId}`);
  }

  async listCropVarieties(
    cropId: string,
    params?: { q?: string; limit?: number; offset?: number },
  ): Promise<CropVarietyListResponse> {
    return this.getDeduplicated<CropVarietyListResponse>(`/api/v1/crops/${cropId}/varieties`, {
      params,
    });
  }

  // Reports & Images
  async createReport(payload: ReportCreateRequest): Promise<ReportResponse> {
    const { data } = await this.http.post<ReportResponse>("/api/v1/reports", payload);
    return data;
  }

  async listReports(params?: { limit?: number; offset?: number }): Promise<ReportListResponse> {
    return this.getDeduplicated<ReportListResponse>("/api/v1/reports", { params });
  }

  async getReport(reportId: string): Promise<ReportResponse> {
    return this.getDeduplicated<ReportResponse>(`/api/v1/reports/${reportId}`);
  }

  async uploadReportImage(reportId: string, file: File): Promise<ReportImageUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);
    const { data } = await this.http.post<ReportImageUploadResponse>(
      `/api/v1/reports/${reportId}/image`,
      formData,
    );
    return data;
  }

  async fetchReportImageBlob(reportId: string): Promise<Blob> {
    return this.getDeduplicated<Blob>(`/api/v1/reports/${reportId}/image`, {
      responseType: "blob",
    });
  }

  // AI Predictions
  async updateReportCrop(reportId: string, cropId: string): Promise<ReportResponse> {
    const { data } = await this.http.patch<ReportResponse>(`/api/v1/reports/${reportId}/crop`, {
      crop_id: cropId,
    });
    return data;
  }

  async runPrediction(reportId: string): Promise<PredictionResponse> {
    const { data } = await this.http.post<PredictionResponse>(`/api/v1/reports/${reportId}/predict`);
    return data;
  }

  async getPrediction(reportId: string): Promise<PredictionResponse> {
    return this.getDeduplicated<PredictionResponse>(`/api/v1/reports/${reportId}/prediction`);
  }

  // Weather
  async getCurrentWeather(reportId?: string): Promise<WeatherCurrentResponse> {
    return this.getDeduplicated<WeatherCurrentResponse>("/api/v1/weather/current", {
      params: reportId ? { report_id: reportId } : undefined,
    });
  }

  async getWeatherForecast(reportId?: string): Promise<WeatherForecastResponse> {
    return this.getDeduplicated<WeatherForecastResponse>("/api/v1/weather/forecast", {
      params: reportId ? { report_id: reportId } : undefined,
    });
  }

  // Geospatial intelligence
  async getGeospatialSummary(params?: {
    days?: number;
    crop_code?: string;
    district?: string;
    limit?: number;
    offset?: number;
  }): Promise<GeospatialSummaryResponse> {
    return this.getDeduplicated<GeospatialSummaryResponse>("/api/v1/geospatial/summary", { params });
  }

  async getGeospatialHotspots(params?: {
    days?: number;
    min_reports?: number;
    limit?: number;
    offset?: number;
  }): Promise<GeospatialHotspotsResponse> {
    return this.getDeduplicated<GeospatialHotspotsResponse>("/api/v1/geospatial/hotspots", {
      params,
    });
  }

  // Combined insights
  async getMyInsights(params?: {
    report_id?: string;
    crop_code?: string;
    disease_name?: string;
  }): Promise<FarmerInsightsResponse> {
    return this.getDeduplicated<FarmerInsightsResponse>("/api/v1/insights/me", { params });
  }
}

export const apiClient = new KrishiNetraApiClient();
