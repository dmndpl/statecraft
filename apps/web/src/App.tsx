import { useEffect, useState } from 'react'
import { api } from './api/client'
import type { components } from './api/schema'

type HealthResponse = components['schemas']['HealthResponse']

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    api.GET('/api/health', { signal: controller.signal })
      .then(({ data, error }) => {
        if (error !== undefined || data === undefined) throw new Error('API is unavailable')
        return data
      })
      .then(setHealth)
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        console.error('Could not reach the API', error)
      })
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>Statecraft</h1>
      <p>Research public political trade disclosures.</p>
      <p>API: {health?.status ?? 'Connecting…'}</p>
    </main>
  )
}
