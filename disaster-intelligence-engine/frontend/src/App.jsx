import { useCallback, useEffect, useMemo, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

async function readResponse(response) {
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(body.detail || `Request failed (${response.status})`)
  }
  return body
}

function SourceStatus({ source, label }) {
  const available = source?.status === 'available'
  const statusText = available ? 'Available' : source?.status || 'Not checked'

  return (
    <div className="source-status">
      <span className={`status-dot ${available ? 'available' : 'unavailable'}`} />
      <div>
        <strong>{label}</strong>
        <span>{statusText}</span>
        {source?.error && <small className="error-text">{source.error}</small>}
      </div>
    </div>
  )
}

function Metric({ label, value, detail }) {
  return (
    <article className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </article>
  )
}

export default function App() {
  const [dashboard, setDashboard] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [demoEnabled, setDemoEnabled] = useState(false)
  const [mediaFile, setMediaFile] = useState(null)
  const [claimText, setClaimText] = useState('')
  const [analysis, setAnalysis] = useState(null)
  const [analysisError, setAnalysisError] = useState('')
  const [analyzing, setAnalyzing] = useState(false)
  const [reportText, setReportText] = useState('')
  const [reportState, setReportState] = useState('')
  const [triage, setTriage] = useState(null)
  const [triageError, setTriageError] = useState('')
  const [triaging, setTriaging] = useState(false)

  const loadDashboard = useCallback(async (includeDemo = false) => {
    setLoading(true)
    setError('')
    try {
      const demoParam = includeDemo ? '?demo=true' : ''
      const response = await fetch(`${API_BASE}/api/national/dashboard${demoParam}`)
      setDashboard(await readResponse(response))
    } catch (requestError) {
      setError(requestError.message || String(requestError))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDashboard(false)
  }, [loadDashboard])

  const states = dashboard?.states || []
  const weatherAvailable = dashboard?.sources?.weather?.status === 'available'
  const alertCount = dashboard?.coverage?.official_alerts
  const gdacsEvents = dashboard?.gdacs_events || []
  const sortedStates = useMemo(
    () => [...states].sort((a, b) => a.name.localeCompare(b.name)),
    [states],
  )

  async function toggleDemo() {
    const nextValue = !demoEnabled
    setDemoEnabled(nextValue)
    await loadDashboard(nextValue)
  }

  async function submitMedia(event) {
    event.preventDefault()
    if (!mediaFile) {
      setAnalysisError('Choose an image, video, or WAV audio file first.')
      return
    }

    setAnalyzing(true)
    setAnalysisError('')
    setAnalysis(null)
    const formData = new FormData()
    formData.append('media', mediaFile)
    formData.append('claim_text', claimText)

    try {
      const response = await fetch(`${API_BASE}/api/trust/analyze`, {
        method: 'POST',
        body: formData,
      })
      setAnalysis(await readResponse(response))
    } catch (requestError) {
      setAnalysisError(requestError.message || String(requestError))
    } finally {
      setAnalyzing(false)
    }
  }

  async function runBundledDemo() {
    setAnalyzing(true)
    setAnalysisError('')
    setAnalysis(null)
    try {
      const response = await fetch(`${API_BASE}/api/trust/demo`)
      setAnalysis(await readResponse(response))
    } catch (requestError) {
      setAnalysisError(requestError.message || String(requestError))
    } finally {
      setAnalyzing(false)
    }
  }

  async function submitReportTriage(event) {
    event.preventDefault()
    setTriaging(true)
    setTriageError('')
    setTriage(null)
    try {
      const response = await fetch(`${API_BASE}/api/national/triage`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: reportText, state: reportState || null }),
      })
      setTriage(await readResponse(response))
    } catch (requestError) {
      setTriageError(requestError.message || String(requestError))
    } finally {
      setTriaging(false)
    }
  }

  return (
    <main className="page">
      <header className="topbar">
        <div>
          <p className="eyebrow">National disaster intelligence prototype</p>
          <h1>TrustWeather</h1>
          <p className="sub">
            India-wide representative weather observations, official-feed references,
            replayed incident evidence, and experimental media signals.
          </p>
        </div>
        <div className="top-actions">
          <span className={`live-badge ${weatherAvailable ? 'is-live' : ''}`}>
            <span className="status-dot" />
            {weatherAvailable ? 'Live source connected' : 'Source status shown below'}
          </span>
          <button type="button" className="button secondary" onClick={() => loadDashboard(demoEnabled)}>
            {loading ? 'Refreshing…' : 'Refresh sources'}
          </button>
        </div>
      </header>

      {error && <div className="banner error-banner" role="alert">{error}</div>}

      <section className="metrics" aria-label="National coverage summary">
        <Metric
          label="Coverage"
          value={dashboard?.coverage?.states_and_union_territories ?? '—'}
          detail="states and union territories"
        />
        <Metric
          label="Weather points"
          value={dashboard?.coverage?.weather_points_available ?? '—'}
          detail={weatherAvailable ? 'representative capital-area readings' : 'not available'}
        />
        <Metric
          label="IMD CAP feed items"
          value={alertCount ?? '—'}
          detail="feed items; not independently verified"
        />
        <Metric
          label="GDACS event references"
          value={dashboard?.coverage?.gdacs_event_references ?? '—'}
          detail="events affecting India"
        />
      </section>

      <section className="source-grid" aria-label="Source availability">
        <SourceStatus source={dashboard?.sources?.weather} label="Open-Meteo" />
        <SourceStatus source={dashboard?.sources?.imd_cap} label="IMD CAP RSS" />
        <SourceStatus source={dashboard?.sources?.gdacs} label="GDACS" />
      </section>

      <section className="card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Incident intelligence</p>
            <h2>Citizen-report text triage</h2>
          </div>
        </div>
        <p className="muted">
          Classifies one report with the main-branch research checkpoint. The text is
          processed for this request only and is not stored.
        </p>
        <form className="triage-form" onSubmit={submitReportTriage}>
          <label>
            Report text
            <textarea
              value={reportText}
              onChange={(event) => setReportText(event.target.value)}
              rows="3"
              maxLength="2000"
              required
              placeholder="Example: Heavy flooding reported near the river road."
            />
          </label>
          <div className="triage-actions">
            <label>
              State / UT (optional)
              <select value={reportState} onChange={(event) => setReportState(event.target.value)}>
                <option value="">Try to identify from report</option>
                {states.map((state) => <option key={state.name} value={state.name}>{state.name}</option>)}
              </select>
            </label>
            <button type="submit" className="button" disabled={triaging || !reportText.trim()}>
              {triaging ? 'Classifying…' : 'Classify report'}
            </button>
          </div>
        </form>
        {triageError && <p className="error-text" role="alert">{triageError}</p>}
        {triage && (
          <div className="analysis-result" aria-live="polite">
            <div className="result-heading">
              <strong>Candidate category: {triage.classification}</strong>
              <span>{triage.state || 'Location not identified'}</span>
            </div>
            <p className="warning">{triage.warning}</p>
            <p className="small">
              Model score (uncalibrated): {Math.round(triage.model_confidence * 100)}% ·
              {triage.is_disaster_candidate ? ' disaster candidate' : ' non-disaster candidate'}
            </p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">National overview</p>
            <h2>State and UT weather</h2>
          </div>
          <p className="muted small">
            One capital-area point per unit. Not a district-level map or official alert.
          </p>
        </div>
        {loading && !dashboard && <p className="muted">Loading configured sources…</p>}
        {!loading && !states.length && (
          <p className="muted">No weather records are available. Check the API and source status.</p>
        )}
        {states.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">State / UT</th>
                  <th scope="col">Point</th>
                  <th scope="col">Temperature</th>
                  <th scope="col">Precipitation</th>
                  <th scope="col">Wind</th>
                  <th scope="col">Conditions</th>
                  <th scope="col">IMD feed items</th>
                </tr>
              </thead>
              <tbody>
                {sortedStates.map((state) => (
                  <tr key={state.name}>
                    <th scope="row">{state.name}</th>
                    <td>{state.representative_place}</td>
                    <td>{state.weather?.temperature_c ?? '—'}{state.weather ? ' °C' : ''}</td>
                    <td>{state.weather?.precipitation_mm ?? '—'}{state.weather ? ' mm' : ''}</td>
                    <td>{state.weather?.wind_speed_kmh ?? '—'}{state.weather ? ' km/h' : ''}</td>
                    <td>{state.weather?.weather_label || 'Unavailable'}</td>
                    <td>{state.official_alert_count ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Event references</p>
            <h2>GDACS events affecting India</h2>
          </div>
          <p className="muted small">Reference feed only; not an official Indian warning.</p>
        </div>
        {!gdacsEvents.length && (
          <p className="muted">
            {dashboard?.sources?.gdacs?.status === 'available'
              ? 'The current GDACS response contains no event references affecting India.'
              : 'No GDACS event data is available; see the source status above.'}
          </p>
        )}
        {gdacsEvents.length > 0 && (
          <div className="event-list">
            {gdacsEvents.map((event) => (
              <article className="event-row" key={`${event.event_type}-${event.event_id}`}>
                <div>
                  <strong>{event.title}</strong>
                  <p>{event.event_type} · {event.alert_level || 'No alert level'} · {event.is_current ? 'Current per source' : 'Not marked current by source'}</p>
                </div>
                <a href={event.source_url} target="_blank" rel="noreferrer">Source details</a>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="card replay-card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Controlled demonstration</p>
            <h2>Hyderabad flood replay</h2>
          </div>
          <button
            type="button"
            className={`button ${demoEnabled ? 'secondary' : ''}`}
            onClick={toggleDemo}
            aria-pressed={demoEnabled}
          >
            {demoEnabled ? 'Hide replay' : 'Load synthetic replay'}
          </button>
        </div>
        <p className="muted">
          The bundled citizen reports are synthetic, historical scenario data—not live reports.
          Replay mode never changes the live weather or IMD source records.
        </p>
        {demoEnabled && dashboard?.incidents?.map((incident) => (
          <article className="incident" key={incident.incident_id}>
            <div>
              <span className="replay-label">SIMULATED / REPLAY</span>
              <h3>{incident.event_type} · {incident.state}</h3>
              <p>{incident.report_count} bundled reports across {incident.localities.length} localities</p>
            </div>
            <span className="not-scored">No calibrated confidence score</span>
          </article>
        ))}
      </section>

      <section className="card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Main-branch model integration</p>
            <h2>Experimental media review</h2>
          </div>
          <button type="button" className="button secondary" onClick={runBundledDemo} disabled={analyzing}>
            Run bundled audio demo
          </button>
        </div>
        <p className="muted">
          Upload an image, short video, or WAV file. Media is analyzed in memory and discarded.
          The bundled checkpoints are research/demo models, not validated deepfake detectors.
        </p>
        <form className="upload-form" onSubmit={submitMedia}>
          <label>
            Claim or context (optional)
            <textarea
              value={claimText}
              onChange={(event) => setClaimText(event.target.value)}
              rows="2"
              maxLength="2000"
              placeholder="Add context for the reviewer; the model does not verify this text."
            />
          </label>
          <label>
            Media file
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.avi,.wav"
              onChange={(event) => setMediaFile(event.target.files?.[0] || null)}
            />
          </label>
          <div className="form-actions">
            <span className="muted small">{mediaFile?.name || 'Maximum upload: 20 MiB'}</span>
            <button type="submit" className="button" disabled={analyzing}>
              {analyzing ? 'Analyzing…' : 'Analyze media'}
            </button>
          </div>
        </form>
        {analysisError && <p className="error-text" role="alert">{analysisError}</p>}
        {analysis && (
          <div className="analysis-result" aria-live="polite">
            <div className="result-heading">
              <strong>Review required · {analysis.media_type}</strong>
              <span>{analysis.review_status}</span>
            </div>
            <p className="warning">{analysis.warning}</p>
            {analysis.fixture_note && <p className="muted small">{analysis.fixture_note}</p>}
            <pre>{JSON.stringify(analysis.model_signal, null, 2)}</pre>
          </div>
        )}
      </section>

      <footer>
        <p>
          Sources:{' '}
          <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>
          {' · '}
          <a href="https://mausam.imd.gov.in/" target="_blank" rel="noreferrer">IMD</a>
          {' · '}
          <a href="https://www.gdacs.org/" target="_blank" rel="noreferrer">GDACS</a>
        </p>
        <p className="tiny">
          Research prototype only. It is not an official warning system. Confirm emergencies
          with IMD, NDMA, and local authorities.
        </p>
      </footer>
    </main>
  )
}
