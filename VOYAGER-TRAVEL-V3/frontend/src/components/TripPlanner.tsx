import { useState, useCallback, useMemo } from 'react'
import { planTrip, getTripDestinationSuggestions, planRoute } from '../services/api'
import type { TripPlanRequest, TripPlanResponse, TripItineraryDay, TripPlaceVisit, TripTransportSegment, TripPlace } from '../types'
import { INTEREST_OPTIONS, GROUP_TYPES, PACE_OPTIONS } from '../types'

const DEFAULT_BUDGET_SPLIT = { stay: 35, food: 25, transport: 15, attractions: 20, misc: 5 }

type Step = 1 | 2 | 3 | 4 | 5 | 6 | 7

export default function TripPlanner() {
  const [step, setStep] = useState<Step>(1)

  const [destination, setDestination] = useState('')
  const [suggestMode, setSuggestMode] = useState(false)
  const [destinationSuggestions, setDestinationSuggestions] = useState<{ name: string; lat: number; lng: number; reason: string }[]>([])
  const [suggestClimate, setSuggestClimate] = useState('')
  const [suggestTheme, setSuggestTheme] = useState('')

  const [flexibleDates, setFlexibleDates] = useState(false)
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [numDays, setNumDays] = useState(3)

  const [groupSize, setGroupSize] = useState(2)
  const [groupType, setGroupType] = useState('friends')

  const [budget, setBudget] = useState(10000)
  const [budgetPerPerson, setBudgetPerPerson] = useState(false)
  const [customBudgetSplit, setCustomBudgetSplit] = useState(false)
  const [budgetSplit, setBudgetSplit] = useState({ ...DEFAULT_BUDGET_SPLIT })

  const [interests, setInterests] = useState<string[]>([])

  const [pace, setPace] = useState('balanced')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<TripPlanResponse | null>(null)
  const [showBudgetSplitter, setShowBudgetSplitter] = useState(false)
  const [selectedDay, setSelectedDay] = useState(0)
  const [customPlaceInput, setCustomPlaceInput] = useState('')
  const [showItinerary, setShowItinerary] = useState(false)

  const toggleInterest = useCallback((val: string) => {
    setInterests(prev => prev.includes(val) ? prev.filter(v => v !== val) : [...prev, val])
  }, [])

  const handleSuggestDestinations = useCallback(async () => {
    try {
      const res = await getTripDestinationSuggestions(suggestClimate, 200, suggestTheme)
      setDestinationSuggestions(res.suggestions || [])
    } catch {
      setDestinationSuggestions([
        { name: 'Mysuru', lat: 12.2958, lng: 76.6394, reason: 'Heritage city with palaces, temples, and gardens.' },
        { name: 'Coorg', lat: 12.4244, lng: 75.7386, reason: 'Misty coffee plantations and lush green hills.' },
        { name: 'Chikmagalur', lat: 13.3161, lng: 75.7740, reason: 'Scenic hill station with trekking trails.' },
      ])
    }
  }, [suggestClimate, suggestTheme])

  const handleGenerateTrip = useCallback(async () => {
    if (!destination.trim()) { setError('Please enter a destination'); return }
    if (interests.length === 0) { setError('Please select at least one interest'); return }
    setLoading(true)
    setError('')
    try {
      const request: TripPlanRequest = {
        destination: destination.trim(),
        start_date: flexibleDates ? null : startDate || null,
        end_date: flexibleDates ? null : endDate || null,
        num_days: numDays,
        flexible_dates: flexibleDates,
        group_size: groupSize,
        group_type: groupType,
        budget: budget,
        budget_is_per_person: budgetPerPerson,
        budget_split: customBudgetSplit ? Object.fromEntries(Object.entries(budgetSplit).map(([k, v]) => [k, v / 100])) : null,
        interests: interests,
        pace: pace,
      }
      const res = await planTrip(request)
      if (res.status === 'success') {
        setResult(res)
        setShowItinerary(true)
        setStep(7)
      } else {
        setError('Failed to generate trip plan. Please try again.')
      }
    } catch (err: any) {
      console.error('Trip generation failed:', err)
      console.error('Response data:', err?.response?.data)
      console.error('Status:', err?.response?.status)
      const detail = err?.response?.data?.message || err?.response?.data?.detail || err?.message || 'Unknown error'
      setError(`Failed to generate trip plan: ${detail}`)
    }
    setLoading(false)
  }, [destination, flexibleDates, startDate, endDate, numDays, groupSize, groupType, budget, budgetPerPerson, customBudgetSplit, budgetSplit, interests, pace])

  const stepSummary = useMemo(() => {
    const items: { label: string; value: string; onEdit: () => void }[] = []
    items.push({ label: 'Destination', value: destination || 'Not set', onEdit: () => setStep(1) })
    items.push({ label: 'Duration', value: flexibleDates ? `${numDays} days (flexible)` : `${startDate || '?'} → ${endDate || '?'}`, onEdit: () => setStep(2) })
    items.push({ label: 'Group', value: `${groupSize} × ${GROUP_TYPES.find(g => g.value === groupType)?.label || groupType}`, onEdit: () => setStep(3) })
    items.push({ label: 'Budget', value: `₹${budget}${budgetPerPerson ? '/person' : ''}`, onEdit: () => setStep(4) })
    items.push({ label: 'Interests', value: interests.map(i => INTEREST_OPTIONS.find(o => o.value === i)?.label || i).join(', ') || 'None', onEdit: () => setStep(5) })
    items.push({ label: 'Pace', value: PACE_OPTIONS.find(p => p.value === pace)?.label || pace, onEdit: () => setStep(6) })
    return items
  }, [destination, flexibleDates, numDays, startDate, endDate, groupSize, groupType, budget, budgetPerPerson, interests, pace])

  if (showItinerary && result) {
    return <ItineraryView result={result} onBack={() => setShowItinerary(false)} selectedDay={selectedDay} onSelectDay={setSelectedDay} />
  }

  return (
    <div>
      <div style={{ marginBottom: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
          <span className="material-symbols-outlined" style={{ color: 'var(--primary)', fontSize: 22 }}>map</span>
          <span style={{ fontWeight: 600, fontSize: 15 }}>Trip Planner</span>
        </div>
        <p style={{ fontSize: 11, color: 'var(--text-muted)' }}>Step {step} of 7</p>
        <div style={{ display: 'flex', gap: 2, marginTop: 4 }}>
          {[1,2,3,4,5,6,7].map(s => (
            <div key={s} style={{ flex: 1, height: 3, borderRadius: 2, background: s <= step ? 'var(--primary)' : 'var(--outline-variant)' }} />
          ))}
        </div>
      </div>

      {error && (
        <div className="insights-box" style={{ borderLeftColor: 'var(--error)', marginBottom: 8, fontSize: 12 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4, color: 'var(--error)' }}>error</span>
          {error}
        </div>
      )}

      {step >= 2 && step <= 7 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 12, padding: '6px 8px', background: 'var(--surface-container-low)', borderRadius: 'var(--radius-md)', fontSize: 11 }}>
          {stepSummary.map((item, i) => (
            <button key={i} onClick={item.onEdit}
              style={{ background: 'none', border: 'none', cursor: 'pointer', padding: '2px 6px', borderRadius: 'var(--radius-sm)', color: 'var(--text-muted)', fontSize: 11, display: 'flex', alignItems: 'center', gap: 3 }}>
              <span className="material-symbols-outlined" style={{ fontSize: 11 }}>edit</span>
              {item.label}: <strong style={{ color: 'var(--text)' }}>{item.value}</strong>
            </button>
          ))}
        </div>
      )}

      {step === 1 && <Step1Destination
        destination={destination} setDestination={setDestination}
        suggestMode={suggestMode} setSuggestMode={setSuggestMode}
        destinationSuggestions={destinationSuggestions}
        suggestClimate={suggestClimate} setSuggestClimate={setSuggestClimate}
        suggestTheme={suggestTheme} setSuggestTheme={setSuggestTheme}
        handleSuggestDestinations={handleSuggestDestinations}
        onNext={() => setStep(2)} />}

      {step === 2 && <Step2Duration
        flexibleDates={flexibleDates} setFlexibleDates={setFlexibleDates}
        startDate={startDate} setStartDate={setStartDate}
        endDate={endDate} setEndDate={setEndDate}
        numDays={numDays} setNumDays={setNumDays}
        onNext={() => setStep(3)} onBack={() => setStep(1)} />}

      {step === 3 && <Step3Group
        groupSize={groupSize} setGroupSize={setGroupSize}
        groupType={groupType} setGroupType={setGroupType}
        onNext={() => setStep(4)} onBack={() => setStep(2)} />}

      {step === 4 && <Step4Budget
        budget={budget} setBudget={setBudget}
        budgetPerPerson={budgetPerPerson} setBudgetPerPerson={setBudgetPerPerson}
        customBudgetSplit={customBudgetSplit} setCustomBudgetSplit={setCustomBudgetSplit}
        budgetSplit={budgetSplit} setBudgetSplit={setBudgetSplit}
        onNext={() => setStep(5)} onBack={() => setStep(3)} />}

      {step === 5 && <Step5Interests
        interests={interests} toggleInterest={toggleInterest}
        onNext={() => setStep(6)} onBack={() => setStep(4)} />}

      {step === 6 && <Step6Pace
        pace={pace} setPace={setPace}
        onNext={() => setStep(7)} onBack={() => setStep(5)} />}

      {step === 7 && <Step7Summary
        stepSummary={stepSummary}
        loading={loading}
        onGenerate={handleGenerateTrip}
        onBack={() => setStep(6)} />}
    </div>
  )
}

