import React, { useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { CircleMarker, MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const COLOR_BY_STATUS = {
  resolved: "#13834B",
  closed: "#13834B",
  citizen_confirmation: "#0f766e",
  escalated: "#e11d48",
  reopened: "#ea580c",
  in_progress: "#E98B32",
  verified: "#4f46e5",
  assigned: "#7c3aed",
  under_review: "#475569",
  submitted: "#173B60",
  rejected: "#64748b",
};

function createPinIcon(color = "#173B60") {
  return L.divIcon({
    className: "custom-civic-pin",
    html: `<div style="width:18px;height:18px;border-radius:9999px;background:${color};border:3px solid #ffffff;box-shadow:0 2px 6px rgba(15,23,42,0.45);"></div>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });
}

function createClusterIcon(count) {
  const size = count > 20 ? 38 : count > 5 ? 32 : 28;
  return L.divIcon({
    className: "custom-civic-cluster",
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:#173B60;color:#ffffff;font-weight:700;font-size:12px;display:flex;align-items:center;justify-content:center;border:3px solid #E98B32;box-shadow:0 3px 8px rgba(15,23,42,0.4);">${count}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function ClickSelector({ onSelect }) {
  useMapEvents({
    click(e) {
      onSelect(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    },
  });
  return null;
}

function RecenterMap({ center }) {
  const map = useMap();
  useEffect(() => {
    if (center) {
      map.setView(center, map.getZoom(), { animate: true });
    }
  }, [center, map]);
  return null;
}

export function LocationPickerMap({ latitude, longitude, onSelect }) {
  const hasCoords =
    latitude !== "" &&
    longitude !== "" &&
    latitude !== null &&
    longitude !== null &&
    !Number.isNaN(Number(latitude)) &&
    !Number.isNaN(Number(longitude));

  const center = useMemo(
    () => (hasCoords ? [Number(latitude), Number(longitude)] : [19.3839, 72.8311]),
    [hasCoords, latitude, longitude]
  );

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700">
      <MapContainer center={center} zoom={12} style={{ height: "240px", width: "100%" }}>
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <RecenterMap center={hasCoords ? center : null} />
        <ClickSelector onSelect={onSelect} />
        {hasCoords && (
          <Marker position={center} icon={createPinIcon("#173B60")}>
            <Popup>
              Selected Grievance Location
              <br />
              {Number(latitude).toFixed(5)}, {Number(longitude).toFixed(5)}
            </Popup>
          </Marker>
        )}
      </MapContainer>
    </div>
  );
}

export function ComplaintsGeoMap({ complaints = [], height = "320px", mode = "clusters" }) {
  const geotagged = useMemo(
    () => complaints.filter((c) => typeof c.latitude === "number" && typeof c.longitude === "number"),
    [complaints]
  );

  const clusters = useMemo(() => {
    if (geotagged.length <= 1) {
      return geotagged.map((c) => ({ lat: c.latitude, lng: c.longitude, items: [c] }));
    }
    const buckets = {};
    geotagged.forEach((c) => {
      // ~2.5 km grid clustering bucket for clean grouping when markers overlap
      const key = `${Math.round(c.latitude * 40)}_${Math.round(c.longitude * 40)}`;
      if (!buckets[key]) {
        buckets[key] = { latSum: 0, lngSum: 0, items: [] };
      }
      buckets[key].latSum += c.latitude;
      buckets[key].lngSum += c.longitude;
      buckets[key].items.push(c);
    });
    return Object.values(buckets).map((b) => ({
      lat: b.latSum / b.items.length,
      lng: b.lngSum / b.items.length,
      items: b.items,
    }));
  }, [geotagged]);

  const center =
    geotagged.length > 0 ? [geotagged[0].latitude, geotagged[0].longitude] : [19.15, 73.1];

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700">
      <MapContainer center={center} zoom={geotagged.length === 1 ? 14 : 8} style={{ height, width: "100%" }}>
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {mode === "heatmap"
          ? clusters.map((cl, idx) => {
              const count = cl.items.length;
              const color = count >= 3 ? "#dc2626" : count === 2 ? "#E98B32" : "#173B60";
              return (
                <CircleMarker
                  key={idx}
                  center={[cl.lat, cl.lng]}
                  radius={12 + Math.min(20, count * 6)}
                  pathOptions={{
                    color,
                    fillColor: color,
                    fillOpacity: 0.42,
                    weight: 1.5,
                  }}
                >
                  <Popup>
                    <div className="space-y-1 text-xs">
                      <div className="font-bold text-[#173B60]">{count} Grievance(s) in Zone</div>
                      {cl.items.slice(0, 4).map((c, cIdx) => (
                        <div key={c.id ?? c.tracking_code ?? cIdx}>
                          <Link to={`/complaints/${c.tracking_code}`} className="font-mono text-blue-700 underline">
                            {c.tracking_code}
                          </Link>{" "}
                          — {c.category}
                        </div>
                      ))}
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })
          : clusters.map((cl, idx) =>
              cl.items.length === 1 ? (
                <Marker
                  key={cl.items[0].id ?? cl.items[0].tracking_code ?? `pin-${idx}`}
                  position={[cl.items[0].latitude, cl.items[0].longitude]}
                  icon={createPinIcon(COLOR_BY_STATUS[cl.items[0].status] || "#173B60")}
                >
                  <Popup>
                    <div className="space-y-1 text-xs">
                      <div className="font-mono font-bold text-blue-700">{cl.items[0].tracking_code}</div>
                      <div className="font-semibold text-slate-900">{cl.items[0].title}</div>
                      <div className="text-slate-600">
                        {cl.items[0].category} • <span className="uppercase">{cl.items[0].status}</span>
                      </div>
                      <Link
                        to={`/complaints/${cl.items[0].tracking_code}`}
                        className="inline-block font-semibold text-blue-700 underline"
                      >
                        Inspect Dossier →
                      </Link>
                    </div>
                  </Popup>
                </Marker>
              ) : (
                <Marker key={`cl-${idx}`} position={[cl.lat, cl.lng]} icon={createClusterIcon(cl.items.length)}>
                  <Popup>
                    <div className="space-y-1.5 text-xs">
                      <div className="font-bold text-[#173B60]">
                        {cl.items.length} Nearby Grievances
                      </div>
                      {cl.items.slice(0, 5).map((c, cIdx) => (
                        <div key={c.id ?? c.tracking_code ?? cIdx} className="border-t border-slate-100 pt-1">
                          <Link to={`/complaints/${c.tracking_code}`} className="font-mono font-bold text-blue-700 underline">
                            {c.tracking_code}
                          </Link>
                          <div className="line-clamp-1">{c.title}</div>
                        </div>
                      ))}
                    </div>
                  </Popup>
                </Marker>
              )
            )}
      </MapContainer>
    </div>
  );
}
