import { useEffect, useState } from 'react'

// In Docker this comes from the compose environment; running `npm run dev`
// natively falls back to localhost:8000.
const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export default function App() {
  const [health, setHealth] = useState(null)
  const [attributions, setAttributions] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch(`${API_BASE}/api/health`)
      .then((r) => r.json())
      .then(setHealth)
      .catch((e) => setError(String(e)))

    fetch(`${API_BASE}/api/attributions`)
      .then((r) => r.json())
      .then((d) => setAttributions(d.attributions || []))
      .catch(() => {})
  }, [])

  const dbOk = health?.database?.connected
  const statusColour = !health ? '#888' : health.status === 'ok' ? '#1a7f37' : '#b35900'

  return (
    <div className="page">
      <header>
        <h1>TrustWeather</h1>
        <p className="sub">
          Disaster Intelligence Engine &mdash; all 28 states and 8 union territories
        </p>
      </header>

      <section className="card">
        <h2>Phase 0 &mdash; system check</h2>

        {error && <p className="err">Cannot reach the API at {API_BASE}: {error}</p>}

        {!health && !error && <p>Checking&hellip;</p>}

        {health && (
          <ul className="checks">
            <li>
              <span className="dot" style={{ background: statusColour }} />
              API: <strong>{health.status}</strong> (v{health.version}, env {health.env})
            </li>
            <li>
              <span className="dot" style={{ background: dbOk ? '#1a7f37' : '#c0392b' }} />
              Database: <strong>{dbOk ? 'connected' : 'not connected'}</strong>
            </li>
            <li>
              <span
                className="dot"
                style={{ background: health.database?.postgis_version ? '#1a7f37' : '#c0392b' }}
              />
              PostGIS: <strong>{health.database?.postgis_version || 'unavailable'}</strong>
            </li>
            <li>
              <span
                className="dot"
                style={{ background: health.database?.schema_ok ? '#1a7f37' : '#c0392b' }}
              />
              Schema:{' '}
              <strong>
                {health.database?.schema_ok ? 'migrated' : 'incomplete'}
              </strong>{' '}
              ({health.database?.tables_present ?? '-'}/
              {health.database?.tables_expected ?? '-'} tables)
              {health.database?.tables_missing?.length > 0 && (
                <div className="missing">
                  missing: {health.database.tables_missing.join(', ')}
                </div>
              )}
            </li>
          </ul>
        )}

        {health?.error && <pre className="err-detail">{health.error}</pre>}

        <p className="note">
          The India map, state table and live incident feed arrive in Phase 2.
        </p>
      </section>

      <footer>
        <h3>Data sources</h3>
        <ul className="attrib">
          {attributions.map((a) => (
            <li key={a.name}>
              <a href={a.url} target="_blank" rel="noreferrer">{a.name}</a>
              {' — '}{a.detail}
            </li>
          ))}
        </ul>
        <p className="tiny">
          Research/educational project. Not an official source of disaster warnings.
        </p>
      </footer>
    </div>
  )
}
