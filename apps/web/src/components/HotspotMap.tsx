import L from "leaflet";
import { useEffect, useRef } from "react";

import type { SpatialHotspotClusterItem } from "../api/types";

function parseGridCellCenter(cellId: string): [number, number] | null {
  const match = /^cell_([-+]?\d+(?:\.\d+)?)_([-+]?\d+(?:\.\d+)?)$/.exec(cellId);
  if (!match) return null;
  const lat = Number.parseFloat(match[1]);
  const lon = Number.parseFloat(match[2]);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  return [lat, lon];
}

export function HotspotMap({ hotspots }: { hotspots: SpatialHotspotClusterItem[] }) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const map = L.map(el, {
      center: [14.5, 75.8],
      zoom: 6,
      scrollWheelZoom: false,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 12,
    }).addTo(map);

    const bounds: [number, number][] = [];
    for (const cluster of hotspots) {
      const center = parseGridCellCenter(cluster.grid_cell_id);
      if (!center) continue;
      bounds.push(center);
      const half = cluster.grid_resolution_degrees / 2;
      L.rectangle(
        [
          [center[0] - half, center[1] - half],
          [center[0] + half, center[1] + half],
        ],
        {
          color: "#e8d5b7",
          weight: 1.5,
          fillColor: "#a78b71",
          fillOpacity: 0.35,
        },
      )
        .bindPopup(
          `${cluster.region_district ?? "Regional cell"} — ${cluster.report_count} reported submissions (${cluster.distinct_farmer_count} farmers)`,
        )
        .addTo(map);
    }

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 9 });
    }

    return () => {
      map.remove();
    };
  }, [hotspots]);

  return (
    <div
      ref={containerRef}
      className="kn-dark-map h-[26rem] w-full rounded-2xl border border-white/12 overflow-hidden z-0 bg-[#111111]"
      aria-label="Regional disease activity map"
    />
  );
}
