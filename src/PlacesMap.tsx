import { useEffect, useMemo, useRef } from 'react';
import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Popup,
  useMap
} from 'react-leaflet';
import L from 'leaflet';

type Place = {
  id: string;
  name: string;
  address: string;
  lat: number;
  lon: number;
  category?: string;
  maps_url?: string;
};

type Props = {
  places: Place[];
};

function MapAutoFit({ places }: Props) {
  const map = useMap();
  const lastFitted = useRef('');

  const validPlaces = useMemo(
    () =>
      places.filter(
        place =>
          Number.isFinite(place.lat) &&
          Number.isFinite(place.lon) &&
          place.lat >= -90 &&
          place.lat <= 90 &&
          place.lon >= -180 &&
          place.lon <= 180
      ),
    [places]
  );

  const signature = validPlaces
    .map(place => `${place.lat},${place.lon}`)
    .sort()
    .join('|');

  useEffect(() => {
    if (!validPlaces.length || !signature) return;

    // Do not reset the map if these same results were already fitted.
    if (lastFitted.current === signature) return;

    lastFitted.current = signature;

    if (validPlaces.length === 1) {
      map.setView(
        [validPlaces[0].lat, validPlaces[0].lon],
        14,
        { animate: false }
      );
      return;
    }

    const bounds = L.latLngBounds(
      validPlaces.map(place => L.latLng(place.lat, place.lon))
    );

    map.fitBounds(bounds, {
      padding: [35, 35],
      maxZoom: 15,
      animate: false
    });
  }, [signature, validPlaces, map]);

  return null;
}

export default function PlacesMap({ places }: Props) {
  const validPlaces = useMemo(
    () =>
      places.filter(
        place =>
          Number.isFinite(place.lat) &&
          Number.isFinite(place.lon) &&
          place.lat >= -90 &&
          place.lat <= 90 &&
          place.lon >= -180 &&
          place.lon <= 180
      ),
    [places]
  );

  const first = validPlaces[0];

  const center: [number, number] = first
    ? [first.lat, first.lon]
    : [20, 0];

  return (
    <div className="mt-5 overflow-hidden rounded-2xl border border-[#e8e5dc]">
      <MapContainer
        center={center}
        zoom={first ? 13 : 2}
        scrollWheelZoom={true}
        preferCanvas={true}
        zoomAnimation={false}
        fadeAnimation={false}
        markerZoomAnimation={false}
        style={{
          height: '380px',
          width: '100%',
          background: '#e8eee8'
        }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
          keepBuffer={2}
        />

        <MapAutoFit places={validPlaces} />

        {validPlaces.map(place => (
          <CircleMarker
            key={place.id || `${place.lat}-${place.lon}`}
            center={[place.lat, place.lon]}
            radius={8}
            pathOptions={{
              color: '#526b57',
              fillColor: '#82977d',
              fillOpacity: 0.9,
              weight: 2
            }}
          >
            <Popup>
              <div style={{ minWidth: '170px' }}>
                <strong>{place.name}</strong>

                {place.category && (
                  <p style={{ fontSize: '12px', marginTop: '4px' }}>
                    {place.category}
                  </p>
                )}

                <p style={{ fontSize: '12px', marginTop: '5px' }}>
                  {place.address}
                </p>

                {place.maps_url && (
                  <a
                    href={place.maps_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    View on OpenStreetMap
                  </a>
                )}
              </div>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
