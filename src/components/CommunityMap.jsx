import { useEffect, useRef, useState } from 'react';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useCommunityLive } from '../hooks/useCommunity.js';

// MapLibre touches browser globals at module load, so it is imported inside the
// mount effect (never at module load, never during prerender). The home page
// also lazy-loads this module only when the map section is near the viewport.
const loadMaplibre = () => import('maplibre-gl').then((module) => module.default || module);

const CARTO_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';
const ROUTE_SOURCE_ID = 'opsroom-selected-flight-route';
const ROUTE_LAYER_ID = 'opsroom-selected-flight-route-line';
const EMPTY_ROUTE = { type: 'FeatureCollection', features: [] };

function cartoStyleUrl() {
  const key = String(import.meta.env.VITE_CARTO_BASEMAP_KEY || '').trim();
  return key ? `${CARTO_STYLE}?key=${encodeURIComponent(key)}` : CARTO_STYLE;
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function altitudeStr(alt) {
  if (!alt || alt <= 0) return '----';
  if (alt >= 18000) return `FL${String(Math.round(alt / 100)).padStart(3, '0')}`;
  return `${Math.round(alt)} FT`;
}

function popupHtml(flight) {
  const route = flight.origin && flight.destination ? `${flight.origin} → ${flight.destination}` : '----';
  const phase = (flight.phase || 'AIRBORNE').toUpperCase().slice(0, 12);
  const speed = flight.ground_speed_kts ? `${Math.round(flight.ground_speed_kts)} KT` : '----';
  return (
    '<div class="community-map-popup">' +
    `<b>${escapeHtml(flight.callsign || '----')}</b>` +
    `<span>${escapeHtml(route)}</span>` +
    `<span>${escapeHtml(phase)} · ${escapeHtml(altitudeStr(flight.altitude_ft))} · ${escapeHtml(speed)}</span>` +
    '</div>'
  );
}

function tooltipHtml(flight) {
  const route = flight.origin && flight.destination ? `${flight.origin} → ${flight.destination}` : '----';
  const aircraft = flight.aircraft || '----';
  const phase = (flight.phase || 'AIRBORNE').toUpperCase().slice(0, 12);
  const speed = flight.ground_speed_kts ? `${Math.round(flight.ground_speed_kts)} KT` : '----';
  return (
    '<div class="community-map-tooltip">' +
    `<b>${escapeHtml(flight.callsign || '----')}</b>` +
    `<span>${escapeHtml(route)}</span>` +
    `<span>${escapeHtml(aircraft)} · ${escapeHtml(phase)}</span>` +
    `<span>${escapeHtml(altitudeStr(flight.altitude_ft))} · ${escapeHtml(speed)}</span>` +
    '</div>'
  );
}

function routeCoordinates(flight) {
  if (!Array.isArray(flight?.route) || flight.route.length < 2) return null;
  const coordinates = [];
  for (const point of flight.route) {
    if (!Array.isArray(point) || point.length < 2) continue;
    const lat = Number(point[0]);
    const lon = Number(point[1]);
    if (Number.isFinite(lat) && Number.isFinite(lon)) coordinates.push([lon, lat]);
  }
  return coordinates.length >= 2 ? coordinates : null;
}

function routeData(flight) {
  const coordinates = routeCoordinates(flight);
  if (!coordinates) return EMPTY_ROUTE;
  return {
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: {},
      geometry: { type: 'LineString', coordinates },
    }],
  };
}

const PLANE_SVG =
  '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z"/></svg>';

function headingFor(flight) {
  const heading = Number(flight.heading);
  if (Number.isFinite(heading)) return heading;
  const track = Number(flight.track_deg);
  return Number.isFinite(track) ? track : null;
}

function updateMarkerElement(element, flight, selected) {
  element.className = selected
    ? 'community-flight-plane community-flight-plane--selected'
    : 'community-flight-plane';
  element.setAttribute('aria-label', `${flight.callsign || 'Aircraft'}${selected ? ', selected' : ''}`);
  const plane = element.querySelector('.plane-wrap');
  if (!plane) return;
  const heading = headingFor(flight);
  plane.style.transform = heading == null ? '' : `rotate(${heading}deg)`;
}

function createMarkerElement(flight, selected) {
  const element = document.createElement('button');
  element.type = 'button';
  element.innerHTML = `<span class="plane-wrap">${PLANE_SVG}</span>`;
  updateMarkerElement(element, flight, selected);
  return element;
}

