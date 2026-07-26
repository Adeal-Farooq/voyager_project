import React, { useState, useEffect, useCallback, useRef } from 'react'
import type { RoutePlanV2Response, RouteV2, RouteV2Segment } from '../types'
import { planRoute } from '../services/api'
import JourneyCard from './JourneyCard'
import JourneyDetails from './JourneyDetails'
import ErrorDisplay from './ErrorDisplay'

interface RouteTimelineProps {
  sourceLat: number
  sourceLng: number
  destLat: number
  destLng: number
  sourceName: string
  destName: string
  groupSize: number
  budget?: number
  onClose: () => void
  onRouteSelect: (route: RouteV2) => void
  onSegmentHover: (segment: RouteV2Segment | null) => void
  onSegmentClick: (segment: RouteV2Segment) => void
  onStartJourney?: () => void
  trackingActive?: boolean
  currentJourneyStep?: number
  onNextJourneyStep?: () => void
}

export default function RouteTimeline({
  sourceLat, sourceLng, destLat, destLng,
  sourceName, destName, groupSize, budget,
  onClose, onRouteSelect, onSegmentHover, onSegmentClick, onStartJourney,
  trackingActive, currentJourneyStep, onNextJourneyStep,
}: RouteTimelineProps) {
  const [data, setData] = useState<RoutePlanV2Response | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [errorType, setErrorType] = useState<'no_routes' | 'unavailable' | 'network' | 'error'>('error')
  const [selectedRouteIdx, setSelectedRouteIdx] = useState(0)
  const [highlightedSegment, setHighlightedSegment] = useState<RouteV2Segment | null>(null)
  const cardsRef = useRef<HTMLDivElement>(null)

  const fetchRoutes = useCallback(() => {
    setLoading(true)
    setError(null)
    planRoute({
      source_lat: sourceLat, source_lng: sourceLng,
      dest_lat: destLat, dest_lng: destLng,
      group_size: groupSize, budget,
    }).then(res => {
      setData(res)
      if (res.status === 'success' && res.routes && res.routes.length > 0) {
        setSelectedRouteIdx(0)
        onRouteSelect(res.routes[0])
      } else if (res.status === 'no_routes' || (res.routes && res.routes.length === 0)) {
        setErrorType('no_routes')
        setError('No routes found between these locations.')
      } else if (res.status === 'error') {
        setErrorType('unavailable')
        setError('The routing service encountered an error.')
      }
    }).catch(err => {
      if (err?.message?.includes('Network') || err?.code === 'ERR_NETWORK') {
        setErrorType('network')
        setError('Network error. Check your connection.')
      } else {
        setErrorType('error')
        setError(err?.message || 'Failed to fetch routes')
      }
    }).finally(() => setLoading(false))
  }, [sourceLat, sourceLng, destLat, destLng, groupSize, budget, onRouteSelect])

  useEffect(() => {
    fetchRoutes()
  }, [fetchRoutes])

  const handleCardSelect = useCallback((idx: number) => {
    setSelectedRouteIdx(idx)
    if (data && data.routes && data.routes[idx]) {
      onRouteSelect(data.routes[idx])
    }
    if (cardsRef.current) {
      const card = cardsRef.current.children[idx] as HTMLElement
      if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' })
    }
  }, [data, onRouteSelect])

  const handleSegmentHover = useCallback((segment: RouteV2Segment | null) => {
    setHighlightedSegment(segment)
    onSegmentHover(segment)
  }, [onSegmentHover])

  const handleSegmentClick = useCallback((segment: RouteV2Segment) => {
    onSegmentClick(segment)
  }, [onSegmentClick])

  const selectedRoute = data?.routes?.[selectedRouteIdx]
  const lastArrival = selectedRoute?.segments?.[selectedRoute.segments.length - 1]?.arrival_time

  return (
    <div style={{
      position: 'absolute', bottom: 0, left: 0, right: 0,
      maxHeight: '70vh', background: '#0f172a',
      borderTop: '2px solid #7c3aed', borderRadius: '16px 16px 0 0',
      zIndex: 9999, display: 'flex', flexDirection: 'column',
      boxShadow: '0 -8px 32px rgba(0,0,0,0.5)',
    }}>
      {/* HEADER */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '10px 16px', borderBottom: '1px solid #1e293b',
        background: '#1a2332', flexShrink: 0,
        borderRadius: '16px 16px 0 0',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="material-symbols-outlined" style={{ color: '#7c3aed', fontSize: 22 }}>route</span>
          <div>
            <div style={{ fontWeight: 700, fontSize: 14, color: '#e2e8f0' }}>Route Options</div>
            <div style={{ fontSize: 10, color: '#64748b', marginTop: 1 }}>
              {sourceName} → {destName}
              {data?.routes?.length ? ` • ${data.routes.length} option${data.routes.length !== 1 ? 's' : ''}` : ''}
            </div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {loading && (
            <span className="material-symbols-outlined" style={{ fontSize: 18, color: '#7c3aed', animation: 'spin 1s linear infinite' }}>
              sync
            </span>
          )}
          <button onClick={onClose} style={{
            background: '#1e293b', border: 'none', color: '#94a3b8',
            fontSize: 16, cursor: 'pointer', padding: '4px 8px', borderRadius: 6,
            lineHeight: 1, display: 'flex', alignItems: 'center',
          }} aria-label="Close route panel">
            <span className="material-symbols-outlined" style={{ fontSize: 18 }}>close</span>
          </button>
        </div>
      </div>

      {/* LOADING */}
      {loading && !data && (
        <div style={{ padding: 32, textAlign: 'center', color: '#64748b', fontSize: 13 }}>
          <span className="material-symbols-outlined" style={{
            fontSize: 36, color: '#7c3aed', display: 'block', marginBottom: 12,
            animation: 'pulse 1.5s infinite',
          }}>sync</span>
          Finding best routes...
        </div>
      )}

      {/* ERROR */}
      {error && !loading && (
        <ErrorDisplay
          type={errorType}
          message={error}
          onRetry={fetchRoutes}
          onClose={onClose}
        />
      )}

      {/* ROUTES FOUND */}
      {data && data.routes && data.routes.length > 0 && (
        <>
          {/* JOURNEY CARDS - horizontal scroll */}
          <div style={{
            padding: '8px 16px',
            borderBottom: '1px solid #1e293b',
            background: '#0f172a', flexShrink: 0,
          }}>
            <div
              ref={cardsRef}
              style={{
                display: 'flex', gap: 8,
                overflowX: 'auto', paddingBottom: 4,
                scrollSnapType: 'x mandatory',
              }}
            >
              {data.routes.map((route, idx) => (
                <div key={idx} style={{ scrollSnapAlign: 'start' }}>
                  <JourneyCard
                    route={route}
                    isSelected={idx === selectedRouteIdx}
                    isRecommended={idx === 0}
                    onSelect={() => handleCardSelect(idx)}
                    arrivalTime={route.segments[route.segments.length - 1]?.arrival_time}
                  />
                </div>
              ))}
            </div>
          </div>

          {/* JOURNEY DETAILS */}
          {selectedRoute && (
            <JourneyDetails
              route={selectedRoute}
              sourceName={sourceName}
              destName={destName}
              highlightedSegment={highlightedSegment}
              onSegmentHover={handleSegmentHover}
              onSegmentClick={handleSegmentClick}
              onStartJourney={onStartJourney}
              trackingActive={trackingActive}
              currentJourneyStep={currentJourneyStep}
              onNextJourneyStep={onNextJourneyStep}
            />
          )}
        </>
      )}
    </div>
  )
}
