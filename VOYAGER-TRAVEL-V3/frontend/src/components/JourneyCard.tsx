import React, { useMemo } from 'react'
import type { RouteV2 } from '../types'
import { getModeIconName, getModeColor, formatDuration, formatRupees, getScoreColor } from '../utils/helpers'

interface JourneyCardProps {
  route: RouteV2
  isSelected: boolean
  isRecommended: boolean
  onSelect: () => void
  arrivalTime?: string
}

const JourneyCard = React.memo(function JourneyCard({ route, isSelected, isRecommended, onSelect, arrivalTime }: JourneyCardProps) {
  const uniqueModes = useMemo(() => {
    const seen = new Set<string>()
    return route.segments.filter(s => {
      if (seen.has(s.type)) return false
      seen.add(s.type)
      return true
    })
  }, [route.segments])

  const overallColor = route.scores ? getScoreColor(route.scores.overall) : '#94a3b8'

  return (
    <div
      onClick={onSelect}
      role="button"
      tabIndex={0}
      aria-label={`${route.strategy} route, ${formatDuration(route.summary.total_duration_minutes)}`}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') onSelect() }}
      style={{
        padding: '10px 14px',
        background: isSelected ? '#1a2332' : '#0f172a',
        borderRadius: 12,
        cursor: 'pointer',
        border: `2px solid ${isSelected ? '#7c3aed' : isRecommended ? `${overallColor}60` : '#1e293b'}`,
        transition: 'all 0.2s',
        minWidth: 220,
        flexShrink: 0,
        position: 'relative',
        userSelect: 'none',
      }}
    >
      {isSelected && (
        <div style={{
          position: 'absolute', top: -6, right: -6,
          background: '#7c3aed', color: '#fff',
          borderRadius: '50%', width: 20, height: 20,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 11, fontWeight: 700,
          boxShadow: '0 2px 8px rgba(124,58,237,0.4)',
        }}>
          <span className="material-symbols-outlined" style={{ fontSize: 12 }}>check</span>
        </div>
      )}

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 6 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span className="material-symbols-outlined" style={{
            fontSize: 16, color: isRecommended ? '#22c55e' : '#94a3b8',
          }}>
            {isRecommended ? 'star' : 'route'}
          </span>
          <span style={{ fontSize: 12, fontWeight: 700, color: '#e2e8f0' }}>
            {route.strategy}
          </span>
          {isRecommended && (
            <span style={{
              fontSize: 8, fontWeight: 600,
              background: '#22c55e20', color: '#22c55e',
              padding: '1px 6px', borderRadius: 4,
              border: '1px solid #22c55e40',
            }}>
              Best
            </span>
          )}
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: 15, fontWeight: 800, color: '#fbbf24' }}>
            {formatRupees(route.summary.total_fare)}
          </div>
          {arrivalTime && (
            <div style={{ fontSize: 9, color: '#64748b', marginTop: 1 }}>
              Arr {formatArrival(arrivalTime)}
            </div>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', gap: 6, alignItems: 'center', marginBottom: 6 }}>
        {uniqueModes.map((s, i) => (
          <span key={i} className="material-symbols-outlined" style={{
            fontSize: 14, color: getModeColor(s.type),
          }}>
            {getModeIconName(s.type)}
          </span>
        ))}
        <span style={{ fontSize: 11, color: '#e2e8f0', fontWeight: 600, marginLeft: 4 }}>
          {formatDuration(route.summary.total_duration_minutes)}
        </span>
      </div>

      <div style={{ display: 'flex', gap: 8, fontSize: 9, color: '#64748b', flexWrap: 'wrap' }}>
        {route.summary.transfers > 0 && (
          <span style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 10 }}>transfer_within_a_station</span>
            {route.summary.transfers} transfer{route.summary.transfers !== 1 ? 's' : ''}
          </span>
        )}
        {route.summary.total_walking_km > 0 && (
          <span style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 10 }}>directions_walk</span>
            {route.summary.total_walking_km.toFixed(1)} km
          </span>
        )}
        <span style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 10 }}>straighten</span>
          {route.summary.total_distance_km.toFixed(1)} km
        </span>
      </div>

      {route.scores && (
        <div style={{
          marginTop: 6, paddingTop: 6, borderTop: '1px solid #1e293b',
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        }}>
          <span style={{ fontSize: 8, color: '#64748b' }}>Confidence</span>
          <span style={{
            fontSize: 13, fontWeight: 800,
            color: overallColor,
          }}>
            {Math.round(route.scores.overall)}%
          </span>
        </div>
      )}
    </div>
  )
})

export default JourneyCard

function formatArrival(time: string): string {
  return time.length >= 5 ? time.substring(0, 5) : time
}
