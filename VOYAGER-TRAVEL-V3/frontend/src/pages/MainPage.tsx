import React, { useState, useCallback, useEffect, useMemo } from 'react'
import SearchPanel from '../components/SearchPanel'
import AToBPanel from '../components/AToBPanel'
import TripPlanner from '../components/TripPlanner'
import RouteTimeline from '../components/RouteTimeline'
import SegmentPanel from '../components/SegmentPanel'
import DiscoveryPanel from '../components/DiscoveryPanel'
import NewsOverlay from '../components/NewsOverlay'
import MapView from '../components/MapView'
import type { PlaceResult, AppMode, NewsItem, NavTab, RoutePlanV2Response, RouteV2, RouteV2Segment, MapRouteGeometry } from '../types'
import { enrichPlace } from '../services/api'

interface MainPageProps {
  mode: AppMode
  onModeChange: (mode: AppMode) => void
  selectedPlace: PlaceResult | null
  onSelectPlace: (place: PlaceResult) => void
  mapCenter: [number, number]
  onMapCenterChange: (center: [number, number]) => void
  userLocation: [number, number] | null
  sourceLocation: [number, number] | null
  onSourceLocationChange: (loc: [number, number] | null) => void
  destLocation: [number, number] | null
  onDestLocationChange: (loc: [number, number] | null) => void
  onNavigateToPlace: (place: PlaceResult) => void
  mapRef: React.MutableRefObject<any>
  allMarkers: PlaceResult[]
  onMarkersUpdate: (markers: PlaceResult[]) => void
  tabs: NavTab[]
}

