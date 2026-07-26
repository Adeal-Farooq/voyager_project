import React, { useState, useMemo, useEffect } from 'react'
import type { RouteV2, RouteV2Segment } from '../types'
import { getModeIconName, getModeColor, getModeLabel, formatDuration, formatRupees, getScoreColor } from '../utils/helpers'
import { getRidePrices } from '../services/api'

interface JourneyDetailsProps {
  route: RouteV2
  sourceName: string
  destName: string
  highlightedSegment: RouteV2Segment | null
  onSegmentHover: (segment: RouteV2Segment | null) => void
  onSegmentClick: (segment: RouteV2Segment) => void
  onStartJourney?: () => void
  trackingActive?: boolean
  currentJourneyStep?: number
  onNextJourneyStep?: () => void
}

const JourneyDetails = React.memo(function JourneyDetails({
  route, sourceName, destName,
  highlightedSegment, onSegmentHover, onSegmentClick, onStartJourney,
  trackingActive, currentJourneyStep, onNextJourneyStep,
}: JourneyDetailsProps) {
  const [expandedSegmentIdx, setExpandedSegmentIdx] = useState<number | null>(null)
  const [expandedIntermediate, setExpandedIntermediate] = useState(false)
  const [ridePrices, setRidePrices] = useState<{ mode: string; price: number; eta: number }[] | null>(null)

  useEffect(() => {
    if (!sourceName || !destName || sourceName === destName) return
    getRidePrices(sourceName, destName)
      .then(res => {
        if (res?.prices?.length > 0) {
          setRidePrices(res.prices.map(p => ({ mode: p.mode, price: p.price, eta: p.eta_minutes })))
        }
      })
      .catch(() => {})
  }, [sourceName, destName])

  const timelineEvents = useMemo(() => {
    const events: { type: string; label: string; segment?: RouteV2Segment }[] = []
    events.push({ type: 'start', label: sourceName })
    route.segments.forEach((seg, idx) => {
      if (seg.type === 'walk') {
        events.push({ type: 'walk', label: `Walk to ${seg.to_name}`, segment: seg })
      } else if (seg.type === 'transfer_walk') {
        events.push({ type: 'transfer', label: `Transfer to ${seg.to_name}`, segment: seg })
      } else if (seg.type === 'dest_walk') {
        events.push({ type: 'walk', label: `Walk to destination`, segment: seg })
      } else if (seg.type === 'bus') {
        events.push({ type: 'board', label: `Board Bus ${seg.route_number || ''}`, segment: seg })
        events.push({ type: 'ride', label: `Ride to ${seg.to_name}`, segment: seg })
        events.push({ type: 'alight', label: `Get off at ${seg.alighting_stop || seg.to_name}`, segment: seg })
      } else if (seg.type === 'metro') {
        events.push({ type: 'board', label: `Board Metro ${seg.route_number || ''}`, segment: seg })
        events.push({ type: 'ride', label: `Ride to ${seg.to_name}`, segment: seg })
        events.push({ type: 'alight', label: `Get off at ${seg.alighting_stop || seg.to_name}`, segment: seg })
      }
    })
    events.push({ type: 'destination', label: destName })
    return events
  }, [route.segments, sourceName, destName])

  const handleSegHover = (seg: RouteV2Segment | null) => {
    onSegmentHover(seg)
  }

  const handleSegClick = (seg: RouteV2Segment, idx: number) => {
    setExpandedSegmentIdx(expandedSegmentIdx === idx ? null : idx)
    onSegmentClick(seg)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Arrival summary bar */}
      {route.segments.length > 0 && (
        <div style={{
          padding: '8px 16px', background: '#1a2332',
          borderBottom: '1px solid #1e293b', flexShrink: 0,
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 14, color: '#7c3aed' }}>tour</span>
            <span style={{ fontSize: 11, color: '#94a3b8' }}>Arrive at</span>
            <span style={{ fontSize: 12, fontWeight: 700, color: '#e2e8f0' }}>{destName}</span>
          </div>
          <div style={{ fontSize: 13, fontWeight: 700, color: '#22c55e' }}>
            {route.segments[route.segments.length - 1].arrival_time?.substring(0, 5)}
          </div>
        </div>
      )}

      {/* Route summary */}
      <div style={{
        padding: '6px 16px', background: '#0f172a',
        borderBottom: '1px solid #1e293b', flexShrink: 0,
        display: 'flex', gap: 12, flexWrap: 'wrap', fontSize: 10, color: '#94a3b8',
      }}>
        <span>💰 <strong style={{ color: '#fbbf24' }}>{formatRupees(route.summary.total_fare)}</strong></span>
        <span>⏱ <strong style={{ color: '#e2e8f0' }}>{formatDuration(route.summary.total_duration_minutes)}</strong></span>
        <span>📏 <strong style={{ color: '#e2e8f0' }}>{route.summary.total_distance_km.toFixed(1)} km</strong></span>
        {route.summary.total_walking_km > 0 && <span>🚶 <strong style={{ color: '#22c55e' }}>{route.summary.total_walking_km.toFixed(1)} km</strong></span>}
        {route.summary.transfers > 0 && <span>🔄 <strong style={{ color: '#f59e0b' }}>{route.summary.transfers} transfer{route.summary.transfers !== 1 ? 's' : ''}</strong></span>}
      </div>

      {/* Cab estimates */}
      {ridePrices && ridePrices.length > 0 && (
        <div style={{
          padding: '6px 16px', background: '#0f172a',
          borderBottom: '1px solid #1e293b', flexShrink: 0,
          display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap',
        }}>
          <span className="material-symbols-outlined" style={{ fontSize: 12, color: '#f59e0b' }}>local_taxi</span>
          {ridePrices.map((rp, i) => (
            <span key={i} style={{
              fontSize: 10, color: '#94a3b8',
              background: '#1a2332', padding: '2px 8px', borderRadius: 4,
              border: '1px solid #1e293b',
            }}>
              {rp.mode} <strong style={{ color: '#fbbf24' }}>₹{rp.price}</strong> · {rp.eta} min
            </span>
          ))}
        </div>
      )}

      {/* Timeline */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '10px 16px' }}>
        <div style={{ position: 'relative', paddingLeft: 32 }}>
          <div style={{
            position: 'absolute', left: 15, top: 8, bottom: 8,
            width: 2, background: '#2a3a4a', borderRadius: 1,
          }} />

          {route.segments.map((seg, idx) => {
            const isWalk = seg.type === 'walk' || seg.type === 'transfer_walk' || seg.type === 'dest_walk'
            const isLast = idx === route.segments.length - 1
            const isHovered = highlightedSegment !== null && seg === highlightedSegment
            const isExpanded = expandedSegmentIdx === idx
            const modeColor = getModeColor(seg.type)
            const modeIcon = getModeIconName(seg.type)
            const modeLabel = getModeLabel(seg.type)

            return (
              <div key={idx} style={{ position: 'relative', marginBottom: isLast ? 0 : 8 }}>
                <div style={{
                  position: 'absolute', left: -22, top: 12,
                  width: 14, height: 14, borderRadius: '50%',
                  background: isWalk ? '#22c55e' : seg.type === 'transfer_walk' ? '#f59e0b' : modeColor,
                  border: `3px solid ${isWalk ? '#166534' : seg.type === 'transfer_walk' ? '#92400e' : '#0f172a'}`,
                  zIndex: 1,
                  transition: 'transform 0.15s',
                  transform: isHovered ? 'scale(1.4)' : 'scale(1)',
                }} />

                <div
                  onClick={() => handleSegClick(seg, idx)}
                  onMouseEnter={() => handleSegHover(seg)}
                  onMouseLeave={() => handleSegHover(null)}
                  role="button"
                  tabIndex={0}
                  aria-label={`${modeLabel} from ${seg.from_name} to ${seg.to_name}`}
                  onKeyDown={(e) => { if (e.key === 'Enter') handleSegClick(seg, idx) }}
                  style={{
                    padding: '10px 12px',
                    background: isHovered ? '#1a2938' : '#131e2b',
                    borderRadius: 10,
                    cursor: 'pointer',
                    border: `1px solid ${isHovered ? modeColor : '#1e293b'}`,
                    borderLeft: `3px solid ${modeColor}`,
                    transition: 'all 0.15s',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className="material-symbols-outlined" style={{
                      fontSize: 18, color: modeColor, width: 24, textAlign: 'center',
                    }}>
                      {modeIcon}
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{
                        fontSize: 12, fontWeight: 700, color: '#e2e8f0',
                        display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap',
                      }}>
                        {isWalk ? (
                          <span style={{ color: '#22c55e' }}>{
                            seg.type === 'dest_walk' ? 'Walk to Destination' :
                            seg.type === 'transfer_walk' ? 'Transfer Walk' : 'Walk'
                          }</span>
                        ) : seg.type === 'bus' ? (
                          <span>Bus <span style={{ color: modeColor }}>{seg.route_number}</span></span>
                        ) : seg.type === 'metro' ? (
                          <span>Metro <span style={{ color: modeColor }}>{seg.route_number}</span></span>
                        ) : (
                          <span>{modeLabel}</span>
                        )}
                      </div>
                      <div style={{ fontSize: 10, color: '#94a3b8', marginTop: 1 }}>
                        {seg.from_name} → {seg.to_name}
                      </div>
                    </div>
                    <div style={{ textAlign: 'right', flexShrink: 0 }}>
                      {seg.departure_time && (
                        <div style={{ fontSize: 10, color: '#64748b' }}>
                          {seg.departure_time.substring(0, 5)}
                        </div>
                      )}
                      {seg.arrival_time && (
                        <div style={{ fontSize: 10, color: modeColor, fontWeight: 600 }}>
                          {seg.arrival_time.substring(0, 5)}
                        </div>
                      )}
                    </div>
                  </div>

                  <div style={{
                    display: 'flex', gap: 12, marginTop: 6,
                    fontSize: 10, color: '#64748b', alignItems: 'center',
                  }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                      <span className="material-symbols-outlined" style={{ fontSize: 12 }}>schedule</span>
                      {Math.round(seg.duration_minutes)} min
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                      <span className="material-symbols-outlined" style={{ fontSize: 12 }}>straighten</span>
                      {seg.distance_km.toFixed(2)} km
                    </span>
                    {seg.fare > 0 && (
                      <span style={{ color: '#fbbf24', display: 'flex', alignItems: 'center', gap: 3 }}>
                        <span className="material-symbols-outlined" style={{ fontSize: 12 }}>payments</span>
                        {formatRupees(seg.fare)}
                      </span>
                    )}
                    {seg.instructions && (
                      <span style={{
                        color: '#64748b', fontSize: 9,
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 120,
                      }}>
                        {seg.instructions}
                      </span>
                    )}
                  </div>

                  {/* Boarding stop info */}
                  {!isWalk && seg.boarding_stop && (
                    <div style={{ fontSize: 9, color: '#22c55e', marginTop: 4, display: 'flex', alignItems: 'center', gap: 3 }}>
                      <span className="material-symbols-outlined" style={{ fontSize: 10 }}>trip_origin</span>
                      Board at {seg.boarding_stop}
                    </div>
                  )}

                  {/* Alighting stop info */}
                  {!isWalk && seg.alighting_stop && (
                    <div style={{ fontSize: 9, color: '#ef4444', marginTop: 1, display: 'flex', alignItems: 'center', gap: 3 }}>
                      <span className="material-symbols-outlined" style={{ fontSize: 10 }}>location_on</span>
                      Alight at {seg.alighting_stop}
                    </div>
                  )}

                  {/* Intermediate stops */}
                  {!isWalk && seg.intermediate_stops && seg.intermediate_stops.length > 0 && (
                    <div style={{ marginTop: 4 }}>
                      <button
                        onClick={(e) => { e.stopPropagation(); setExpandedIntermediate(!expandedIntermediate) }}
                        style={{
                          background: 'none', border: 'none', color: '#64748b',
                          cursor: 'pointer', fontSize: 9, padding: 0,
                          display: 'flex', alignItems: 'center', gap: 3,
                        }}
                        aria-label={`${seg.intermediate_stops.length} intermediate stops`}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 10 }}>
                          {expandedIntermediate ? 'expand_less' : 'expand_more'}
                        </span>
                        {seg.intermediate_stops.length} stop{seg.intermediate_stops.length !== 1 ? 's' : ''} via
                      </button>
                      {expandedIntermediate && (
                        <div style={{
                          display: 'flex', flexDirection: 'column', gap: 1,
                          marginTop: 3, padding: '4px 6px',
                          background: '#0f172a', borderRadius: 4,
                        }}>
                          <div style={{ fontSize: 8, color: '#22c55e', display: 'flex', alignItems: 'center', gap: 2 }}>
                            <span className="material-symbols-outlined" style={{ fontSize: 8 }}>trip_origin</span>
                            {seg.from_name} (board)
                          </div>
                          {seg.intermediate_stops.map((is, ii) => (
                            <div key={ii} style={{
                              fontSize: 8, color: '#64748b',
                              display: 'flex', alignItems: 'center', gap: 3,
                            }}>
                              <span className="material-symbols-outlined" style={{ fontSize: 8 }}>stop</span>
                              {is}
                            </div>
                          ))}
                          <div style={{ fontSize: 8, color: '#ef4444', display: 'flex', alignItems: 'center', gap: 2 }}>
                            <span className="material-symbols-outlined" style={{ fontSize: 8 }}>location_on</span>
                            {seg.alighting_stop || seg.to_name} (alight)
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Expanded detail */}
                  {isExpanded && (
                    <div style={{
                      marginTop: 8, padding: 8, background: '#0f172a',
                      borderRadius: 6, fontSize: 10, color: '#94a3b8',
                      border: '1px solid #1e293b',
                      lineHeight: 1.6,
                    }}>
                      {seg.instructions && <div><span className="material-symbols-outlined" style={{ fontSize: 12, verticalAlign: 'middle', marginRight: 4 }}>info</span>{seg.instructions}</div>}
                      {seg.distance_km > 0 && <div>Distance: {seg.distance_km.toFixed(2)} km · Duration: {Math.round(seg.duration_minutes)} min</div>}
                    </div>
                  )}
                </div>

                {!isLast && (
                  <div style={{
                    position: 'absolute', left: -30, bottom: -14,
                    fontSize: 8, color: '#475569',
                    background: '#0f172a', padding: '0 4px',
                    zIndex: 1,
                  }}>
                    <span className="material-symbols-outlined" style={{ fontSize: 10, verticalAlign: 'middle' }}>arrow_downward</span>
                  </div>
                )}
              </div>
            )
          })}
        </div>

        {/* Score badges */}
        {route.scores && (
          <div style={{
            display: 'flex', gap: 8, marginTop: 12,
            padding: '8px 12px',
            background: '#1a2332', borderRadius: 8,
            border: '1px solid #1e293b',
          }}>
            <ScoreBadge label="Time" value={route.scores.time_efficiency} />
            <ScoreBadge label="Cost" value={route.scores.cost_efficiency} />
            <ScoreBadge label="Walk" value={route.scores.walking_preference} />
            <ScoreBadge label="Comfort" value={route.scores.transfer_comfort} />
          </div>
        )}

        {/* Overall score */}
        {route.scores && (
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
            marginTop: 8, fontSize: 10, color: '#64748b',
          }}>
            <span>Overall</span>
            <span style={{
              fontSize: 16, fontWeight: 800,
              color: getScoreColor(route.scores.overall),
            }}>
              {Math.round(route.scores.overall)}%
            </span>
          </div>
        )}

        {/* Action buttons */}
        <div style={{ display: 'flex', gap: 8, marginTop: 16, marginBottom: 8 }}>
          {trackingActive ? (
            <>
              <button onClick={onNextJourneyStep} style={{
                flex: 1, padding: '10px',
                background: trackingActive && currentJourneyStep !== undefined && currentJourneyStep >= route.segments.length - 1 ? '#22c55e' : '#7c3aed',
                border: 'none',
                color: '#fff', borderRadius: 10,
                cursor: 'pointer', fontSize: 13, fontWeight: 600,
                display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
                transition: 'all 0.15s',
              }}>
                <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                  {trackingActive && currentJourneyStep !== undefined && currentJourneyStep >= route.segments.length - 1 ? 'check' : 'arrow_forward'}
                </span>
                {trackingActive && currentJourneyStep !== undefined && currentJourneyStep >= route.segments.length - 1 ? 'Complete Journey' : 'Next Segment'}
              </button>
              <div style={{
                fontSize: 10, color: '#94a3b8',
                display: 'flex', alignItems: 'center', gap: 4,
                padding: '0 4px',
              }}>
                <span className="material-symbols-outlined" style={{ fontSize: 14 }}>pin_drop</span>
                <span>Step {currentJourneyStep !== undefined ? currentJourneyStep + 1 : 0}/{route.segments.length}</span>
              </div>
            </>
          ) : (
            onStartJourney && (
              <button onClick={onStartJourney} style={{
                flex: 1, padding: '10px',
                background: '#7c3aed', border: 'none',
                color: '#fff', borderRadius: 10,
                cursor: 'pointer', fontSize: 13, fontWeight: 600,
                display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
                transition: 'all 0.15s',
              }}>
                <span className="material-symbols-outlined" style={{ fontSize: 16 }}>play_arrow</span>
                Start Journey
              </button>
            )
          )}
        </div>
      </div>
    </div>
  )
})

export default JourneyDetails

const ScoreBadge = React.memo(function ScoreBadge({ label, value }: { label: string; value: number }) {
  const color = getScoreColor(value)
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 4, fontSize: 9,
      background: `${color}15`, padding: '4px 10px', borderRadius: 6,
      border: `1px solid ${color}30`,
    }}>
      <span style={{ color: '#94a3b8' }}>{label}</span>
      <span style={{ color, fontWeight: 700, fontSize: 11 }}>{Math.round(value)}%</span>
    </div>
  )
})