function StepNav({ onBack, onNext, nextLabel = 'Next', nextDisabled = false }: { onBack: () => void; onNext: () => void; nextLabel?: string; nextDisabled?: boolean }) {
  return (
    <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
      <button onClick={onBack} className="search-btn" style={{ flex: 1, background: 'var(--surface-container)' }}>
        <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>arrow_back</span>
        Back
      </button>
      <button onClick={onNext} disabled={nextDisabled} className="go-btn" style={{ flex: 2 }}>
        {nextLabel}
        <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginLeft: 4 }}>arrow_forward</span>
      </button>
    </div>
  )
}

function Step1Destination({ destination, setDestination, suggestMode, setSuggestMode, destinationSuggestions, suggestClimate, setSuggestClimate, suggestTheme, setSuggestTheme, handleSuggestDestinations, onNext }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Where do you want to go?</p>
      <div style={{ display: 'flex', gap: 4, marginBottom: 8 }}>
        <button className={`mode-btn ${!suggestMode ? 'active' : ''}`} onClick={() => setSuggestMode(false)} style={{ flex: 1, fontSize: 11 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 2 }}>edit</span>
          I know where
        </button>
        <button className={`mode-btn ${suggestMode ? 'active' : ''}`} onClick={() => setSuggestMode(true)} style={{ flex: 1, fontSize: 11 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 2 }}>auto_awesome</span>
          Suggest me
        </button>
      </div>

      {!suggestMode ? (
        <div>
          <div className="input-with-icon" style={{ marginBottom: 8 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 16, color: 'var(--text-muted)' }}>location_on</span>
            <input type="text" className="search-input" placeholder="City, region, or landmark..." value={destination} onChange={e => setDestination(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && destination.trim() && onNext()} />
          </div>
          {destination && <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8, padding: '4px 8px', background: 'var(--surface-container-low)', borderRadius: 'var(--radius-sm)' }}>
            <span className="material-symbols-outlined" style={{ fontSize: 12, verticalAlign: 'middle', marginRight: 2 }}>info</span>
            e.g., Bengaluru, Mysuru, Coorg, Hampi
          </div>}
        </div>
      ) : (
        <div>
          <div style={{ marginBottom: 8 }}>
            <label style={{ fontSize: 11, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Preferred climate</label>
            <div className="mode-selector" style={{ display: 'flex', gap: 4 }}>
              {['', 'cool', 'warm', 'rainy'].map(c => (
                <button key={c} className={`mode-btn ${suggestClimate === c ? 'active' : ''}`} onClick={() => setSuggestClimate(c)} style={{ flex: 1, fontSize: 10, padding: '4px 6px' }}>
                  {c || 'Any'}
                </button>
              ))}
            </div>
          </div>
          <div style={{ marginBottom: 8 }}>
            <label style={{ fontSize: 11, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Trip theme</label>
            <div className="mode-selector" style={{ display: 'flex', gap: 4 }}>
              {[{ v: '', l: 'Any' }, { v: 'adventure', l: 'Adventure' }, { v: 'relaxation', l: 'Relaxation' }, { v: 'culture', l: 'Culture' }, { v: 'nature', l: 'Nature' }].map(t => (
                <button key={t.v} className={`mode-btn ${suggestTheme === t.v ? 'active' : ''}`} onClick={() => setSuggestTheme(t.v)} style={{ flex: 1, fontSize: 10, padding: '4px 6px' }}>
                  {t.l}
                </button>
              ))}
            </div>
          </div>
          <button onClick={handleSuggestDestinations} className="nearby-tag" style={{ width: '100%', marginBottom: 8 }}>
            <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>search</span>
            Get Suggestions
          </button>
          {destinationSuggestions.map((s: any, i: number) => (
            <div key={i} className="place-card recommended" style={{ cursor: 'pointer', marginBottom: 6 }} onClick={() => { setDestination(s.name); setSuggestMode(false) }}>
              <div className="place-name">
                <span className="material-symbols-outlined" style={{ fontSize: 16, marginRight: 4, color: 'var(--primary)' }}>location_on</span>
                {s.name}
              </div>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{s.reason}</div>
            </div>
          ))}
        </div>
      )}

      <StepNav onBack={() => {}} onNext={onNext} nextDisabled={!destination.trim()} />
    </div>
  )
}

function Step2Duration({ flexibleDates, setFlexibleDates, startDate, setStartDate, endDate, setEndDate, numDays, setNumDays, onNext, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Trip Duration</p>
      <div style={{ display: 'flex', gap: 4, marginBottom: 12 }}>
        <button className={`mode-btn ${!flexibleDates ? 'active' : ''}`} onClick={() => setFlexibleDates(false)} style={{ flex: 1, fontSize: 11 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 2 }}>calendar_month</span>
          Fixed dates
        </button>
        <button className={`mode-btn ${flexibleDates ? 'active' : ''}`} onClick={() => setFlexibleDates(true)} style={{ flex: 1, fontSize: 11 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 2 }}>date_range</span>
          Just days
        </button>
      </div>

      {flexibleDates ? (
        <div>
          <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Number of days</label>
          <div style={{ display: 'flex', gap: 4 }}>
            {[1,2,3,4,5,6,7].map(n => (
              <button key={n} className={`mode-btn ${numDays === n ? 'active' : ''}`} onClick={() => setNumDays(n)} style={{ flex: 1, padding: '6px 0', fontSize: 12 }}>
                {n}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div>
          <div style={{ marginBottom: 8 }}>
            <label style={{ fontSize: 11, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Start date</label>
            <input type="date" className="search-input" value={startDate} onChange={e => setStartDate(e.target.value)} style={{ width: '100%' }} />
          </div>
          <div style={{ marginBottom: 8 }}>
            <label style={{ fontSize: 11, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>End date</label>
            <input type="date" className="search-input" value={endDate} onChange={e => setEndDate(e.target.value)} style={{ width: '100%' }} />
          </div>
          {startDate && endDate && new Date(endDate) > new Date(startDate) && (
            <div style={{ fontSize: 11, color: 'var(--text-muted)', padding: '4px 8px', background: 'var(--surface-container-low)', borderRadius: 'var(--radius-sm)' }}>
              {Math.round((new Date(endDate).getTime() - new Date(startDate).getTime()) / (1000*60*60*24))} days trip
            </div>
          )}
        </div>
      )}

      <StepNav onBack={onBack} onNext={onNext} nextDisabled={!flexibleDates && (!startDate || !endDate)} />
    </div>
  )
}

function Step3Group({ groupSize, setGroupSize, groupType, setGroupType, onNext, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Group Details</p>
      <div style={{ marginBottom: 12 }}>
        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Group size</label>
        <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
          <button onClick={() => setGroupSize(Math.max(1, groupSize - 1))} className="nearby-tag" style={{ padding: '4px 8px' }}>−</button>
          <span style={{ fontWeight: 600, fontSize: 18, minWidth: 30, textAlign: 'center' }}>{groupSize}</span>
          <button onClick={() => setGroupSize(Math.min(20, groupSize + 1))} className="nearby-tag" style={{ padding: '4px 8px' }}>+</button>
          <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 4 }}>people</span>
        </div>
      </div>
      <div>
        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Group type</label>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {GROUP_TYPES.map(g => (
            <button key={g.value} className={`mode-btn ${groupType === g.value ? 'active' : ''}`} onClick={() => setGroupType(g.value)} style={{ fontSize: 11 }}>
              <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 2 }}>{g.icon}</span>
              {g.label}
            </button>
          ))}
        </div>
      </div>
      <StepNav onBack={onBack} onNext={onNext} />
    </div>
  )
}

function Step4Budget({ budget, setBudget, budgetPerPerson, setBudgetPerPerson, customBudgetSplit, setCustomBudgetSplit, budgetSplit, setBudgetSplit, onNext, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Budget</p>
      <div style={{ marginBottom: 8 }}>
        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Total trip budget (₹)</label>
        <input type="number" className="search-input" value={budget} onChange={e => setBudget(parseFloat(e.target.value) || 0)} min={0} step={500} style={{ width: '100%' }} />
      </div>
      <div style={{ display: 'flex', gap: 4, marginBottom: 12 }}>
        <button className={`mode-btn ${!budgetPerPerson ? 'active' : ''}`} onClick={() => setBudgetPerPerson(false)} style={{ flex: 1, fontSize: 11 }}>
          Total for group
        </button>
        <button className={`mode-btn ${budgetPerPerson ? 'active' : ''}`} onClick={() => setBudgetPerPerson(true)} style={{ flex: 1, fontSize: 11 }}>
          Per person
        </button>
      </div>
      <div style={{ marginBottom: 8 }}>
        <button className="nearby-tag" onClick={() => setCustomBudgetSplit(!customBudgetSplit)} style={{ fontSize: 11 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>{customBudgetSplit ? 'check_box' : 'check_box_outline_blank'}</span>
          Customize budget split
        </button>
      </div>
      {customBudgetSplit && (
        <div style={{ marginBottom: 8, padding: 8, background: 'var(--surface-container-low)', borderRadius: 'var(--radius-md)' }}>
          {Object.entries(budgetSplit).map(([key, val]) => (
            <div key={key} style={{ marginBottom: 6 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-muted)', marginBottom: 2 }}>
                <span style={{ textTransform: 'capitalize' }}>{key}</span>
                <span>{val as number}%</span>
              </div>
              <input type="range" min={0} max={100} value={val as number}
                onChange={e => {
                  const newVal = parseInt(e.target.value)
                  const others = Object.entries(budgetSplit).filter(([k]) => k !== key)
                  const otherTotal = others.reduce((sum: number, [, v]) => sum + (v as number), 0)
                  const remaining = 100 - newVal
                  const scale = remaining / Math.max(otherTotal, 1)
                  const newSplit: any = { ...budgetSplit, [key]: newVal }
                  others.forEach(([k, v]) => { newSplit[k] = Math.round((v as number) * scale) })
                  const vals = Object.values(newSplit) as number[]
                  const diff = 100 - vals.reduce((sum, v) => sum + v, 0)
                  if (diff !== 0) newSplit[others[others.length - 1][0]] += diff
                  setBudgetSplit(newSplit)
                }}
                style={{ width: '100%' }} />
            </div>
          ))}
        </div>
      )}
      <StepNav onBack={onBack} onNext={onNext} />
    </div>
  )
}

function Step5Interests({ interests, toggleInterest, onNext, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>Interests & Preferences</p>
      <p style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8 }}>Pick 3-5 (or as many as you like)</p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
        {INTEREST_OPTIONS.map(opt => (
          <button key={opt.value} className={`mode-btn ${interests.includes(opt.value) ? 'active' : ''}`}
            onClick={() => toggleInterest(opt.value)} style={{ fontSize: 11, padding: '6px 10px' }}>
            <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4 }}>{opt.icon}</span>
            {opt.label}
          </button>
        ))}
      </div>
      <StepNav onBack={onBack} onNext={onNext} nextDisabled={interests.length === 0} />
    </div>
  )
}

function Step6Pace({ pace, setPace, onNext, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Pace Preference</p>
      {PACE_OPTIONS.map(opt => (
        <div key={opt.value} className={`place-card ${pace === opt.value ? 'recommended' : ''}`}
          style={{ cursor: 'pointer', marginBottom: 6 }}
          onClick={() => setPace(opt.value)}>
          <div className="place-name">
            <span className="material-symbols-outlined" style={{ fontSize: 16, marginRight: 4, color: 'var(--primary)' }}>{opt.icon}</span>
            {opt.label}
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{opt.description}</div>
        </div>
      ))}
      <StepNav onBack={onBack} onNext={onNext} />
    </div>
  )
}

function Step7Summary({ stepSummary, loading, onGenerate, onBack }: any) {
  return (
    <div>
      <p style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Review Your Trip</p>
      <div style={{ marginBottom: 12 }}>
        {stepSummary.map((item: any, i: number) => (
          <div key={i} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 8px', background: i % 2 === 0 ? 'var(--surface-container-low)' : 'transparent', borderRadius: 'var(--radius-sm)', marginBottom: 2 }}>
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{item.label}</span>
            <span style={{ fontSize: 12, fontWeight: 500 }}>{item.value}</span>
          </div>
        ))}
      </div>
      <button onClick={onGenerate} disabled={loading} className="go-btn" style={{ width: '100%', position: 'relative' }}>
        {loading ? (
          <span>Generating your trip<span className="loading-dots" /></span>
        ) : (
          <><span className="material-symbols-outlined" style={{ fontSize: 16, verticalAlign: 'middle', marginRight: 6 }}>auto_awesome</span> Generate My Trip</>
        )}
      </button>
      <button onClick={onBack} className="search-btn" style={{ width: '100%', marginTop: 8, background: 'var(--surface-container)' }}>
        Back to Pace
      </button>
    </div>
  )
}

function ItineraryView({ result, onBack, selectedDay, onSelectDay }: { result: TripPlanResponse; onBack: () => void; selectedDay: number; onSelectDay: (d: number) => void }) {
  const days = result.days || []
  const day = days[selectedDay] || days[0]

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <button onClick={onBack} className="nearby-tag" style={{ padding: '4px 8px' }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle' }}>arrow_back</span>
        </button>
        <span style={{ fontWeight: 600, fontSize: 14 }}>Your Trip Plan</span>
      </div>

      <div className="insights-box" style={{ marginBottom: 8, padding: '8px 10px' }}>
        <div style={{ fontSize: 11, color: 'var(--text)', fontWeight: 500, marginBottom: 4 }}>
          <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4, color: 'var(--primary)' }}>travel_explore</span>
          {result.summary.top_recommendation}
        </div>
        <div style={{ display: 'flex', gap: 12, fontSize: 11, color: 'var(--text-muted)' }}>
          <span>📍 {result.summary.total_places} places</span>
          <span>⏱️ {Math.round(result.summary.total_sightseeing_minutes / 60)}h sightseeing</span>
          <span>🚌 {Math.round(result.summary.total_transport_minutes / 60)}h travel</span>
          <span>💰 ₹{result.summary.total_cost}</span>
        </div>
        {result.message && (
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4, padding: '4px 6px', background: 'var(--surface-container-low)', borderRadius: 'var(--radius-sm)' }}>
            {result.message}
          </div>
        )}
      </div>

      {result.summary.stay && (
        <div className="insights-box" style={{ borderLeftColor: '#8b5cf6', marginBottom: 8, padding: '8px 10px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <span className="material-symbols-outlined" style={{ fontSize: 14, verticalAlign: 'middle', marginRight: 4, color: '#8b5cf6' }}>hotel</span>
              <span style={{ fontWeight: 500, fontSize: 12 }}>{result.summary.stay.name}</span>
            </div>
            <span style={{ fontSize: 12, fontWeight: 600 }}>₹{result.summary.stay.total_cost}</span>
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
            {result.summary.stay.nights} nights · {result.summary.stay.notes}
          </div>
        </div>
      )}

      <div style={{ display: 'flex', gap: 4, marginBottom: 8, overflowX: 'auto', paddingBottom: 4 }}>
        {days.map((d, i) => (
          <button key={i} className={`mode-btn ${selectedDay === i ? 'active' : ''}`} onClick={() => onSelectDay(i)} style={{ fontSize: 11, whiteSpace: 'nowrap', padding: '6px 10px' }}>
            Day {d.day_number}
            <span style={{ marginLeft: 4, fontSize: 10, color: 'var(--text-muted)' }}>{d.places.length} places</span>
          </button>
        ))}
      </div>

      <div style={{ marginBottom: 8 }}>
        <div style={{ display: 'flex', gap: 8, fontSize: 11, color: 'var(--text-muted)', marginBottom: 6 }}>
          <span>🎯 {day.total_visit_minutes}m at places</span>
          <span>🚌 {day.total_transport_minutes}m travel</span>
          <span>☕ {day.total_buffer_minutes}m buffer</span>
          <span>💰 ₹{day.total_cost}</span>
        </div>
        <div className="score-bar" style={{ height: 4, marginBottom: 8 }}>
          <div className="score-fill" style={{
            width: `${Math.min(100, day.total_visit_minutes / Math.max(day.total_visit_minutes + day.total_transport_minutes, 1) * 100)}%`,
            background: 'var(--primary)',
          }} />
        </div>
      </div>

      {day.places.map((pv, i) => (
        <div key={i}>
          <div className="place-card recommended" style={{ marginBottom: 4 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div className="place-name">
                <span className="material-symbols-outlined" style={{ fontSize: 16, marginRight: 4, color: 'var(--primary)' }}>
                  {categoryIcon(pv.place.category)}
                </span>
                {pv.place.name}
                <span className="place-type-badge">{pv.place.category}</span>
              </div>
              <span style={{ fontSize: 11, fontWeight: 500, color: '#b45309' }}>₹{pv.entry_cost_total}</span>
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
              <span>⏱️ {pv.visit_duration_minutes} min</span>
              <span style={{ marginLeft: 8 }}>⭐ {pv.place.rating}</span>
              {pv.place.why_recommended && <span style={{ marginLeft: 8, fontSize: 10, fontStyle: 'italic' }}>{pv.place.why_recommended}</span>}
            </div>
          </div>

          {i < day.transport_segments.length && day.transport_segments[i] && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 8px', marginBottom: 4, fontSize: 11, color: 'var(--text-muted)' }}>
              <span className="material-symbols-outlined" style={{ fontSize: 14, color: transportModeColor(day.transport_segments[i].mode) }}>
                {transportModeIcon(day.transport_segments[i].mode)}
              </span>
              <span>{day.transport_segments[i].mode === 'walk' ? 'Walk' : 'Bus'} · {day.transport_segments[i].duration_minutes} min</span>
              <span style={{ marginLeft: 'auto' }}>₹{day.transport_segments[i].fare}</span>
            </div>
          )}
        </div>
      ))}

      <div className="insights-box" style={{ marginTop: 8, padding: '8px 10px' }}>
        <p style={{ fontSize: 12, fontWeight: 600, marginBottom: 6 }}>Budget Breakdown</p>
        {Object.entries(result.budget).filter(([k]) => k !== 'total_budget' && k !== 'total_spent' && k !== 'total_remaining').map(([key, cat]: [string, any]) => (
          <div key={key} style={{ marginBottom: 4 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-muted)', marginBottom: 2 }}>
              <span style={{ textTransform: 'capitalize' }}>{key}</span>
              <span>₹{cat.spent} / ₹{cat.allocated}</span>
            </div>
            <div className="score-bar" style={{ height: 4 }}>
              <div className="score-fill" style={{
                width: `${Math.min(100, (cat.spent / Math.max(cat.allocated, 1)) * 100)}%`,
                background: cat.spent > cat.allocated ? 'var(--error)' : 'var(--primary)',
              }} />
            </div>
          </div>
        ))}
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, fontWeight: 600, marginTop: 6, paddingTop: 6, borderTop: '1px solid var(--outline-variant)' }}>
          <span>Total</span>
          <span style={{ color: result.budget.total_spent > result.budget.total_budget ? 'var(--error)' : 'var(--secondary)' }}>
            ₹{result.budget.total_spent} / ₹{result.budget.total_budget}
          </span>
        </div>
      </div>
    </div>
  )
}

function categoryIcon(cat: string): string {
  const map: Record<string, string> = {
    nature: 'forest', history: 'account_balance', food: 'restaurant',
    adventure: 'hiking', shopping: 'shopping_bag', nightlife: 'nightlife',
    relaxation: 'spa', religious: 'temple_hindu', museums: 'museum',
  }
  return map[cat] || 'place'
}

function transportModeColor(mode: string): string {
  return mode === 'walk' ? '#2ecc71' : '#3498db'
}

function transportModeIcon(mode: string): string {
  return mode === 'walk' ? 'directions_walk' : 'directions_bus'
}