const MainPage = React.memo(function MainPage({
  mode, onModeChange, selectedPlace, onSelectPlace,
  mapCenter, onMapCenterChange, userLocation,
  sourceLocation, onSourceLocationChange, destLocation, onDestLocationChange,
  onNavigateToPlace, mapRef, allMarkers, onMarkersUpdate, tabs,
}: MainPageProps) {
  const [showDiscovery, setShowDiscovery] = useState(false)
  const [discoveryPlace, setDiscoveryPlace] = useState<PlaceResult | null>(null)
  const [searchResults, setSearchResults] = useState<PlaceResult[]>([])
  const [nearbyResults, setNearbyResults] = useState<PlaceResult[]>([])
  const [searchCenter, setSearchCenter] = useState<[number, number] | null>(null)
  const [enrichingName, setEnrichingName] = useState<string | null>(null)
  const [newsItems, setNewsItems] = useState<NewsItem[]>([])
  const [routeResponse, setRouteResponse] = useState<RoutePlanV2Response | null>(null)
  const [routesPanelOpen, setRoutesPanelOpen] = useState(false)
  const [selectedRoute, setSelectedRoute] = useState<RouteV2 | null>(null)
  const [routeSegments, setRouteSegments] = useState<RouteV2Segment[]>([])
  const [highlightedSegment, setHighlightedSegment] = useState<RouteV2Segment | null>(null)
  const [sourceName, setSourceName] = useState('')
  const [destName, setDestName] = useState('')
  const [liveTrackingPos, setLiveTrackingPos] = useState<[number, number] | null>(null)
  const [trackingActive, setTrackingActive] = useState(false)
  const [trackingWatcherRef] = useState<React.MutableRefObject<number | null>>({ current: null } as any)
  const [segmentPanelOpen, setSegmentPanelOpen] = useState(false)
  const [segmentGeometry, setSegmentGeometry] = useState<MapRouteGeometry[]>([])
  const [currentJourneyStep, setCurrentJourneyStep] = useState(0)

  const handleSearchResults = useCallback((results: PlaceResult[], center?: [number, number]) => {
    setSearchResults(results)
    setNearbyResults([])
    if (center) setSearchCenter(center)
  }, [])

  const handleNearbyResults = useCallback((results: PlaceResult[], center: [number, number]) => {
    setNearbyResults(results)
    setSearchResults([])
    setSearchCenter(center)
  }, [])

  const handleViewOnMap = useCallback((place: PlaceResult) => {
    onSelectPlace(place)
    setShowDiscovery(true)
    setDiscoveryPlace(place)
  }, [onSelectPlace])

  const handleViewDetails = useCallback(async (place: PlaceResult) => {
    setEnrichingName(place.name)
    try {
      const enriched = await enrichPlace(place)
      if (enriched?.status === 'success' && enriched.place) {
        const fullPlace = { ...place, ...enriched.place }
        onSelectPlace(fullPlace)
        setDiscoveryPlace(fullPlace)
      } else {
        onSelectPlace(place)
        setDiscoveryPlace(place)
      }
    } catch {
      onSelectPlace(place)
      setDiscoveryPlace(place)
    }
    setEnrichingName(null)
    setShowDiscovery(true)
  }, [onSelectPlace])

  const handleCloseDiscovery = useCallback(() => {
    setShowDiscovery(false)
    setDiscoveryPlace(null)
  }, [])

  const handleRoutesFound = useCallback((response: RoutePlanV2Response) => {
    setRouteResponse(response)
    setRoutesPanelOpen(true)
    setHighlightedSegment(null)
    setTimeout(() => { mapRef.current?.invalidateSize?.() }, 100)
  }, [mapRef])

  const handleRouteSelect = useCallback((route: RouteV2) => {
    setSelectedRoute(route)
    setRouteSegments(route.segments || [])
    setHighlightedSegment(null)
  }, [])

  const handleSegmentHover = useCallback((segment: RouteV2Segment | null) => {
    setHighlightedSegment(segment)
  }, [])

  const handleSegmentClick = useCallback((segment: RouteV2Segment) => {
    setHighlightedSegment(segment)
  }, [])

  const handleCloseRoutes = useCallback(() => {
    setRoutesPanelOpen(false)
    setRouteResponse(null)
    setSelectedRoute(null)
    setRouteSegments([])
    setHighlightedSegment(null)
    setCurrentJourneyStep(0)
    if (trackingWatcherRef.current !== null) {
      navigator.geolocation.clearWatch(trackingWatcherRef.current)
      trackingWatcherRef.current = null
    }
    setTrackingActive(false)
    setLiveTrackingPos(null)
    setTimeout(() => { mapRef.current?.invalidateSize?.() }, 100)
  }, [mapRef, trackingWatcherRef])

  const handleStartJourney = useCallback(() => {
    if (!navigator.geolocation || !routeSegments.length) return
    setTrackingActive(true)
    setCurrentJourneyStep(0)
    const firstSeg = routeSegments[0]
    if (firstSeg) {
      setHighlightedSegment(firstSeg)
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => setLiveTrackingPos([pos.coords.latitude, pos.coords.longitude]),
      () => {},
      { enableHighAccuracy: true, timeout: 5000 }
    )
    trackingWatcherRef.current = navigator.geolocation.watchPosition(
      (pos) => setLiveTrackingPos([pos.coords.latitude, pos.coords.longitude]),
      () => {},
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 10000 }
    )
  }, [trackingWatcherRef, routeSegments])

  const handleNextJourneyStep = useCallback(() => {
    const nextStep = currentJourneyStep + 1
    if (nextStep >= routeSegments.length) {
      setTrackingActive(false)
      setCurrentJourneyStep(0)
      setHighlightedSegment(null)
      if (trackingWatcherRef.current !== null) {
        navigator.geolocation.clearWatch(trackingWatcherRef.current)
        trackingWatcherRef.current = null
      }
      return
    }
    setCurrentJourneyStep(nextStep)
    const seg = routeSegments[nextStep]
    setHighlightedSegment(seg)
    if (seg && seg.polyline && seg.polyline.length > 0) {
      const midIdx = Math.floor(seg.polyline.length / 2)
      const pt = seg.polyline[midIdx]
      mapRef.current?.flyTo([pt[0], pt[1]], 14, { duration: 1 })
    }
  }, [currentJourneyStep, routeSegments, mapRef, trackingWatcherRef])

  const handleCompleteJourney = useCallback(() => {
    setTrackingActive(false)
    setCurrentJourneyStep(0)
    setHighlightedSegment(null)
    setLiveTrackingPos(null)
    if (trackingWatcherRef.current !== null) {
      navigator.geolocation.clearWatch(trackingWatcherRef.current)
      trackingWatcherRef.current = null
    }
  }, [trackingWatcherRef])

  const handleLocateNews = useCallback((item: NewsItem) => {
    if (item.lat && item.lng) {
      onMapCenterChange([item.lat, item.lng])
    }
  }, [onMapCenterChange])

  const handleOpenSegmentBuilder = useCallback(() => {
    setSegmentPanelOpen(true)
    setRoutesPanelOpen(false)
    setRouteResponse(null)
    setSelectedRoute(null)
    setRouteSegments([])
  }, [])

  const handleSegmentGeometryChange = useCallback((geometry: MapRouteGeometry[]) => {
    setSegmentGeometry(geometry)
  }, [])

  const handleCloseSegmentPanel = useCallback(() => {
    setSegmentPanelOpen(false)
    setSegmentGeometry([])
  }, [])

  const handleModeChange = useCallback((newMode: AppMode) => {
    onModeChange(newMode)
    setShowDiscovery(false)
    setDiscoveryPlace(null)
    setSearchResults([])
    setNearbyResults([])
    setRoutesPanelOpen(false)
    setRouteResponse(null)
    setRouteSegments([])
    setSegmentPanelOpen(false)
    setSegmentGeometry([])
  }, [onModeChange])

  const panel = useMemo(() => {
    switch (mode) {
      case 'search':
        return (
          <SearchPanel
            onSelectPlace={onSelectPlace}
            onViewOnMap={handleViewOnMap}
            onViewDetails={handleViewDetails}
            onNavigateToPlace={onNavigateToPlace}
            onSearchResults={handleSearchResults}
            onNearbyResults={(results) => handleNearbyResults(results, mapCenter)}
            userLocation={userLocation}
            mapCenter={searchCenter || mapCenter}
            enrichingName={enrichingName}
          />
        )
      case 'atob':
        return (
          <AToBPanel
            sourceLocation={sourceLocation}
            onSourceLocationChange={onSourceLocationChange}
            destLocation={destLocation}
            onDestLocationChange={onDestLocationChange}
            onMapCenterChange={onMapCenterChange}
            onRoutesFound={handleRoutesFound}
            mapRef={mapRef}
            sourceName={sourceName}
            destName={destName}
            onSourceNameChange={setSourceName}
            onDestNameChange={setDestName}
          />
        )
      case 'trip':
        return <TripPlanner />
      default:
        return null
    }
  }, [mode, onSelectPlace, handleViewOnMap, handleViewDetails, onNavigateToPlace, handleSearchResults, handleNearbyResults, userLocation, searchCenter, mapCenter, enrichingName, sourceLocation, onSourceLocationChange, destLocation, onDestLocationChange, onMapCenterChange, handleRoutesFound, mapRef, sourceName, setSourceName, destName, setDestName])

  return (
    <div className="app-container">
      <div className="sidebar">
        <div className="sidebar-header">
          <span className="material-symbols-outlined brand-icon">explore</span>
          <h1>VOYAGER</h1>
        </div>
        <div className="pill-nav">
          {tabs.map(tab => (
            <button
              key={tab.key}
              className={`pill-tab${mode === tab.key ? ' active' : ''}`}
              onClick={() => handleModeChange(tab.key)}
            >
              <span className="material-symbols-outlined">{tab.icon}</span>
              <span>{tab.label}</span>
            </button>
          ))}
        </div>
        <div className="sidebar-content">
          {panel}
          {mode === 'atob' && !segmentPanelOpen && (
            <button onClick={handleOpenSegmentBuilder}
              disabled={!sourceLocation || !destLocation}
              style={{
                marginTop: 8, width: '100%', padding: '10px 12px',
                background: 'var(--surface-container)', border: '1px solid var(--border)',
                borderRadius: 'var(--radius-md)', color: 'var(--primary)',
                cursor: 'pointer', fontSize: 12, fontWeight: 600,
                display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4,
                opacity: (!sourceLocation || !destLocation) ? 0.5 : 1,
              }}
              aria-label="Open segment builder">
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>layers</span>
              Open Segment Builder
            </button>
          )}
        </div>
      </div>
      <div className="map-container">
        <MapView
          mapRef={mapRef}
          center={mapCenter}
          userLocation={userLocation}
          allMarkers={mode === 'search' ? allMarkers : []}
          selectedPlace={selectedPlace}
          onMarkerClick={onSelectPlace}
          sourceLocation={sourceLocation}
          destLocation={destLocation}
          liveTrackingPos={liveTrackingPos}
          newsItems={newsItems}
          onCenterChange={onMapCenterChange}
          routeSegments={routeSegments}
          onSegmentClick={handleSegmentClick}
          highlightedSegment={highlightedSegment}
          routeGeometry={segmentGeometry.length > 0 ? segmentGeometry : undefined}
        />
        {showDiscovery && discoveryPlace && mode === 'search' && (
          <DiscoveryPanel
            place={discoveryPlace}
            onClose={handleCloseDiscovery}
          />
        )}
        <NewsOverlay
          news={newsItems}
          loading={false}
          onLocateNews={handleLocateNews}
        />
      </div>
      <div className="bottom-pill-nav">
        {tabs.map(tab => (
          <button
            key={tab.key}
            className={`bottom-pill-tab${mode === tab.key ? ' active' : ''}`}
            onClick={() => handleModeChange(tab.key)}
          >
            <span className={`material-symbols-outlined${mode === tab.key ? ' fill' : ''}`}>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>
      {routesPanelOpen && routeResponse && routeResponse.routes && routeResponse.routes.length > 0 && (
        <RouteTimeline
          sourceLat={routeResponse.from_lat || sourceLocation?.[0] || mapCenter[0]}
          sourceLng={routeResponse.from_lng || sourceLocation?.[1] || mapCenter[1]}
          destLat={routeResponse.to_lat || destLocation?.[0] || mapCenter[0]}
          destLng={routeResponse.to_lng || destLocation?.[1] || mapCenter[1]}
          sourceName={sourceName}
          destName={destName}
          groupSize={1}
          onClose={handleCloseRoutes}
          onRouteSelect={handleRouteSelect}
          onSegmentHover={handleSegmentHover}
          onSegmentClick={handleSegmentClick}
          onStartJourney={handleStartJourney}
          trackingActive={trackingActive}
          currentJourneyStep={currentJourneyStep}
          onNextJourneyStep={handleNextJourneyStep}
        />
      )}
      {segmentPanelOpen && sourceLocation && destLocation && (
        <SegmentPanel
          sourceLocation={sourceLocation}
          destLocation={destLocation}
          sourceName={sourceName}
          destName={destName}
          groupSize={1}
          onClose={handleCloseSegmentPanel}
          onGeometryChange={handleSegmentGeometryChange}
          onStartJourney={handleStartJourney}
          trackingActive={trackingActive}
        />
      )}
    </div>
  )
})

export default MainPage
