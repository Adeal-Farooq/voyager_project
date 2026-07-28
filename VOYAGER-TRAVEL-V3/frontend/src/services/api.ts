import axios from 'axios'
import type { SearchResponse, NearbyResponse, RoutePlanV2Response, RidePriceResponse, EnrichSingleResponse, AllSegmentsResponse, TripPlanResponse, TripPlanRequest } from '../types'
import type { PlaceResult } from '../types'

const api = axios.create({
  baseURL: '/api',
  timeout: 120000,
})

export async function searchPlaces(q: string, lat?: number, lng?: number, signal?: AbortSignal): Promise<SearchResponse> {
  const params: any = { q }
  if (lat !== undefined) params.lat = lat
  if (lng !== undefined) params.lng = lng
  const { data } = await api.get<SearchResponse>('/search/places', { params, signal })
  return data
}

export async function getNearbyPlaces(
  lat: number,
  lng: number,
  radiusKm: number = 2,
  placeType?: string
): Promise<NearbyResponse> {
  const params: any = { lat, lng, radius_km: radiusKm }
  if (placeType) params.place_type = placeType
  const { data } = await api.get<NearbyResponse>('/search/nearby', { params })
  return data
}

export async function getSuggestions(q: string): Promise<string[]> {
  const { data } = await api.get('/search/suggestions', { params: { q } })
  return data.suggestions || []
}

export async function planRoute(params: {
  source_lat: number
  source_lng: number
  dest_lat: number
  dest_lng: number
  group_size?: number
  budget?: number
}): Promise<RoutePlanV2Response> {
  const { data } = await api.post<RoutePlanV2Response>('/routes/plan', params)
  return data
}

export async function getRidePrices(source: string, destination: string): Promise<RidePriceResponse> {
  const { data } = await api.get<RidePriceResponse>('/search/ride-prices', { params: { source, destination } })
  return data
}

export async function enrichPlace(place: PlaceResult): Promise<EnrichSingleResponse> {
  const { data } = await api.post<EnrichSingleResponse>('/search/enrich-place', {
    name: place.name,
    lat: place.lat,
    lng: place.lng,
    place_type: place.place_type,
    address: place.address,
  })
  return data
}

export async function planTrip(request: TripPlanRequest): Promise<TripPlanResponse> {
  const { data } = await api.post<TripPlanResponse>('/trip/plan', request)
  return data
}

export async function getTripDestinationSuggestions(climate?: string, maxDistance?: number, theme?: string): Promise<{ suggestions: { name: string; lat: number; lng: number; reason: string }[] }> {
  const params: any = {}
  if (climate) params.climate = climate
  if (maxDistance) params.max_distance = maxDistance
  if (theme) params.theme = theme
  const { data } = await api.get('/trip/destination-suggestions', { params })
  return data
}

export async function getAllSegments(
  fromLat: number, fromLng: number, fromName: string,
  destLat: number, destLng: number, destName: string,
  groupSize: number = 1, budget?: number, maxDepth: number = 3
): Promise<AllSegmentsResponse> {
  const params: any = {
    from_lat: fromLat, from_lng: fromLng, from_name: fromName,
    dest_lat: destLat, dest_lng: destLng, dest_name: destName,
    group_size: groupSize, max_depth: maxDepth,
  }
  if (budget !== undefined) params.budget = budget
  const { data } = await api.get<AllSegmentsResponse>('/routes/all-segments', { params })
  return data
}

export default api
