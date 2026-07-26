import { useState, useCallback, useEffect, useRef } from 'react'
import type { PlaceResult, RoutePlanV2Response, RouteV2Segment } from '../types'
import { planRoute, searchPlaces, getRidePrices } from '../services/api'

import ErrorDisplay from './ErrorDisplay'

interface AToBPanelProps {
  sourceLocation: [number, number] | null
  destLocation: [number, number] | null
  onSourceLocationChange: (loc: [number, number] | null) => void
  onDestLocationChange: (loc: [number, number] | null) => void
  onMapCenterChange: (center: [number, number]) => void
  mapRef: React.MutableRefObject<any>
  onRoutesFound?: (response: RoutePlanV2Response) => void
  sourceName: string
  destName: string
  onSourceNameChange: (name: string) => void
  onDestNameChange: (name: string) => void
}

export default function AToBPanel({
  sourceLocation, destLocation, onSourceLocationChange, onDestLocationChange,
  onMapCenterChange, mapRef, onRoutesFound,
  sourceName, destName, onSourceNameChange, onDestNameChange,
}: AToBPanelProps) {
  const [sourceQuery, setSourceQuery] = useState(sourceName)
  const [destQuery, setDestQuery] = useState(destName)
  const [sourceSuggestions, setSourceSuggestions] = useState<PlaceResult[]>([])
  const [destSuggestions, setDestSuggestions] = useState<PlaceResult[]>([])
  const [sourceLoading, setSourceLoading] = useState(false)
  const [destLoading, setDestLoading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastResponse, setLastResponse] = useState<RoutePlanV2Response | null>(null)
  const [prefs, setPrefs] = useState({ groupSize: 1, budget: undefined as number | undefined })
  const [ridePrices, setRidePrices] = useState<{ mode: string; price: number; eta: number; provider: string }[] | null>(null)
  const [pricesLoading, setPricesLoading] = useState(false)

  const srcAbortRef = useRef<AbortController | null>(null)
  const dstAbortRef = useRef<AbortController | null>(null)
  const srcSearchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const dstSearchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const searchSource = useCallback(async (value: string) => {
    setSourceQuery(value)
    onSourceNameChange(value)
    if (value.length < 2) { setSourceSuggestions([]); setSourceLoading(false); return }
    if (srcAbortRef.current) srcAbortRef.current.abort()
    if (srcSearchTimerRef.current) clearTimeout(srcSearchTimerRef.current)
    setSourceLoading(true)
    srcSearchTimerRef.current = setTimeout(async () => {
      const ctrl = new AbortController()
      srcAbortRef.current = ctrl
      try {
        const data = await searchPlaces(value, 12.97, 77.59, ctrl.signal)
        setSourceSuggestions((data.results || []).slice(0, 5))
      } catch { if (ctrl.signal.aborted) return; setSourceSuggestions([]) }
      finally { setSourceLoading(false) }
    }, 300)
  }, [onSourceNameChange])

  const searchDest = useCallback(async (value: string) => {
    setDestQuery(value)
    onDestNameChange(value)
    if (value.length < 2) { setDestSuggestions([]); setDestLoading(false); return }
    if (dstAbortRef.current) dstAbortRef.current.abort()
    if (dstSearchTimerRef.current) clearTimeout(dstSearchTimerRef.current)
    setDestLoading(true)
    dstSearchTimerRef.current = setTimeout(async () => {
      const ctrl = new AbortController()
      dstAbortRef.current = ctrl
      try {
        const data = await searchPlaces(value, 12.97, 77.59, ctrl.signal)
        setDestSuggestions((data.results || []).slice(0, 5))
      } catch { if (ctrl.signal.aborted) return; setDestSuggestions([]) }
      finally { setDestLoading(false) }
    }, 300)
  }, [onDestNameChange])

  const handleSourceSelect = useCallback((place: PlaceResult) => {
    setSourceQuery(place.name)
    onSourceNameChange(place.name)
    onSourceLocationChange([place.lat, place.lng])
    setSourceSuggestions([])
    onMapCenterChange([place.lat, place.lng])
  }, [onSourceLocationChange, onMapCenterChange, onSourceNameChange])

  const handleDestSelect = useCallback((place: PlaceResult) => {
    setDestQuery(place.name)
    onDestNameChange(place.name)
    onDestLocationChange([place.lat, place.lng])
    setDestSuggestions([])
    onMapCenterChange([place.lat, place.lng])
  }, [onDestLocationChange, onMapCenterChange, onDestNameChange])

  const handleSwap = useCallback(() => {
    const tmpQuery = sourceQuery
    const tmpName = sourceName
    const tmpLoc = sourceLocation
    setSourceQuery(destQuery)
    onSourceNameChange(destName)
    onSourceLocationChange(destLocation)
    setDestQuery(tmpQuery)
    onDestNameChange(tmpName)
    onDestLocationChange(tmpLoc)
  }, [sourceQuery, sourceName, sourceLocation, destQuery, destName, destLocation, onSourceNameChange, onSourceLocationChange, onDestNameChange, onDestLocationChange])

  const handleUseCurrentLocation = useCallback(() => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const loc: [number, number] = [pos.coords.latitude, pos.coords.longitude]
          onSourceLocationChange(loc)
          onSourceNameChange('Current Location')
          setSourceQuery('Current Location')
          onMapCenterChange(loc)
        },
        () => alert('Unable to get your location. Please type a location.')
      )
    }
  }, [onSourceLocationChange, onMapCenterChange, onSourceNameChange])

  const handlePlanRoute = useCallback(async () => {
    if (!sourceLocation || !destLocation) return
    setLoading(true)
    setError(null)
    try {
      const data = await planRoute({
        source_lat: sourceLocation[0], source_lng: sourceLocation[1],
        dest_lat: destLocation[0], dest_lng: destLocation[1],
        group_size: prefs.groupSize, budget: prefs.budget,
      })
      setLastResponse(data)
      if (data.status === 'success' && data.routes && data.routes.length > 0) {
        onRoutesFound?.(data)
        if (mapRef.current) {
          mapRef.current.fitBounds(
            [[sourceLocation[0], sourceLocation[1]], [destLocation[0], destLocation[1]]],
            { padding: [50, 50] }
          )
        }
      } else if (data.routes && data.routes.length === 0) {
        setError('No routes found between these locations.')
      } else {
        setError(data.status === 'error' ? 'Routing service error. Try again.' : 'No routes found.')
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to plan route. Check your connection.')
    } finally {
      setLoading(false)
    }
  }, [sourceLocation, destLocation, prefs, mapRef, onRoutesFound])

  // Fetch ride prices when both locations are named
  useEffect(() => {
    if (!sourceName || !destName || sourceName === 'Current Location' || sourceName === destName) {
      setRidePrices(null)
      return
    }
    setPricesLoading(true)
    getRidePrices(sourceName, destName)
      .then(res => {
        if (res?.prices?.length > 0) {
          setRidePrices(res.prices.map(p => ({ mode: p.mode, price: p.price, eta: p.eta_minutes, provider: p.provider })))
        } else {
          setRidePrices(null)
        }
      })
      .catch(() => setRidePrices(null))
      .finally(() => setPricesLoading(false))
  }, [sourceName, destName])

  return (
    <div>
      {/* Source Input */}
      <div className="input-with-icon">
        <span className="material-symbols-outlined" style={{ fontSize: 18, color: 'var(--secondary)' }}>trip_origin</span>
        <input
          type="text" placeholder="Starting point..."
          value={sourceQuery}
          onChange={(e) => searchSource(e.target.value)}
          aria-label="Source location"
        />
        <button onClick={handleUseCurrentLocation}
          style={{ background: 'none', border: 'none', color: 'var(--primary)', cursor: 'pointer', fontSize: 12, fontWeight: 500, whiteSpace: 'nowrap', display: 'flex', alignItems: 'center', gap: 2 }}
          aria-label="Use current location"
          title="Use current location">
          <span className="material-symbols-outlined" style={{ fontSize: 14 }}>my_location</span>
        </button>
      </div>
      {sourceSuggestions.length > 0 && (
        <div className="suggestions-dropdown" style={{ position: 'relative' }}>
          {sourceSuggestions.map((place, i) => (
            <div key={i} className="suggestion-item" onClick={() => handleSourceSelect(place)} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') handleSourceSelect(place) }}>
              <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--text-muted)', marginRight: 4 }}>location_on</span>
              {place.name}
              <span style={{ fontSize: 10, color: 'var(--text-muted)', marginLeft: 6 }}>{place.address?.slice(0, 30)}</span>
            </div>
          ))}
        </div>
      )}

      {/* Swap button */}
      <div style={{ display: 'flex', justifyContent: 'center', margin: '2px 0' }}>
        <button onClick={handleSwap} style={{
          background: 'var(--surface-container)', border: 'none',
          borderRadius: '50%', width: 28, height: 28,
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: 'var(--primary)', transition: 'all 0.15s',
        }} aria-label="Swap source and destination" title="Swap locations">
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>swap_vert</span>
        </button>
      </div>

      {/* Dest Input */}
      <div className="input-with-icon">
        <span className="material-symbols-outlined" style={{ fontSize: 18, color: 'var(--error)' }}>location_on</span>
        <input
          type="text" placeholder="Destination..."
          value={destQuery}
          onChange={(e) => searchDest(e.target.value)}
          aria-label="Destination location"
        />
      </div>
      {destSuggestions.length > 0 && (
        <div className="suggestions-dropdown" style={{ position: 'relative' }}>
          {destSuggestions.map((place, i) => (
            <div key={i} className="suggestion-item" onClick={() => handleDestSelect(place)} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') handleDestSelect(place) }}>
              <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--text-muted)', marginRight: 4 }}>location_on</span>
              {place.name}
              <span style={{ fontSize: 10, color: 'var(--text-muted)', marginLeft: 6 }}>{place.address?.slice(0, 30)}</span>
            </div>
          ))}
        </div>
      )}

      {/* Preferences */}
      <div className="preferences-panel" style={{ marginTop: 8 }}>
        <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 4 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14 }}>tune</span> PREFERENCES
        </div>
        <div className="pref-row">
          <span><span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>group</span> Group Size</span>
          <input type="number" min={1} max={20} value={prefs.groupSize}
            onChange={(e) => setPrefs({ ...prefs, groupSize: parseInt(e.target.value) || 1 })} />
        </div>
        <div className="pref-row">
          <span><span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>payments</span> Budget (₹)</span>
          <input type="number" min={0} placeholder="No limit" value={prefs.budget || ''}
            onChange={(e) => setPrefs({ ...prefs, budget: e.target.value ? parseFloat(e.target.value) : undefined })} />
        </div>
      </div>

      {/* Plan Route button */}
      <button className="go-btn" onClick={handlePlanRoute}
        disabled={!sourceLocation || !destLocation || loading}
        style={{ opacity: (!sourceLocation || !destLocation || loading) ? 0.5 : 1 }}
        aria-label="Find routes">
        {loading ? (
          <><span className="material-symbols-outlined" style={{ fontSize: 16, verticalAlign: 'middle', marginRight: 4, animation: 'spin 1s linear infinite' }}>sync</span> Finding Routes...</>
        ) : (
          <><span className="material-symbols-outlined" style={{ fontSize: 16, verticalAlign: 'middle', marginRight: 4 }}>explore</span> Find Routes</>
        )}
      </button>

      {/* Cab estimates */}
      {ridePrices && ridePrices.length > 0 && (
        <div className="preferences-panel" style={{ marginTop: 8 }}>
          <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 4 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 14 }}>local_taxi</span> RIDE ESTIMATES
          </div>
          {ridePrices.map((rp, i) => (
            <div key={i} className="pref-row" style={{ justifyContent: 'space-between' }}>
              <span style={{ textTransform: 'capitalize' }}>{rp.mode}</span>
              <span style={{ color: 'var(--primary)', fontWeight: 600 }}>₹{rp.price} · {rp.eta} min</span>
            </div>
          ))}
        </div>
      )}

      {pricesLoading && (
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6, textAlign: 'center' }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4, animation: 'spin 1s linear infinite' }}>sync</span>
          Loading ride prices...
        </div>
      )}

      {/* Error */}
      {error && (
        <div style={{ marginTop: 8 }}>
          <ErrorDisplay type="error" message={error} onRetry={handlePlanRoute} />
        </div>
      )}

      {!sourceLocation && !destLocation && !loading && !error && (
        <div className="no-data" style={{ marginTop: 20 }}>Enter source and destination to plan your route</div>
      )}
    </div>
  )
}
