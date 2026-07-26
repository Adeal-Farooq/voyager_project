import React, { useEffect, useMemo, useState, useCallback, useRef } from 'react'
import { MapContainer, TileLayer, Marker, Popup, Polyline, CircleMarker, useMap } from 'react-leaflet'
import L from 'leaflet'
import type { PlaceResult, MapRouteGeometry, NewsItem, RouteV2Segment } from '../types'
import { getModeColor, getModeLabel } from '../utils/helpers'

interface MapViewProps {
  center: [number, number]
  onCenterChange?: (center: [number, number]) => void
  selectedPlace: PlaceResult | null
  userLocation: [number, number] | null
  sourceLocation: [number, number] | null
  destLocation: [number, number] | null
  mapRef?: React.MutableRefObject<any>
  allMarkers: PlaceResult[]
  onMarkerClick?: (place: PlaceResult) => void
  routeGeometry?: MapRouteGeometry[]
  onMapClick?: (latlng: [number, number]) => void
  newsItems?: NewsItem[]
  liveTrackingPos?: [number, number] | null
  trackingActive?: boolean
  routeSegments?: RouteV2Segment[]
  onSegmentClick?: (segment: RouteV2Segment) => void
  highlightedSegment?: RouteV2Segment | null
}

function createColoredPin(color: string, icon: string, size: number = 28, glow: boolean = false) {
  const glowStyle = glow ? `filter:drop-shadow(0 0 8px ${color}) brightness(1.3)` : ''
  return L.divIcon({
    className: '',
    html: `<span class="material-symbols-outlined" style="font-size:${size}px;color:${color};${glowStyle}">${icon}</span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size],
    popupAnchor: [0, -size],
  })
}

function MapController({ center, mapRef, onMapClick, flyToCenter }: {
  center: [number, number]
  mapRef?: React.MutableRefObject<any>
  onMapClick?: (latlng: [number, number]) => void
  flyToCenter?: [number, number] | null
}) {
  const map = useMap()
  useEffect(() => {
    if (mapRef) mapRef.current = map
  }, [map, mapRef])

  useEffect(() => {
    if (!onMapClick) return
    const handler = (e: L.LeafletMouseEvent) => onMapClick([e.latlng.lat, e.latlng.lng])
    map.on('click', handler)
    return () => { map.off('click', handler) }
  }, [map, onMapClick])

  useEffect(() => {
    if (!flyToCenter) return
    map.flyTo(flyToCenter, map.getZoom(), { duration: 0.5 })
  }, [map, flyToCenter])

  return null
}

function getPlaceMaterialIcon(placeType: string): string {
  const icons: Record<string, string> = {
    mall: 'local_mall', hospital: 'local_hospital', airport: 'flight',
    railway_station: 'train', bus_stand: 'directions_bus', park: 'park',
    it_hub: 'business_center', metro_station: 'subway', bus_stop: 'directions_bus',
    atm: 'account_balance', bank: 'account_balance', restaurant: 'restaurant',
    hotel: 'hotel', lodge: 'lodging', temple: 'temple_hindu', mosque: 'mosque',
    church: 'church', school: 'school', petrol_pump: 'local_gas_station',
    charging_station: 'ev_station', police_station: 'local_police', cafe: 'local_cafe',
    clinic: 'local_hospital', pharmacy: 'local_pharmacy', supermarket: 'local_grocery_store',
    gym: 'fitness_center', library: 'local_library', cinema: 'theater_comedy',
    post_office: 'mark_as_unread', place: 'location_on',
  }
  return icons[placeType] || 'location_on'
}

const MapView = React.memo(function MapView({
  center, selectedPlace, userLocation, sourceLocation,
  destLocation, mapRef, allMarkers, onMarkerClick,
  routeGeometry, onMapClick, newsItems,
  liveTrackingPos, trackingActive,
  routeSegments, onSegmentClick, highlightedSegment,
}: MapViewProps) {
  const [flyToCenter, setFlyToCenter] = useState<[number, number] | null>(null)

  const userIcon = useMemo(() => createColoredPin('var(--primary)', 'my_location', 32, true), [])
  const sourceIcon = useMemo(() => createColoredPin('var(--secondary)', 'trip_origin', 28), [])
  const destIcon = useMemo(() => createColoredPin('var(--error)', 'location_on', 28), [])

  const handleSegmentClick = useCallback((seg: RouteV2Segment) => {
    if (seg.polyline && seg.polyline.length > 0) {
      const midIdx = Math.floor(seg.polyline.length / 2)
      const pt = seg.polyline[midIdx]
      setFlyToCenter([pt[0], pt[1]])
    } else {
      const lat = (seg.from_lat + seg.to_lat) / 2
      const lng = (seg.from_lng + seg.to_lng) / 2
      setFlyToCenter([lat, lng])
    }
    onSegmentClick?.(seg)
  }, [onSegmentClick])

  // Get unique segment stops for interactive popups
  const segmentStops = useMemo(() => {
    if (!routeSegments) return []
    const stops: { name: string; lat: number; lng: number; routes: string[]; types: string[] }[] = []
    const seen = new Set<string>()
    routeSegments.forEach(seg => {
      const key = `${seg.from_lat.toFixed(4)},${seg.from_lng.toFixed(4)}`
      if (!seen.has(key) && seg.from_name) {
        seen.add(key)
        stops.push({
          name: seg.from_name,
          lat: seg.from_lat,
          lng: seg.from_lng,
          routes: seg.route_number ? [seg.route_number] : [],
          types: [seg.type],
        })
      }
      const key2 = `${seg.to_lat.toFixed(4)},${seg.to_lng.toFixed(4)}`
      if (!seen.has(key2) && seg.to_name) {
        seen.add(key2)
        stops.push({
          name: seg.to_name,
          lat: seg.to_lat,
          lng: seg.to_lng,
          routes: seg.route_number ? [seg.route_number] : [],
          types: [seg.type],
        })
      }
    })
    return stops
  }, [routeSegments])

  return (
    <MapContainer
      center={center}
      zoom={13}
      style={{ width: '100%', height: '100%' }}
      zoomControl={true}
    >
      <MapController center={center} mapRef={mapRef} onMapClick={onMapClick} flyToCenter={flyToCenter} />

      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />

      {/* V1 Route geometry from SegmentPanel */}
      {routeGeometry?.map((geo, i) => {
        if (!geo.coordinates || geo.coordinates.length < 2) return null
        if (geo.type === 'stop') {
          return (
            <CircleMarker
              key={`geo-stop-${i}`}
              center={geo.coordinates[0]}
              radius={5}
              pathOptions={{ color: geo.color, fillColor: geo.color, fillOpacity: 0.6, weight: 2 }}
            >
              {geo.label && <Popup><span style={{ fontSize: 10 }}>{geo.label}</span></Popup>}
            </CircleMarker>
          )
        }
        return (
          <Polyline
            key={`geo-${i}`}
            positions={geo.coordinates}
            pathOptions={{
              color: geo.color,
              weight: geo.weight || 4,
              opacity: geo.type === 'hover' ? 1 : 0.8,
              dashArray: geo.type === 'hover' ? undefined : undefined,
              lineCap: 'round',
              lineJoin: 'round',
            }}
          >
            {geo.label && <Popup><span style={{ fontSize: 10 }}>{geo.label}</span></Popup>}
          </Polyline>
        )
      })}

      {/* V2 Route segments - mode-colored with proper geometry */}
      {routeSegments?.map((seg, i) => {
        const poly = seg.polyline
        if (!poly || poly.length < 2) return null
        const isWalk = seg.type === 'walk' || seg.type === 'transfer_walk' || seg.type === 'dest_walk'
        const color = getModeColor(seg.type)
        const isHighlighted = highlightedSegment !== null && seg === highlightedSegment

        return (
          <Polyline
            key={`v2seg-${i}`}
            positions={poly.map(p => [p[0], p[1]] as [number, number])}
            pathOptions={{
              color,
              weight: isHighlighted ? 8 : isWalk ? 4 : 6,
              opacity: isHighlighted ? 1 : 0.85,
              dashArray: isWalk ? '10, 8' : undefined,
              lineCap: 'round',
              lineJoin: 'round',
            }}
            eventHandlers={{
              click: () => handleSegmentClick(seg),
              mouseover: (e) => {
                if (!isHighlighted) {
                  e.target.setStyle({ weight: (isWalk ? 4 : 6) + 2, opacity: 1 })
                }
              },
              mouseout: (e) => {
                if (!isHighlighted) {
                  e.target.setStyle({ weight: isWalk ? 4 : 6, opacity: 0.85 })
                }
              },
            }}
          />
        )
      })}

      {/* Interactive segment stop markers */}
      {segmentStops.map((stop, i) => (
        <CircleMarker
          key={`stop-${i}`}
          center={[stop.lat, stop.lng]}
          radius={6}
          pathOptions={{
            color: '#7c3aed',
            fillColor: '#7c3aed33',
            fillOpacity: 0.6,
            weight: 2,
          }}
          eventHandlers={{
            click: () => setFlyToCenter([stop.lat, stop.lng]),
          }}
        >
          <Popup>
            <div style={{ fontFamily: 'inherit', fontSize: 11, minWidth: 140 }}>
              <strong>{stop.name}</strong><br />
              <span style={{ fontSize: 10, color: '#64748b' }}>
                {stop.types.join(', ')}
                {stop.routes.length > 0 && ` · Route ${stop.routes[0]}`}
              </span>
              <br />
              <span style={{ fontSize: 9, color: '#94a3b8' }}>
                {stop.lat.toFixed(4)}, {stop.lng.toFixed(4)}
              </span>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {userLocation && !trackingActive && (
        <Marker position={userLocation} icon={userIcon}>
          <Popup>
            <div style={{ fontFamily: 'var(--font)' }}>
              <strong>Your Location</strong><br />
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                {userLocation[0].toFixed(4)}, {userLocation[1].toFixed(4)}
              </span>
            </div>
          </Popup>
        </Marker>
      )}

      {liveTrackingPos && (
        <Marker position={liveTrackingPos} icon={createColoredPin('var(--secondary)', 'radio_button_checked', 36, true)}>
          <Popup>
            <div style={{ fontFamily: 'var(--font)' }}>
              <strong>Live Position</strong><br />
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                {liveTrackingPos[0].toFixed(4)}, {liveTrackingPos[1].toFixed(4)}
              </span><br />
              <span style={{ fontSize: 11, color: 'var(--secondary)' }}>Tracking active</span>
            </div>
          </Popup>
        </Marker>
      )}

      {sourceLocation && (
        <Marker position={sourceLocation} icon={sourceIcon}>
          <Popup>Source</Popup>
        </Marker>
      )}

      {destLocation && (
        <Marker position={destLocation} icon={destIcon}>
          <Popup>Destination</Popup>
        </Marker>
      )}

      {allMarkers.map((place, i) => {
        const score = place.reliability_score || 0.5
        const isGood = score > 0.7
        const iconName = getPlaceMaterialIcon(place.place_type)
        const isSelected = selectedPlace &&
          Math.abs(place.lat - selectedPlace.lat) < 0.001 &&
          Math.abs(place.lng - selectedPlace.lng) < 0.001

        const icon = L.divIcon({
          className: '',
          html: `<div style="display:flex;align-items:center;gap:2px;font-size:${isSelected ? 34 : 24}px;filter:drop-shadow(0 2px 4px rgba(0,0,0,0.3))">
            <span class="material-symbols-outlined" style="font-size:${isSelected ? 14 : 10}px;color:${isGood ? 'var(--secondary)' : 'var(--error)'}">${isGood ? 'check_circle' : 'cancel'}</span>
            <span class="material-symbols-outlined" style="font-size:${isSelected ? 22 : 16}px">${iconName}</span>
          </div>`,
          iconSize: [isSelected ? 34 : 24, isSelected ? 34 : 24],
          iconAnchor: [isSelected ? 17 : 12, isSelected ? 34 : 24],
          popupAnchor: [0, isSelected ? -34 : -24],
        })

        return (
          <Marker
            key={`marker-${i}`}
            position={[place.lat, place.lng]}
            icon={icon}
            eventHandlers={{
              click: () => onMarkerClick?.(place),
            }}
          >
            <Popup>
              <div style={{ fontFamily: 'var(--font)', minWidth: 180 }}>
                <strong>{place.name}</strong><br />
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{place.address}</span>
                <div style={{ marginTop: 6, fontSize: 12, display: 'flex', gap: 8, alignItems: 'center' }}>
                  <span><span className="material-symbols-outlined" style={{fontSize:12, verticalAlign:'middle'}}>star</span> {place.rating?.toFixed(1) || 'N/A'}</span>
                  <span><span className="material-symbols-outlined" style={{fontSize:12, verticalAlign:'middle'}}>verified</span> {((place.reliability_score || 0.5) * 100).toFixed(0)}%</span>
                </div>
                {place.review_summary && (
                  <div style={{ marginTop: 4, fontSize: 11, color: 'var(--text-muted)', fontStyle: 'italic' }}>
                    {place.review_summary}
                  </div>
                )}
                {place.price_info && (
                  <div style={{ marginTop: 4, fontSize: 12, color: '#b45309', fontWeight: 500 }}>
                    <span className="material-symbols-outlined" style={{fontSize:12, verticalAlign:'middle'}}>payments</span> {place.price_info}
                  </div>
                )}
                <button
                  onClick={() => onMarkerClick?.(place)}
                  style={{
                    marginTop: 8, padding: '6px 14px',
                    background: 'var(--primary)', color: 'var(--on-primary)',
                    border: 'none', borderRadius: 'var(--radius-md)', cursor: 'pointer',
                    fontSize: 12, fontWeight: 500,
                    boxShadow: '0 2px 8px var(--shadow-primary)',
                  }}
                >
                  View Details
                </button>
              </div>
            </Popup>
          </Marker>
        )
      })}

      {selectedPlace && allMarkers.length === 0 && (
        <Marker
          position={[selectedPlace.lat, selectedPlace.lng]}
          icon={L.divIcon({
            className: '',
            html: `<span class="material-symbols-outlined" style="font-size:32px;color:var(--primary);filter:drop-shadow(0 2px 8px var(--shadow-primary))">${getPlaceMaterialIcon(selectedPlace.place_type)}</span>`,
            iconSize: [32, 32],
            iconAnchor: [16, 32],
          })}
        >
          <Popup>
            <div style={{ fontFamily: 'var(--font)' }}>
              <strong>{selectedPlace.name}</strong><br />
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{selectedPlace.address}</span>
            </div>
          </Popup>
        </Marker>
      )}
    </MapContainer>
  )
})

export default MapView
