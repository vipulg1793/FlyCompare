(function () {
  document.addEventListener("DOMContentLoaded", function () {
    const mapContainer = document.getElementById("tracking-map");
    if (!mapContainer || typeof L === "undefined") return;

    const dataEl = document.getElementById("tracking-json-data");
    if (!dataEl) return;

    let flight = JSON.parse(dataEl.textContent);
    const hasAircraftCoords = flight.latitude !== null && flight.longitude !== null;
    const centerLat = hasAircraftCoords ? flight.latitude : (flight.origin_lat || 25.2532);
    const centerLon = hasAircraftCoords ? flight.longitude : (flight.origin_lon || 55.3657);

    const map = L.map("tracking-map").setView([centerLat, centerLon], hasAircraftCoords ? 6 : 4);
    const primaryTiles = L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {
      maxZoom: 19,
      subdomains: "abcd",
      attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
    });

    let switchedToFallback = false;
    primaryTiles.on("tileerror", function () {
      if (switchedToFallback) return;
      switchedToFallback = true;
      map.removeLayer(primaryTiles);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", {
        maxZoom: 18,
        attribution: "Tiles &copy; Esri",
      }).addTo(map);
    });
    primaryTiles.addTo(map);

    function createPlaneIcon(heading) {
      const rot = typeof heading === "number" ? heading : 0;
      return L.divIcon({
        className: "fc-plane-marker",
        html:
          '<div style="transform: rotate(' + rot + 'deg); font-size: 24px; line-height: 24px; text-shadow: 0 2px 6px rgba(0,0,0,0.4);">✈️</div>',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
    }

    let planeMarker = null;
    let flownLine = null;
    let remainingLine = null;
    const points = [];

    if (flight.origin_lat && flight.origin_lon) {
      const originPt = [flight.origin_lat, flight.origin_lon];
      points.push(originPt);
      L.circleMarker(originPt, { radius: 7, color: "#0770E3", fillColor: "#0770E3", fillOpacity: 0.9 })
        .addTo(map)
        .bindPopup("<strong>Departure: " + flight.origin_code + "</strong><br>" + (flight.origin_name || ""));
    }

    if (flight.destination_lat && flight.destination_lon) {
      const destPt = [flight.destination_lat, flight.destination_lon];
      points.push(destPt);
      L.circleMarker(destPt, { radius: 7, color: "#00A698", fillColor: "#00A698", fillOpacity: 0.9 })
        .addTo(map)
        .bindPopup("<strong>Arrival: " + flight.destination_code + "</strong><br>" + (flight.destination_name || ""));
    }

    function drawFlightState(f) {
      if (flownLine) map.removeLayer(flownLine);
      if (remainingLine) map.removeLayer(remainingLine);

      const hasOrigin = f.origin_lat && f.origin_lon;
      const hasDest = f.destination_lat && f.destination_lon;
      const hasPos = f.latitude !== null && f.longitude !== null;

      if (hasOrigin && hasPos) {
        flownLine = L.polyline([[f.origin_lat, f.origin_lon], [f.latitude, f.longitude]], {
          color: "#0770E3",
          weight: 3,
        }).addTo(map);
      }
      if (hasPos && hasDest) {
        remainingLine = L.polyline([[f.latitude, f.longitude], [f.destination_lat, f.destination_lon]], {
          color: "#00A698",
          weight: 3,
          dashArray: "8, 8",
        }).addTo(map);
      } else if (hasOrigin && hasDest) {
        remainingLine = L.polyline([[f.origin_lat, f.origin_lon], [f.destination_lat, f.destination_lon]], {
          color: "#0770E3",
          weight: 3,
          dashArray: "6, 6",
        }).addTo(map);
      }

      if (hasPos) {
        const pos = [f.latitude, f.longitude];
        const popupHtml =
          "<strong>" + f.airline_name + " (" + f.flight_number + ")</strong><br>" +
          "Status: " + f.status + "<br>" +
          "Altitude: " + (f.altitude_m !== null ? f.altitude_m + " m" : "N/A") + "<br>" +
          "Speed: " + (f.velocity_kmh !== null ? f.velocity_kmh + " km/h" : "N/A");

        if (planeMarker) {
          planeMarker.setLatLng(pos);
          planeMarker.setIcon(createPlaneIcon(f.heading));
          planeMarker.setPopupContent(popupHtml);
        } else {
          planeMarker = L.marker(pos, { icon: createPlaneIcon(f.heading) })
            .addTo(map)
            .bindPopup(popupHtml);
        }
      }
    }

    drawFlightState(flight);
    if (hasAircraftCoords) points.push([flight.latitude, flight.longitude]);
    if (points.length >= 2) {
      map.fitBounds(points, { padding: [45, 45] });
    }

    // Live polling toggle
    const autoRefreshToggle = document.getElementById("auto-refresh-toggle");
    let pollTimer = null;

    function refreshLiveTelemetry() {
      fetch("/tracking/api/live/?flight=" + encodeURIComponent(flight.flight_number))
        .then(function (r) {
          return r.ok ? r.json() : null;
        })
        .then(function (payload) {
          if (!payload || !payload.flight) return;
          flight = payload.flight;
          drawFlightState(flight);

          const latEl = document.getElementById("metric-lat");
          const lonEl = document.getElementById("metric-lon");
          const altEl = document.getElementById("metric-alt");
          const spdEl = document.getElementById("metric-speed");
          if (latEl) latEl.textContent = flight.latitude !== null ? flight.latitude : "N/A";
          if (lonEl) lonEl.textContent = flight.longitude !== null ? flight.longitude : "N/A";
          if (altEl) altEl.textContent = flight.altitude_m !== null ? flight.altitude_m + " m" : "N/A";
          if (spdEl) spdEl.textContent = flight.velocity_kmh !== null ? flight.velocity_kmh + " km/h" : "N/A";
        })
        .catch(function () {});
    }

    if (autoRefreshToggle) {
      autoRefreshToggle.addEventListener("change", function () {
        if (autoRefreshToggle.checked) {
          refreshLiveTelemetry();
          pollTimer = setInterval(refreshLiveTelemetry, 5000);
        } else if (pollTimer) {
          clearInterval(pollTimer);
          pollTimer = null;
        }
      });
      if (autoRefreshToggle.checked) {
        pollTimer = setInterval(refreshLiveTelemetry, 5000);
      }
    }
  });
})();
