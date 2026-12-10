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

const CATEGORIES = [
  'Продукти', 'Транспорт', 'Кафе і ресторани', 'Комунальні послуги',
  "Здоров'я", 'Розваги', 'Одяг та покупки', 'Інші витрати',
]

const LIMIT_COLORS = { ok: '#16a34a', warning: '#ca8a04', exceeded: '#dc2626' }
const LIMIT_LABELS = { ok: 'у межах ліміту', warning: 'наближаєтесь до ліміту', exceeded: 'ліміт досягнуто' }

function getToken() {
  try {
    return localStorage.getItem('finwise_token')
  } catch {
    return null
  }
}

function setToken(token) {
  try {
    if (token) localStorage.setItem('finwise_token', token)
    else localStorage.removeItem('finwise_token')
  } catch {
    /* сховище недоступне – працюємо без збереження входу */
  }
}

async function api(path, options = {}, onUnauthorized) {
  const headers = { ...(options.headers || {}) }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(path, { ...options, headers })
  if (response.status === 401 && onUnauthorized) onUnauthorized()
  return response
}

function AuthScreen({ onLogin }) {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    const response = await fetch(`/api/auth/${mode === 'login' ? 'login' : 'register'}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(form),
    })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) {
      const detail = Array.isArray(data.detail) ? 'Перевірте пошту та пароль (від 8 символів)' : data.detail
      setError(detail || 'Не вдалося виконати вхід')
      return
    }
    setToken(data.token)
    onLogin(data.user)
  }

  return (
    <div style={styles.wrap}>
      <div style={styles.header}>
        <div style={styles.inner}>
          <h1 style={{ margin: 0 }}>FinWise</h1>
          <div style={{ opacity: 0.9 }}>Персональний фінансовий консультант</div>
        </div>
      </div>
      <div style={{ ...styles.inner, maxWidth: 420, paddingTop: '1.5rem' }}>
        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>{mode === 'login' ? 'Вхід' : 'Реєстрація'}</h2>
          <form onSubmit={submit} style={{ display: 'grid', gap: 8 }}>
            <input
              style={styles.input} type="email" required placeholder="Електронна пошта"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
            <input
              style={styles.input} type="password" required minLength={8} placeholder="Пароль (від 8 символів)"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
            />
            {error && <div style={{ color: '#dc2626', fontSize: 14 }}>{error}</div>}
            <button style={styles.button} type="submit">
              {mode === 'login' ? 'Увійти' : 'Зареєструватися'}
            </button>
          </form>
          <p style={styles.muted}>
            {mode === 'login' ? 'Немає облікового запису? ' : 'Вже є обліковий запис? '}
            <a
              href="#"
              style={{ color: '#15803d' }}
              onClick={(e) => {
                e.preventDefault()
                setError('')
                setMode(mode === 'login' ? 'register' : 'login')
              }}
            >
              {mode === 'login' ? 'Зареєструватися' : 'Увійти'}
            </a>
          </p>
        </div>
      </div>
    </div>
  )
}

function Dashboard({ user, onLogout, onUserChange }) {
  const [status, setStatus] = useState('перевірка...')
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [form, setForm] = useState({ amount: '', category: 'Інші витрати', description: '' })
  const [limits, setLimits] = useState([])
  const [notes, setNotes] = useState([])
  const [profileMsg, setProfileMsg] = useState(null)
  const [limitForm, setLimitForm] = useState({ category: 'Продукти', monthly_amount: '' })
  const [profile, setProfile] = useState({
    monthly_income: user.monthly_income ?? '',
    telegram_chat_id: user.telegram_chat_id ?? '',
  })

  async function load() {
    try {
      const health = await fetch('/api/health')
      setStatus(health.ok ? 'працює' : 'недоступний')
      const response = await api('/api/transactions', {}, onLogout)
      if (response.ok) setItems(await response.json())
      const lim = await api('/api/limits', {}, onLogout)
      if (lim.ok) setLimits(await lim.json())
      const notes = await api('/api/notifications', {}, onLogout)
      if (notes.ok) setNotes(await notes.json())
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
    const response = await api('/api/transactions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        amount: Number(form.amount),
        category: form.category || 'Інші витрати',
        description: form.description,
      }),
    }, onLogout)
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
    const response = await api('/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'text/csv' },
      body: await file.text(),
    }, onLogout)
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

  async function saveLimit(event) {
    event.preventDefault()
    const response = await api('/api/limits', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        category: limitForm.category,
        monthly_amount: Number(limitForm.monthly_amount),
      }),
    }, onLogout)
    if (!response.ok) {
      setError('Не вдалося зберегти ліміт')
      return
    }
    setError('')
    setLimitForm({ ...limitForm, monthly_amount: '' })
    load()
  }

  async function removeLimit(id) {
    await api(`/api/limits/${id}`, { method: 'DELETE' }, onLogout)
    load()
  }

  async function saveProfile(event) {
    event.preventDefault()
    const chat = profile.telegram_chat_id.trim()
    if (chat !== '' && !/^-?\d+$/.test(chat)) {
      setProfileMsg({ ok: false, text: 'ID чату Telegram має бути числом, а не посиланням.' })
      return
    }
    const response = await api('/api/me', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        monthly_income: profile.monthly_income === '' ? null : Number(profile.monthly_income),
        telegram_chat_id: chat === '' ? null : chat,
      }),
    }, onLogout)
    if (!response.ok) {
      setProfileMsg({ ok: false, text: 'Не вдалося зберегти налаштування.' })
      return
    }
    onUserChange(await response.json())
    setProfileMsg({ ok: true, text: 'Налаштування збережено.' })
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
          <div style={{ opacity: 0.9, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <span>Персональний фінансовий консультант</span>
            <span>
              {user.email}{' '}
              <button
                style={{ ...styles.button, background: 'rgba(255,255,255,0.2)', padding: '0.2rem 0.7rem' }}
                onClick={onLogout}
              >
                Вийти
              </button>
            </span>
          </div>
        </div>
      </div>
      <div style={{ ...styles.inner, paddingTop: '1.25rem', paddingBottom: '2rem' }}>
        <p style={styles.muted}>Стан API: <b>{status}</b></p>
        {error && <p style={{ color: '#dc2626' }}>{error}</p>}
        {info && <p style={{ color: '#15803d' }}>{info}</p>}

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Ліміти витрат за місяць</h2>
          {limits.length === 0 ? (
            <p style={styles.muted}>Ліміти ще не встановлено.</p>
          ) : (
            limits.map((l) => {
              const percent = Math.min(100, (Number(l.spent) / Number(l.monthly_amount)) * 100)
              return (
                <div key={l.id} style={{ marginBottom: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 14 }}>
                    <span>{l.category}</span>
                    <span>
                      {formatMoney(l.spent)} / {formatMoney(l.monthly_amount)} грн{' '}
                      <button
                        style={{ border: 'none', background: 'none', color: '#dc2626', cursor: 'pointer' }}
                        onClick={() => removeLimit(l.id)}
                        title="Видалити ліміт"
                      >
                        ✕
                      </button>
                    </span>
                  </div>
                  <div style={{ background: '#dcfce7', borderRadius: 6, height: 10 }}>
                    <div style={{ width: `${percent}%`, background: LIMIT_COLORS[l.status], height: 10, borderRadius: 6 }} />
                  </div>
                  <div style={{ fontSize: 12, color: LIMIT_COLORS[l.status] }}>{LIMIT_LABELS[l.status]}</div>
                </div>
              )
            })
          )}
          <form onSubmit={saveLimit} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
            <input
              style={styles.input} list="categories" placeholder="Категорія" required
              value={limitForm.category}
              onChange={(e) => setLimitForm({ ...limitForm, category: e.target.value })}
            />
            <datalist id="categories">
              {CATEGORIES.map((c) => <option key={c} value={c} />)}
            </datalist>
            <input
              style={{ ...styles.input, width: 130 }} type="number" step="0.01" min="0.01" required
              placeholder="Ліміт, грн"
              value={limitForm.monthly_amount}
              onChange={(e) => setLimitForm({ ...limitForm, monthly_amount: e.target.value })}
            />
            <button style={styles.button} type="submit">Зберегти ліміт</button>
          </form>
        </div>

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Сповіщення</h2>
          {notes.length === 0 ? (
            <p style={styles.muted}>Сповіщень поки немає.</p>
          ) : (
            notes.map((n) => (
              <div key={n.id} style={{ padding: '6px 0', borderTop: '1px solid #dcfce7', fontSize: 14 }}>
                {n.text}
                <div style={styles.muted}>
                  {new Date(n.sent_at).toLocaleString('uk-UA')} · {n.channel === 'telegram' ? 'Telegram' : 'у застосунку'}
                </div>
              </div>
            ))
          )}
        </div>

        <div style={styles.card}>
          <h2 style={{ marginTop: 0 }}>Налаштування</h2>
          <form onSubmit={saveProfile} style={{ display: 'grid', gap: 8 }}>
            <input
              style={styles.input} type="number" step="0.01" min="0" placeholder="Місячний дохід, грн"
              value={profile.monthly_income}
              onChange={(e) => setProfile({ ...profile, monthly_income: e.target.value })}
            />
            <input
              style={styles.input} placeholder="Числовий ID чату Telegram (необов’язково)"
              value={profile.telegram_chat_id}
              onChange={(e) => setProfile({ ...profile, telegram_chat_id: e.target.value })}
            />
            <button style={styles.button} type="submit">Зберегти</button>
            {profileMsg && (
              <div style={{ color: profileMsg.ok ? '#15803d' : '#dc2626', fontSize: 14 }}>{profileMsg.text}</div>
            )}
          </form>
        </div>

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

export default function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(Boolean(getToken()))

  function logout() {
    setToken(null)
    setUser(null)
  }

  useEffect(() => {
    if (!getToken()) return
    api('/api/me', {}, null)
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => setUser(data))
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
  }, [])

  if (checking) return null
  if (!user) return <AuthScreen onLogin={setUser} />
  return <Dashboard user={user} onLogout={logout} onUserChange={setUser} />
}
