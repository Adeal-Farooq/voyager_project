export function getModeIconName(mode: string): string {
  const map: Record<string, string> = {
    walk: 'directions_walk',
    bus: 'directions_bus',
    metro: 'subway',
    train: 'train',
    cab: 'local_taxi',
    auto: 'local_taxi',
    bike: 'pedal_bike',
    transfer_walk: 'sync_alt',
    dest_walk: 'directions_walk',
  }
  return map[mode] || 'directions_transit'
}

export function getModeLabel(mode: string): string {
  const labels: Record<string, string> = {
    walk: 'Walk',
    bus: 'Bus',
    metro: 'Metro',
    train: 'Train',
    cab: 'Cab',
    auto: 'Auto',
    bike: 'Bike',
    transfer_walk: 'Transfer Walk',
    dest_walk: 'Walk to Destination',
  }
  return labels[mode] || mode
}

export function getModeColor(mode: string): string {
  const colors: Record<string, string> = {
    walk: '#22c55e',
    bus: '#3b82f6',
    metro: '#a855f7',
    train: '#f97316',
    cab: '#eab308',
    auto: '#f59e0b',
    bike: '#8b5cf6',
    transfer_walk: '#22c55e',
    dest_walk: '#22c55e',
  }
  return colors[mode] || '#94a3b8'
}

export function formatDuration(minutes: number): string {
  if (!minutes || minutes < 0) return '0 min'
  if (minutes < 60) return `${Math.round(minutes)} min`
  const hours = Math.floor(minutes / 60)
  const mins = Math.round(minutes % 60)
  return `${hours}h ${mins}m`
}

export function formatRupees(amount: number): string {
  if (!amount && amount !== 0) return '₹0'
  return `₹${Math.round(amount)}`
}

export function getScoreColor(score: number): string {
  if (score >= 80) return '#22c55e'
  if (score >= 60) return '#eab308'
  if (score >= 40) return '#f97316'
  return '#ef4444'
}

export function getModeIcon(mode: string): string {
  const icons: Record<string, string> = {
    walk: '\u{1F6B6}',
    bus: '\u{1F68C}',
    metro: '\u{1F687}',
    train: '\u{1F686}',
    cab: '\u{1F695}',
    auto: '\u{1F6FA}',
    bike: '\u{1F6CD}',
  }
  return icons[mode] || '\u{1F4CD}'
}

export function getPlaceIconName(placeType: string): string {
  const map: Record<string, string> = {
    mall: 'local_mall',
    hospital: 'local_hospital',
    clinic: 'local_hospital',
    airport: 'flight',
    railway_station: 'train',
    bus_stop: 'directions_bus',
    bus_stand: 'directions_bus',
    park: 'park',
    it_hub: 'business_center',
    metro_station: 'subway',
    atm: 'account_balance',
    bank: 'account_balance',
    restaurant: 'restaurant',
    cafe: 'local_cafe',
    hotel: 'hotel',
    lodge: 'lodging',
    temple: 'temple_hindu',
    mosque: 'mosque',
    church: 'church',
    school: 'school',
    college: 'school',
    university: 'school',
    petrol_pump: 'local_gas_station',
    charging_station: 'ev_station',
    police_station: 'local_police',
    pharmacy: 'local_pharmacy',
    supermarket: 'local_grocery_store',
    gym: 'fitness_center',
    library: 'local_library',
    cinema: 'theater_comedy',
    post_office: 'mark_as_unread',
  }
  return map[placeType] || 'location_on'
}

export function getPinColor(isRecommended: boolean, score?: number): string {
  if (score !== undefined) {
    if (score >= 80) return '#22c55e'
    if (score >= 60) return '#eab308'
    return '#ef4444'
  }
  return isRecommended ? '#22c55e' : '#ef4444'
}
