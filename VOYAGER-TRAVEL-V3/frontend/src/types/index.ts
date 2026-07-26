export interface PlaceResult {
  name: string
  address?: string
  lat: number
  lng: number
  place_type: string
  reliability_score?: number
  rating?: number
  review_summary?: string
  price_info?: string
  is_recommended: boolean
  distance_km?: number
  image_url?: string
  hotel_prices?: HotelPriceInfo
  reviews?: PlaceReview[]
  review_source?: string
}

export interface HotelPriceInfo {
  min_price: number
  max_price: number
  avg_price: number
  currency: string
  source: string
  review_score?: number
  brief_summary?: string
}

export interface RidePrice {
  provider: string
  mode: string
  price: number
  eta_minutes: number
  note?: string
  source?: string
}

export interface RidePriceResponse {
  status: string
  source: string
  destination: string
  prices: RidePrice[]
}

export interface SearchResponse {
  status: string
  results: PlaceResult[]
  total: number
}

export interface NearbyResponse {
  status: string
  center: { lat: number; lng: number }
  radius_km: number
  results: PlaceResult[]
  total: number
}

export interface MetroStation {
  name: string
  line: string
  lat: number
  lng: number
  distance_from_prev_km?: number
}

export type AppMode = 'search' | 'atob' | 'trip'

export interface PlaceReview {
  user: string
  rating: number
  text: string
  date: string
}

export interface EnrichSingleResponse {
  status: string
  place: PlaceResult
}

export interface NewsItem {
  title: string
  description: string
  impact: 'positive' | 'negative' | 'info'
  source: string
  timestamp: string
  lat?: number
  lng?: number
}

export interface MapRouteGeometry {
  type: 'route' | 'segment' | 'hover' | 'stop'
  coordinates: [number, number][]
  color: string
  weight?: number
  dashArray?: string
  label?: string
}

export interface RouteV2Segment {
  type: string
  from_name: string
  to_name: string
  from_lat: number
  from_lng: number
  to_lat: number
  to_lng: number
  distance_km: number
  duration_minutes: number
  fare: number
  departure_time: string
  arrival_time: string
  polyline: number[][]
  route_number?: string | null
  boarding_stop?: string | null
  alighting_stop?: string | null
  instructions?: string | null
  intermediate_stops: string[]
}

export interface RouteV2Summary {
  total_fare: number
  total_duration_minutes: number
  total_distance_km: number
  total_walking_km: number
  total_waiting_minutes: number
  transfers: number
  gtfs_validated: boolean
}

export interface RouteV2Scores {
  overall: number
  time_efficiency: number
  cost_efficiency: number
  walking_preference: number
  transfer_comfort: number
  confidence_score?: number
  reliability_score?: number
}

export interface RouteV2 {
  strategy: string
  segments: RouteV2Segment[]
  summary: RouteV2Summary
  scores: RouteV2Scores
  validation_message: string
  recommendation_reason?: string
  journey_type?: string
}

export interface RoutePlanV2Response {
  status: string
  routes: RouteV2[]
  total_alternatives: number
  from_name: string
  from_lat: number
  from_lng: number
  to_name: string
  to_lat: number
  to_lng: number
  generated_at: string
}

export interface NavTab {
  key: AppMode
  label: string
  icon: string
}

export interface SegmentStepOption {
  mode: string
  label?: string
  icon?: string
  from: string
  to: string
  distance_km: number
  duration_minutes: number
  fare: number
  per_person?: number
  group_capacity?: number
  path?: number[][]
  arrives_at_stop?: boolean
  from_lat?: number
  from_lng?: number
  to_lat?: number
  to_lng?: number
}

export interface SegmentStopInfo {
  name: string
  lat: number
  lng: number
  type: string
  distance_km?: number
}

export interface AllSegmentsResponse {
  status: string
  data: {
    source: { lat: number; lng: number; name: string }
    dest: { lat: number; lng: number; name: string }
    segments: AllSegment[]
    total_segments: number
  }
}

export interface AllSegment {
  segment_index: number
  type: string
  from: { name: string; lat: number; lng: number }
  direct_options: SegmentStepOption[]
  destinations: SegmentDestination[]
}

export interface SegmentDestination {
  stop: SegmentStopInfo
  distance_from_current: number
  reach_options: SegmentStepOption[]
  transit_options: TransitOption[]
  all_buses?: Record<string, string[]>
}

export interface TransitOption extends SegmentStepOption {
  route_number?: string
  bus_times?: { departure_time: string; route: string }[]
  transit_type?: string
  departure_time?: string
  arrival_time?: string
  final_options: SegmentStepOption[]
  next_transit?: TransitOption[]
  next_segment_index?: number
  needs_next_segment?: boolean
  dropoff_walk_min?: number
  dropoff_to_dest_km?: number
}
