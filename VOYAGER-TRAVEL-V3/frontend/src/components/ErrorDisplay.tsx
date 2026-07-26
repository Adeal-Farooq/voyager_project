interface ErrorDisplayProps {
  type: 'no_routes' | 'no_stops' | 'unavailable' | 'network' | 'expired' | 'error'
  message?: string
  onRetry?: () => void
  onClose?: () => void
}

const ERROR_CONFIG: Record<string, { icon: string; defaultMessage: string }> = {
  no_routes: { icon: 'search_off', defaultMessage: 'No routes found between these locations. Try different locations or travel mode.' },
  no_stops: { icon: 'directions_off', defaultMessage: 'No nearby stops found. Try a different location.' },
  unavailable: { icon: 'cloud_off', defaultMessage: 'Backend is currently unavailable. Please try again later.' },
  network: { icon: 'wifi_off', defaultMessage: 'Network error. Check your connection and try again.' },
  expired: { icon: 'timer_off', defaultMessage: 'This journey has expired. Please search again.' },
  error: { icon: 'error', defaultMessage: 'Something went wrong. Please try again.' },
}

export default function ErrorDisplay({ type, message, onRetry, onClose }: ErrorDisplayProps) {
  const config = ERROR_CONFIG[type] || ERROR_CONFIG.error

  return (
    <div style={{
      padding: 24, textAlign: 'center',
      display: 'flex', flexDirection: 'column',
      alignItems: 'center', gap: 8,
    }}>
      <span className="material-symbols-outlined" style={{
        fontSize: 40, color: '#64748b', display: 'block',
      }}>
        {config.icon}
      </span>
      <div style={{ color: '#94a3b8', fontSize: 13, maxWidth: 300, lineHeight: 1.5 }}>
        {message || config.defaultMessage}
      </div>
      <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
        {onRetry && (
          <button
            onClick={onRetry}
            style={{
              padding: '8px 20px',
              background: '#7c3aed',
              border: 'none',
              color: '#fff',
              borderRadius: 8,
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              gap: 4,
            }}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 14 }}>refresh</span>
            Try Again
          </button>
        )}
        {onClose && (
          <button
            onClick={onClose}
            style={{
              padding: '8px 20px',
              background: '#1e293b',
              border: 'none',
              color: '#94a3b8',
              borderRadius: 8,
              cursor: 'pointer',
              fontSize: 12,
            }}
          >
            Close
          </button>
        )}
      </div>
    </div>
  )
}
