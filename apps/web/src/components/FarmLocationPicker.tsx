import L from "leaflet";
import { LocateFixed, MapPin, Save } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { apiClient, extractApiError } from "../api/client";
import type { FarmerProfileResponse } from "../api/types";
import { AlertBanner, Button, GlassPanel } from "./ui";

interface FarmLocationPickerProps {
  initialLatitude?: number | null;
  initialLongitude?: number | null;
  onSaved: (profile: FarmerProfileResponse) => void;
  onCancel?: () => void;
}

export function validateFarmCoordinates(latRaw: string, lonRaw: string): {
  latitude: number;
  longitude: number;
} | null {
  if (!latRaw.trim() || !lonRaw.trim()) {
    return null;
  }
  const latitude = Number(latRaw);
  const longitude = Number(lonRaw);
  if (
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  ) {
    return null;
  }
  return { latitude, longitude };
}

export function FarmLocationPicker({
  initialLatitude = null,
  initialLongitude = null,
  onSaved,
  onCancel,
}: FarmLocationPickerProps) {
  const [latInput, setLatInput] = useState(
    initialLatitude !== null && initialLatitude !== undefined ? String(initialLatitude) : "",
  );
  const [lonInput, setLonInput] = useState(
    initialLongitude !== null && initialLongitude !== undefined ? String(initialLongitude) : "",
  );
  const [isLocating, setIsLocating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [geoMessage, setGeoMessage] = useState<string | null>(null);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);

  useEffect(() => {
    const container = mapContainerRef.current;
    if (!container || mapRef.current) return;

    try {
      const center: [number, number] =
        initialLatitude !== null &&
        initialLatitude !== undefined &&
        initialLongitude !== null &&
        initialLongitude !== undefined
          ? [initialLatitude, initialLongitude]
          : [15.3173, 75.7139];

      const map = L.map(container, {
        center,
        zoom: initialLatitude !== null ? 11 : 6,
      });

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
      }).addTo(map);

      map.on("click", (event: L.LeafletMouseEvent) => {
        const lat = Number(event.latlng.lat.toFixed(6));
        const lon = Number(event.latlng.lng.toFixed(6));
        setLatInput(String(lat));
        setLonInput(String(lon));
        setError(null);
        setGeoMessage("Selected coordinates from map. Save to apply.");
      });

      mapRef.current = map;
      return () => {
        map.remove();
        mapRef.current = null;
        markerRef.current = null;
      };
    } catch {
      // Gracefully fall back to manual / geolocation inputs if map canvas is unavailable.
      return undefined;
    }
  }, [initialLatitude, initialLongitude]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const parsed = validateFarmCoordinates(latInput, lonInput);
    if (!parsed) {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      return;
    }
    const latLng: [number, number] = [parsed.latitude, parsed.longitude];
    if (!markerRef.current) {
      markerRef.current = L.circleMarker(latLng, {
        radius: 8,
        color: "#e8d5b7",
        fillColor: "#a78b71",
        fillOpacity: 0.9,
        weight: 2,
      }).addTo(map);
    } else {
      markerRef.current.setLatLng(latLng);
    }
    map.setView(latLng, Math.max(map.getZoom(), 10));
  }, [latInput, lonInput]);

  const handleUseBrowserLocation = () => {
    setError(null);
    setGeoMessage(null);
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      setError("Browser geolocation is unavailable on this device. Enter coordinates manually.");
      return;
    }
    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = Number(position.coords.latitude.toFixed(6));
        const lon = Number(position.coords.longitude.toFixed(6));
        setLatInput(String(lat));
        setLonInput(String(lon));
        setGeoMessage("Captured your current GPS coordinates. Save to apply.");
        setIsLocating(false);
      },
      (geoError) => {
        setIsLocating(false);
        setError(
          geoError.message ||
            "Location permission was denied or unavailable. You can click the map or enter coordinates manually.",
        );
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 },
    );
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    const parsed = validateFarmCoordinates(latInput, lonInput);
    if (!parsed) {
      setError("Enter a valid latitude (-90 to 90) and longitude (-180 to 180).");
      return;
    }
    setIsSaving(true);
    try {
      const updatedProfile = await apiClient.updateMyFarmLocation(parsed);
      onSaved(updatedProfile);
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsSaving(false);
    }
  };

  const parsedPreview = validateFarmCoordinates(latInput, lonInput);

  return (
    <GlassPanel gold className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-3">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-[#a78b71]" />
          <h2 className="font-editorial text-xl text-[#f5f5f5]">Set Farm Location</h2>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={handleUseBrowserLocation}
          disabled={isLocating || isSaving}
        >
          <LocateFixed className="h-4 w-4" />
          {isLocating ? "Detecting..." : "Use My Current Location"}
        </Button>
      </div>

      <p className="text-xs text-[#a1a1aa]">
        Click on the map, use browser GPS with your permission, or enter your farm&apos;s latitude
        and longitude manually to load Open-Meteo weather telemetry.
      </p>

      {error && <AlertBanner tone="error" message={error} />}
      {geoMessage && <AlertBanner tone="info" message={geoMessage} />}

      <div
        ref={mapContainerRef}
        aria-label="Farm location selector map"
        className="h-56 w-full rounded-xl border border-white/10 bg-[#121417] overflow-hidden"
      />

      <form noValidate onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1.5 text-xs">
            <span className="text-[#c9b8a0]">Latitude (-90 to 90)</span>
            <input
              type="number"
              step="any"
              min={-90}
              max={90}
              value={latInput}
              onChange={(e) => setLatInput(e.target.value)}
              placeholder="e.g. 12.9716"
              aria-label="Latitude"
              className="w-full rounded-xl border border-white/15 bg-white/[0.03] px-3.5 py-2.5 text-sm text-[#f5f5f5] placeholder:text-[#71717a] focus:border-[#a78b71] focus:outline-none"
            />
          </label>
          <label className="block space-y-1.5 text-xs">
            <span className="text-[#c9b8a0]">Longitude (-180 to 180)</span>
            <input
              type="number"
              step="any"
              min={-180}
              max={180}
              value={lonInput}
              onChange={(e) => setLonInput(e.target.value)}
              placeholder="e.g. 77.5946"
              aria-label="Longitude"
              className="w-full rounded-xl border border-white/15 bg-white/[0.03] px-3.5 py-2.5 text-sm text-[#f5f5f5] placeholder:text-[#71717a] focus:border-[#a78b71] focus:outline-none"
            />
          </label>
        </div>

        {parsedPreview && (
          <p className="text-xs text-[#c9b8a0]">
            Selected coordinates:{" "}
            <span className="font-medium text-[#f5f5f5]">
              {parsedPreview.latitude.toFixed(4)}, {parsedPreview.longitude.toFixed(4)}
            </span>
          </p>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={isSaving}>
            <Save className="h-4 w-4" />
            {isSaving ? "Saving..." : "Save Farm Location"}
          </Button>
          {onCancel && (
            <Button type="button" variant="secondary" onClick={onCancel} disabled={isSaving}>
              Cancel
            </Button>
          )}
        </div>
      </form>
    </GlassPanel>
  );
}
