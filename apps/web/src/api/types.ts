export type LanguageCode = "en" | "kn";
export type UserRole = "farmer" | "expert" | "officer";
export type SubmissionType = "disease" | "pest";
export type ReportStatus = "submitted" | "in_review" | "resolved" | "rejected";
export type RiskLevel = "low" | "moderate" | "high" | "unknown";

export interface ErrorResponse {
  detail: string;
}

export interface RegistrationRequest {
  display_name: string;
  phone_number: string;
  password: string;
  preferred_language: LanguageCode;
}

export interface RegistrationResponse {
  message: string;
}

export interface LoginRequest {
  phone_number: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface CurrentUserResponse {
  user_id: string;
  display_name: string;
  phone_number: string | null;
  phone_verified: boolean;
  preferred_language: LanguageCode;
  roles: UserRole[];
}

export interface FarmerProfileRequest {
  farm_name?: string | null;
  village?: string | null;
  taluk?: string | null;
  district?: string | null;
  state?: string;
  farm_latitude?: number | null;
  farm_longitude?: number | null;
  preferred_language?: LanguageCode;
}

export interface FarmerLocationUpdateRequest {
  latitude: number;
  longitude: number;
}

export interface FarmerProfileUpdateRequest extends FarmerProfileRequest {
  display_name?: string;
  preferred_language?: LanguageCode;
}

export interface FarmerProfileResponse {
  id: string;
  user_id: string;
  display_name: string;
  phone_number: string | null;
  phone_verified: boolean;
  preferred_language: LanguageCode;
  farm_name: string | null;
  village: string | null;
  taluk: string | null;
  district: string | null;
  state: string;
  farm_latitude?: number | null;
  farm_longitude?: number | null;
  created_at: string;
  updated_at: string;
}

export interface CropResponse {
  id: string;
  code: string;
  name_en: string;
  name_kn: string;
}

export interface CropListResponse {
  items: CropResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface CropVarietyResponse {
  id: string;
  crop_id: string;
  code: string;
  name_en: string;
  name_kn: string;
}

export interface CropVarietyListResponse {
  crop_id: string;
  items: CropVarietyResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReportCreateRequest {
  crop_id: string;
  crop_variety_id?: string | null;
  submission_type?: SubmissionType;
  description?: string | null;
}

export interface ReportResponse {
  id: string;
  crop_id: string;
  crop_code: string | null;
  crop_name_en: string | null;
  crop_name_kn: string | null;
  crop_variety_id: string | null;
  crop_variety_code: string | null;
  crop_variety_name_en: string | null;
  crop_variety_name_kn: string | null;
  submission_type: SubmissionType;
  status: ReportStatus;
  description: string | null;
  has_image: boolean;
  submitted_at: string;
  created_at: string;
  updated_at: string;
}

export interface ReportListResponse {
  items: ReportResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReportImageUploadResponse {
  report_id: string;
  has_image: true;
  content_type: "image/jpeg" | "image/png" | "image/webp";
  size_bytes: number;
  width: number;
  height: number;
}

export interface ClassProbabilityItem {
  class_label: string;
  crop_code: string;
  disease_name: string;
  probability: number;
}

export interface SeverityAssessmentResponse {
  status: "not_assessed" | "assessed";
  level: "unknown" | "none" | "mild" | "moderate" | "severe";
  method: string | null;
  affected_area_percent: number | null;
  note: string;
}

export interface RecommendationResponse {
  available: boolean;
  guidance_level: "curated" | "general_precautionary";
  summary: string;
  preventive_practices: string[];
  crop_management: string[];
  monitoring: string[];
  expert_consultation: string;
  disclaimer: string;
}

export interface PredictionResponse {
  id: string;
  report_id: string;
  task: SubmissionType;
  model_name: string;
  model_version: string;
  status: "completed" | "failed";
  predicted_class: string;
  crop_code: string;
  detected_crop_code?: string | null;
  crop_mismatch?: boolean;
  detected_condition_kind?: "disease" | "pest" | "healthy" | "uncertain";
  disease_name: string | null;
  top_candidate_class: string | null;
  confidence: number;
  confidence_threshold: number;
  is_uncertain: boolean;
  is_calibrated: boolean;
  ranked_probabilities: ClassProbabilityItem[];
  severity: SeverityAssessmentResponse;
  recommendations: RecommendationResponse;
  disclaimer: string;
  created_at: string;
}

export interface WeatherCurrentResponse {
  provider: string;
  data_kind: "current_observation";
  location_source: "report_location" | "verified_farm_location";
  district: string | null;
  state: string | null;
  observed_at: string;
  timezone: string;
  timezone_abbreviation: string;
  temperature_c: number;
  relative_humidity_percent: number;
  precipitation_mm: number;
  wind_speed_kmh: number;
  weather_code: number;
  weather_condition: string;
  cache_hit: boolean;
  fetched_at: string;
  limitations: string;
}

export interface DailyForecastResponseItem {
  forecast_date: string;
  temperature_max_c: number;
  temperature_min_c: number;
  precipitation_sum_mm: number;
  relative_humidity_mean_percent: number | null;
  weather_code: number;
  weather_condition: string;
}

export interface WeatherForecastResponse {
  provider: string;
  data_kind: "forecast";
  location_source: "report_location" | "verified_farm_location";
  district: string | null;
  state: string | null;
  issued_at: string;
  timezone: string;
  timezone_abbreviation: string;
  days: DailyForecastResponseItem[];
  cache_hit: boolean;
  fetched_at: string;
  limitations: string;
}

export interface DistrictDiseaseAggregateItem {
  district: string;
  state: string;
  crop_code: string;
  crop_name_en: string;
  submission_type: string;
  report_count: number;
}

export interface CropFrequencyResponseItem {
  crop_code: string;
  crop_name_en: string;
  report_count: number;
}

export interface PredictionClassFrequencyResponseItem {
  class_label: string;
  prediction_count: number;
}

export interface GeospatialSummaryResponse {
  status: "available" | "insufficient_data";
  window_days: number;
  window_start: string;
  window_end: string;
  total_reports_current_window: number;
  total_reports_previous_window: number;
  reports_with_spatial_location: number;
  district_summaries: DistrictDiseaseAggregateItem[];
  crop_frequencies: CropFrequencyResponseItem[];
  persisted_prediction_frequencies: PredictionClassFrequencyResponseItem[];
  note: string;
}

export interface SpatialHotspotClusterItem {
  grid_cell_id: string;
  grid_resolution_degrees: number;
  region_district: string | null;
  region_state: string | null;
  report_count: number;
  distinct_farmer_count: number;
  classification: "reported_disease_activity";
}

export interface GeospatialHotspotsResponse {
  status: "available" | "insufficient_data";
  method: string;
  window_days: number;
  min_report_threshold: number;
  min_distinct_farmers: number;
  grid_resolution_degrees: number;
  total_spatial_reports: number;
  hotspots: SpatialHotspotClusterItem[];
  note: string;
}

export interface EnvironmentalRiskResponse {
  crop_code: string;
  disease_name: string;
  risk_level: RiskLevel;
  rule_available: boolean;
  is_environmental_suitability_only: true;
  contributing_factors: string[];
  summary: string;
  rule_source: string | null;
  limitations: string | null;
  disclaimer: string;
}

export interface FarmerReportInsightResponseItem {
  report_id: string;
  crop_code: string;
  submission_type: string;
  status: string;
  submitted_at: string;
}

export interface PersistedPredictionInsightResponseItem {
  prediction_id: string;
  report_id: string;
  model_name: string;
  model_version: string;
  predicted_class: string;
  confidence: number;
  created_at: string;
}

export interface FarmerInsightsResponse {
  district: string | null;
  state: string | null;
  weather_status: "available" | "location_unavailable" | "provider_unavailable";
  weather_note: string;
  current_weather: WeatherCurrentResponse | null;
  forecast_weather: WeatherForecastResponse | null;
  farmer_reports: FarmerReportInsightResponseItem[];
  persisted_predictions: PersistedPredictionInsightResponseItem[];
  regional_activity: GeospatialSummaryResponse;
  environmental_risk_assessments: EnvironmentalRiskResponse[];
}
