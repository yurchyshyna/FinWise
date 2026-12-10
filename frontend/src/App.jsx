import { useEffect, useState } from 'react'

const COLORS = ['#16a34a', '#0d9488', '#65a30d', '#15803d', '#0891b2', '#ca8a04', '#4d7c0f', '#14b8a6']

const styles = {
  wrap: { minHeight: '100vh', background: '#f0fdf4', fontFamily: 'system-ui, sans-serif', color: '#14532d' },
  header: { background: 'linear-gradient(90deg, #166534, #22c55e)', color: '#fff', padding: '1.25rem 0' },
  inner: { maxWidth: 720, margin: '0 auto', padding: '0 1rem' },
  card: { background: '#fff', border: '1px solid #bbf7d0', borderRadius: 12, padding: '1rem 1.25rem', marginBottom: '1rem', boxShadow: '0 1px 3px rgba(22, 101, 52, 0.08)' },
  input: { padding: '0.5rem 0.6rem', border: '1px solid #86efac', borderRadius: 8, fontSize: 15 },
  button: { padding: '0.55rem 1rem', border: 'none', borderRadius: 8, background: '#16a34a', color: '#fff', fontSize: 15, cursor: 'pointer' },
  muted: { color: '#4d7c5b', fontSize: 14 },
}

function formatMoney(value) {
  return Number(value).toLocaleString('uk-UA', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function summarize(items) {
  const totals = {}
  items.forEach((t) => {
    totals[t.category] = (totals[t.category] || 0) + Number(t.amount)
  })
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1])
  const sum = rows.reduce((acc, row) => acc + row[1], 0)
  return { rows, sum }
}

export default function App() {
  const [status, setStatus] = useState('перевірка...')
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [form, setForm] = useState({ amount: '', category: 'Інші витрати', description: '' })

  async function load() {
    try {
      const health = await fetch('/api/health')
      setStatus(health.ok ? 'працює' : 'недоступний')
      const response = await fetch('/api/transactions')
      setItems(await response.json())
      setError('')
    } catch {
      setStatus('недоступний')
      setError('Не вдалося зв’язатися з API')
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function submit(event) {
    event.preventDefault()
    const response = await fetch('/api/transactions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        amount: Number(form.amount),
        category: form.category || 'Інші витрати',
        description: form.description,
      }),
    })
    if (!response.ok) {
      setError('Не вдалося зберегти витрату')
      return
    }
    setError('')
    setInfo('')
    setForm({ ...form, amount: '', description: '' })
    load()
  }

  async function importFile(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setInfo('')
    const response = await fetch('/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'text/csv' },
      body: await file.text(),
    })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      setError(data.detail || 'Не вдалося імпортувати файл')
      return
    }
    const data = await response.json()
    const parts = Object.entries(data.by_category).map(([name, count]) => `${name}: ${count}`)
    setError('')
    setInfo(`Імпортовано операцій: ${data.imported}${parts.length ? ` (${parts.join(', ')})` : ''}`)
    load()
  }

  useEffect(() => {
    document.body.style.margin = '0'
  }, [])

  const { rows, sum } = summarize(items)

  return (
    <div style={styles.wrap}>
      <div style={styles.header}>
        <div style={styles.inner}>
          <h1 style={{ margin: 0 }}>FinWise</h1>
          <div style={{ opacity: 0.9 }}>Персональний фінансовий консультант</div>
        </div>
      </div>
      <div style={{ ...styles.inner, paddingTop: '1.25rem', paddingBottom: '2rem' }}>
        <p style={styles.muted}>Стан API: <b>{status}</b></p>
        {error && <p style={{ color: '#dc2626' }}>{error}</p>}
        {info && <p style={{ color: '#15803d' }}>{info}</p>}

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Імпорт виписки (CSV)</h2>
          <p style={styles.muted}>
            Файл з колонками date, amount, description. Витрати автоматично розподіляються за
            категоріями, надходження та перекази між власними рахунками пропускаються.
          </p>
          <input type="file" accept=".csv,text/csv" onChange={importFile} />
        </div>

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Додати витрату готівкою</h2>
          <form onSubmit={submit} style={{ display: 'grid', gap: 8 }}>
            <input
              style={styles.input} type="number" step="0.01" min="0.01" required placeholder="Сума"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
            <input
              style={styles.input} placeholder="Категорія"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            />
            <input
              style={styles.input} placeholder="Опис (необов’язково)"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
            <button style={styles.button} type="submit">Додати</button>
          </form>
        </div>

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Витрати за категоріями</h2>
          {rows.length === 0 ? (
            <p style={styles.muted}>Поки що немає даних.</p>
          ) : (
            <>
              <p style={styles.muted}>За останніми операціями, разом: <b>{formatMoney(sum)} грн</b></p>
              {rows.map(([name, value], index) => (
                <div key={name} style={{ marginBottom: 10 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 14 }}>
                    <span>{name}</span>
                    <span>{formatMoney(value)} грн ({Math.round((value / sum) * 100)}%)</span>
                  </div>
                  <div style={{ background: '#dcfce7', borderRadius: 6, height: 10 }}>
                    <div
                      style={{
                        width: `${(value / sum) * 100}%`,
                        background: COLORS[index % COLORS.length],
                        height: 10,
                        borderRadius: 6,
                      }}
                    />
                  </div>
                </div>
              ))}
            </>
          )}
        </div>

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Останні операції</h2>
          {items.length === 0 ? (
            <p style={styles.muted}>Поки що немає жодної операції.</p>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
              <tbody>
                {items.map((t) => (
                  <tr key={t.id} style={{ borderTop: '1px solid #dcfce7' }}>
                    <td style={{ padding: '6px 0' }}>{t.description || '—'}</td>
                    <td style={{ color: '#4d7c5b' }}>{t.category}</td>
                    <td style={{ textAlign: 'right' }}>{formatMoney(t.amount)} грн</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
