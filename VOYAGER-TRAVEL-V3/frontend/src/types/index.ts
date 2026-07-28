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

export interface TripPlace {
  id: string
  name: string
  category: string
  description: string
  lat: number
  lng: number
  visit_duration_minutes: number
  entry_fee_per_person: number
  rating: number
  review_count: number
  best_times: string[]
  crowd_info: Record<string, string>
  opening_hours?: Record<string, string>
  tags: string[]
  family_friendly: boolean
  physically_demanding: boolean
  accessibility_notes?: string
  address?: string
  image_url?: string
  avg_food_cost_nearby: number
  price_tier: string
  why_recommended: string
}

export interface TripPlaceVisit {
  place: TripPlace
  order: number
  start_time: string
  end_time: string
  visit_duration_minutes: number
  entry_cost_total: number
  food_cost_estimate: number
}

export interface TripTransportSegment {
  from_name: string
  to_name: string
  mode: string
  duration_minutes: number
  fare: number
  route_details?: string | null
  polyline: number[][]
  distance_km: number
}

export interface TripItineraryDay {
  day_number: number
  date?: string | null
  places: TripPlaceVisit[]
  transport_segments: TripTransportSegment[]
  total_visit_minutes: number
  total_transport_minutes: number
  total_buffer_minutes: number
  total_cost: number
  cluster_center_lat: number
  cluster_center_lng: number
}

export interface TripBudgetCategory {
  allocated: number
  spent: number
  remaining: number
}

export interface TripBudgetBreakdown {
  total_budget: number
  total_spent: number
  total_remaining: number
  stay: TripBudgetCategory
  food: TripBudgetCategory
  transport: TripBudgetCategory
  attractions: TripBudgetCategory
  misc: TripBudgetCategory
}

export interface TripStayRecommendation {
  name: string
  lat: number
  lng: number
  cost_per_night: number
  total_cost: number
  avg_daily_travel_distance_km: number
  nights: number
  notes: string
}

export interface TripSummary {
  total_places: number
  total_sightseeing_minutes: number
  total_transport_minutes: number
  total_cost: number
  budget_utilization_pct: number
  top_recommendation: string
  stay?: TripStayRecommendation | null
}

export interface TripPlanResponse {
  status: string
  days: TripItineraryDay[]
  budget: TripBudgetBreakdown
  summary: TripSummary
  message: string
}

export type TripPlanRequest = {
  destination: string
  start_date?: string | null
  end_date?: string | null
  num_days: number
  flexible_dates: boolean
  group_size: number
  group_type: string
  budget: number
  budget_is_per_person: boolean
  budget_split?: Record<string, number> | null
  interests: string[]
  pace: string
}

export const INTEREST_OPTIONS = [
  { value: 'nature', label: 'Nature & Scenery', icon: 'forest' },
  { value: 'history', label: 'History & Heritage', icon: 'account_balance' },
  { value: 'food', label: 'Food & Local Cuisine', icon: 'restaurant' },
  { value: 'adventure', label: 'Adventure & Outdoor', icon: 'hiking' },
  { value: 'shopping', label: 'Shopping', icon: 'shopping_bag' },
  { value: 'nightlife', label: 'Nightlife', icon: 'nightlife' },
  { value: 'relaxation', label: 'Relaxation / Wellness', icon: 'spa' },
  { value: 'photography', label: 'Photography Spots', icon: 'photo_camera' },
  { value: 'religious', label: 'Religious / Spiritual', icon: 'temple_hindu' },
  { value: 'museums', label: 'Museums & Art', icon: 'museum' },
  { value: 'offbeat', label: 'Offbeat / Hidden Gems', icon: 'explore' },
]

export const GROUP_TYPES = [
  { value: 'solo', label: 'Solo', icon: 'person' },
  { value: 'couple', label: 'Couple', icon: 'favorite' },
  { value: 'friends', label: 'Friends', icon: 'groups' },
  { value: 'family_with_kids', label: 'Family with kids', icon: 'family_restroom' },
  { value: 'family_without_kids', label: 'Family without kids', icon: 'family_history' },
  { value: 'seniors', label: 'Senior citizens', icon: 'elderly' },
]

export const PACE_OPTIONS = [
  { value: 'relaxed', label: 'Relaxed', description: '2-3 places/day, more buffer time', icon: 'slow_motion_video' },
  { value: 'balanced', label: 'Balanced', description: '3-4 places/day', icon: 'speed' },
  { value: 'packed', label: 'Packed', description: '5+ places/day, minimal buffer', icon: 'rocket_launch' },
]