function installRouteLayer(map, initialData) {
  if (map.getSource(ROUTE_SOURCE_ID)) return;
  map.addSource(ROUTE_SOURCE_ID, { type: 'geojson', data: initialData || EMPTY_ROUTE });
  map.addLayer({
    id: ROUTE_LAYER_ID,
    type: 'line',
    source: ROUTE_SOURCE_ID,
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: {
      'line-color': '#4dc3ff',
      'line-width': 2,
      'line-opacity': 0.85,
      'line-dasharray': [2.5, 4.5],
    },
  });
}

/**
 * Live community map. CARTO supplies the Dark Matter vector style while
 * MapLibre renders it and owns the live aircraft overlays. Marker positions
 * are reconciled in place on each feed poll; only the selected flight's route
 * is drawn so a busy network remains readable.
 */
export default function CommunityMap({ sampleFlights = null }) {
  const { flights, loading } = useCommunityLive();
  const usingSample = !loading && flights.length === 0 && Array.isArray(sampleFlights) && sampleFlights.length > 0;
  const shownFlights = usingSample ? sampleFlights : flights;
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const maplibreRef = useRef(null);
  const markersRef = useRef({});
  const fittedRef = useRef(false);
  const selectedIdRef = useRef(null);
  const routeDataRef = useRef(EMPTY_ROUTE);
  const [selectedId, setSelectedId] = useState(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState('');

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  // Hit testing. Markers sit at their true position, so planes that are close
  // on screen have overlapping buttons. One test on the map picks the nearest
  // plane; a click on the same spot again cycles through the planes under the
  // pointer, so every one of them can be selected.
  const hitTest = (map, point) => {
    const coarse =
      typeof window !== 'undefined' &&
      (window.innerWidth <= 640 || window.matchMedia('(pointer: coarse)').matches);
    const radius = coarse ? 28 : 20;
    const hits = [];
    for (const [id, entry] of Object.entries(markersRef.current)) {
      const p = map.project(entry.marker.getLngLat());
      const distance = Math.hypot(p.x - point.x, p.y - point.y);
      if (distance <= radius) hits.push({ id, distance });
    }
    hits.sort((a, b) => a.distance - b.distance || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    return hits;
  };

  const selectById = (id) => {
    selectedIdRef.current = id;
    setSelectedId(id);
  };

  const selectAt = (map, point) => {
    const hits = hitTest(map, point);
    if (hits.length === 0) {
      selectById(null);
      return;
    }
    const current = selectedIdRef.current;
    const index = hits.findIndex((hit) => hit.id === current);
    const next = index >= 0 && hits.length > 1 ? hits[(index + 1) % hits.length] : hits[0];
    selectById(next.id);
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined;
    let disposed = false;
    let map = null;
    let styleLoaded = false;

    if (typeof window === 'undefined') return undefined;
    loadMaplibre()
      .then((maplibregl) => {
        if (disposed || !containerRef.current || mapRef.current || !maplibregl) return;
        if (typeof maplibregl.supported === 'function' && !maplibregl.supported()) {
          setMapError('This browser cannot start the vector map because WebGL is unavailable.');
          return;
        }

        map = new maplibregl.Map({
          container: containerRef.current,
          style: cartoStyleUrl(),
          center: [8, 45],
          zoom: 3,
          minZoom: 2,
          maxZoom: 12,
          attributionControl: false,
          renderWorldCopies: true,
        });
        map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');
        // CARTO's TileJSON supplies both required CARTO and OpenStreetMap
        // credits. Let MapLibre render that source attribution once.
        map.addControl(new maplibregl.AttributionControl({ compact: false }), 'bottom-right');
        map.on('load', () => {
          if (disposed) return;
          styleLoaded = true;
          setMapError('');
          installRouteLayer(map, routeDataRef.current);
          setMapReady(true);
        });
        map.on('click', (event) => selectAt(map, event.point));
        map.on('error', () => {
          if (!styleLoaded) {
            setMapError('The vector basemap could not be loaded. Refresh the page or try again shortly.');
          }
        });
        maplibreRef.current = maplibregl;
        mapRef.current = map;
      })
      .catch((error) => {
        if (!disposed) setMapError(error?.message || 'The vector map could not be started.');
      });

    return () => {
      disposed = true;
      setMapReady(false);
      if (map) {
        try { map.remove(); } catch { /* noop */ }
      }
      mapRef.current = null;
      maplibreRef.current = null;
      markersRef.current = {};
      fittedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const maplibregl = maplibreRef.current;
    if (!map || !maplibregl || !mapReady) return;
    const live = new Set();

    for (const flight of shownFlights) {
      const lat = Number(flight.latitude);
      const lon = Number(flight.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      const id = String(flight.discord_id);
      const selected = id === selectedId;
      live.add(id);

      const existing = markersRef.current[id];
      if (existing) {
        existing.marker.setLngLat([lon, lat]);
        existing.popup.setHTML(popupHtml(flight));
        existing.tooltip.setHTML(tooltipHtml(flight));
        updateMarkerElement(existing.element, flight, selected);
      } else {
        const element = createMarkerElement(flight, selected);
        const popup = new maplibregl.Popup({ offset: 18, closeButton: true }).setHTML(popupHtml(flight));
        const tooltip = new maplibregl.Popup({
          offset: 18,
          closeButton: false,
          closeOnClick: false,
          className: 'community-map-tooltip-shell',
        }).setHTML(tooltipHtml(flight));
        const marker = new maplibregl.Marker({ element, anchor: 'center' })
          .setLngLat([lon, lat])
          .addTo(map);

        element.addEventListener('click', (event) => {
          event.stopPropagation();
          // Keyboard activation (Enter or Space) has no pointer coordinates.
          if (event.detail === 0 || (event.clientX === 0 && event.clientY === 0)) {
            selectById(id);
            return;
          }
          const rect = map.getContainer().getBoundingClientRect();
          selectAt(map, { x: event.clientX - rect.left, y: event.clientY - rect.top });
        });
        element.addEventListener('mouseenter', () => {
          if (!popup.isOpen()) tooltip.setLngLat(marker.getLngLat()).addTo(map);
        });
        element.addEventListener('mouseleave', () => tooltip.remove());
        popup.on('open', () => tooltip.remove());
        markersRef.current[id] = { marker, popup, tooltip, element };
      }
    }

    for (const id of Object.keys(markersRef.current)) {
      if (live.has(id)) continue;
      markersRef.current[id].tooltip.remove();
      markersRef.current[id].popup.remove();
      markersRef.current[id].marker.remove();
      delete markersRef.current[id];
      if (id === selectedIdRef.current) setSelectedId(null);
    }

    // Only the selected flight keeps an open popup. A click on overlapping
    // planes moves it to the plane that was picked.
    for (const [id, entry] of Object.entries(markersRef.current)) {
      if (id !== selectedId) entry.popup.remove();
    }
    const selectedEntry = selectedId ? markersRef.current[selectedId] : null;
    if (selectedEntry) {
      selectedEntry.tooltip.remove();
      selectedEntry.popup.setLngLat(selectedEntry.marker.getLngLat());
      if (!selectedEntry.popup.isOpen()) selectedEntry.popup.addTo(map);
    }

    const selectedFlight = shownFlights.find((flight) => String(flight.discord_id) === selectedId);
    routeDataRef.current = selectedFlight ? routeData(selectedFlight) : EMPTY_ROUTE;
    const source = map.getSource(ROUTE_SOURCE_ID);
    if (source) source.setData(routeDataRef.current);

    if (!fittedRef.current && live.size > 0) {
      const bounds = new maplibregl.LngLatBounds();
      for (const entry of Object.values(markersRef.current)) bounds.extend(entry.marker.getLngLat());
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, { padding: 70, maxZoom: 8, duration: 700 });
        fittedRef.current = true;
      }
    }
  }, [shownFlights, selectedId, mapReady]);

  return (
    <div className="community-live community-map-panel">
      <div className="fids-topbar">
        <div className="fids-eyebrow">
          <span className="tag-dot" /> OPS ROOM / LIVE NETWORK
        </div>
        <div className="fids-clock">
          <span className="clock-label">
            {usingSample ? 'RECORDED SAMPLE · 30 DEC 2026' : loading ? 'LOADING' : `${shownFlights.length} AIRBORNE`}
          </span>
        </div>
      </div>
      <div className="community-map-stage">
        <div ref={containerRef} className="community-map" aria-label="Live community flights map" />
        {mapError ? (
          <div className="community-map-error" role="status">
            <b>LIVE MAP UNAVAILABLE</b>
            <span>{mapError}</span>
          </div>
        ) : null}
      </div>
      <div className="fids-footer">
        <span><span className="tag-dot" /> {usingSample ? 'RECORDED APP SAMPLE' : 'OPT-IN COMMUNITY FEED'}</span>
        <span className="muted">{usingSample ? '30 DEC 2026' : 'SOURCE · OPS ROOM'}</span>
      </div>
    </div>
  );
}
