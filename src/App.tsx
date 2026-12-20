import React, { useEffect, useMemo, useRef, useState } from 'react';
import enDict from '../smartkhata/app/i18n/en.json';
import taDict from '../smartkhata/app/i18n/ta.json';

type Screen =
  | 'dashboard'
  | 'customers'
  | 'customer_detail'
  | 'customer_edit'
  | 'statement'
  | 'login'
  | 'register'
  | '404'
  | '500';

type ThemeMode = 'light' | 'dark';
type Preset = 'atelier-indigo' | 'crextio-gold' | 'piship-parchment' | 'obsidian-noir';
type Lang = 'en' | 'ta';
type CustomerFilter = 'all' | 'overdue' | 'advance';

interface LedgerEntry {
  id: number;
  entry_date: string;
  entry_type: 'credit' | 'payment';
  amount: number;
  mode: string;
  note: string;
}

interface DemoCustomer {
  id: number;
  name: string;
  phone: string;
  notes: string;
  consent_messaging: boolean;
  overdue: boolean;
  risk: {
    level: 'low' | 'medium' | 'high' | 'unknown';
    probability: number | null;
    reasons: string[];
  };
  last_reminder?: { date: string; language: string; tone: string };
  entries: LedgerEntry[];
}

const INITIAL_CUSTOMERS: DemoCustomer[] = [
  {
    id: 1,
    name: 'Ravi Kumar',
    phone: '919876500001',
    notes: 'Monthly groceries & rice bags',
    consent_messaging: true,
    overdue: true,
    risk: {
      level: 'high',
      probability: 0.74,
      reasons: ['75% of earlier credits were paid late', 'usually takes about 38 days to repay'],
    },
    last_reminder: { date: '2026-12-08', language: 'ta', tone: 'polite' },
    entries: [
      { id: 101, entry_date: '2026-11-10', entry_type: 'credit', amount: 1850, mode: '', note: 'Monthly staples' },
      { id: 102, entry_date: '2026-11-24', entry_type: 'payment', amount: 600, mode: 'upi', note: 'GPay partial' },
      { id: 103, entry_date: '2026-12-04', entry_type: 'credit', amount: 950, mode: '', note: 'Cooking oil & pulses' },
    ],
  },
  {
    id: 2,
    name: 'Meena Provisions',
    phone: '919876500002',
    notes: 'Weekly dairy & biscuit wholesale',
    consent_messaging: true,
    overdue: false,
    risk: {
      level: 'low',
      probability: 0.16,
      reasons: ['has paid on time so far'],
    },
    entries: [
      { id: 201, entry_date: '2026-12-02', entry_type: 'credit', amount: 1400, mode: '', note: 'Wholesale carton' },
      { id: 202, entry_date: '2026-12-09', entry_type: 'payment', amount: 900, mode: 'cash', note: 'Settled in cash' },
    ],
  },
  {
    id: 3,
    name: 'Suresh Traders',
    phone: '919876500003',
    notes: 'Hardware & packing supplies',
    consent_messaging: false,
    overdue: true,
    risk: {
      level: 'medium',
      probability: 0.48,
      reasons: ['Rs. 1,500 is already outstanding'],
    },
    entries: [
      { id: 301, entry_date: '2026-11-05', entry_type: 'credit', amount: 2600, mode: '', note: 'Packing materials' },
      { id: 302, entry_date: '2026-11-29', entry_type: 'payment', amount: 1100, mode: 'upi', note: 'UPI transfer' },
    ],
  },
  {
    id: 4,
    name: 'Lakshmi Dairy',
    phone: '919876500004',
    notes: 'Advance deposit for morning milk',
    consent_messaging: true,
    overdue: false,
    risk: {
      level: 'unknown',
      probability: null,
      reasons: ['Not enough history yet (needs 3 credits)'],
    },
    entries: [
      { id: 401, entry_date: '2026-12-01', entry_type: 'credit', amount: 500, mode: '', note: 'Crate supply' },
      { id: 402, entry_date: '2026-12-06', entry_type: 'payment', amount: 850, mode: 'upi', note: 'Advance payment' },
    ],
  },
];

const MONTHLY_SUMMARY = [
  { label: 'Jul', credit: 14200, payment: 11800 },
  { label: 'Aug', credit: 16800, payment: 15100 },
  { label: 'Sep', credit: 15400, payment: 14900 },
  { label: 'Oct', credit: 19100, payment: 16200 },
  { label: 'Nov', credit: 21500, payment: 17900 },
  { label: 'Dec', credit: 12800, payment: 9800 },
];

const ALL_SCREENS: { id: Screen; label: string }[] = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'customers', label: 'Customers' },
  { id: 'customer_detail', label: 'Customer Detail' },
  { id: 'customer_edit', label: 'Edit Customer' },
  { id: 'statement', label: 'Statement' },
  { id: 'login', label: 'Login' },
  { id: 'register', label: 'Register' },
  { id: '404', label: '404' },
  { id: '500', label: '500' },
];

function computeLedger(entries: LedgerEntry[]) {
  const ordered = [...entries].sort(
    (a, b) => a.entry_date.localeCompare(b.entry_date) || a.id - b.id,
  );
  let running = 0;
  let totalCredits = 0;
  let totalPayments = 0;
  const rows = ordered.map((entry) => {
    if (entry.entry_type === 'credit') {
      running += entry.amount;
      totalCredits += entry.amount;
    } else {
      running -= entry.amount;
      totalPayments += entry.amount;
    }
    return { entry, running_balance: running };
  });
  const advance = running < 0 ? Math.abs(running) : 0;
  return {
    rowsAsc: rows,
    rowsDesc: [...rows].reverse(),
    balance: running,
    advance,
    totalCredits,
    totalPayments,
  };
}

export default function App() {
  const [screen, setScreen] = useState<Screen>('dashboard');
  const [themeMode, setThemeMode] = useState<ThemeMode>('light');
  const [preset, setPreset] = useState<Preset>('atelier-indigo');
  const [lang, setLang] = useState<Lang>('en');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [customers, setCustomers] = useState<DemoCustomer[]>(INITIAL_CUSTOMERS);
  const [selectedId, setSelectedId] = useState<number>(1);
  const [searchQuery, setSearchQuery] = useState('');
  const [custFilter, setCustFilter] = useState<CustomerFilter>('all');
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState('');
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  // Form states
  const [newName, setNewName] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newNotes, setNewNotes] = useState('');
  const [newConsent, setNewConsent] = useState(true);

  const [entryType, setEntryType] = useState<'credit' | 'payment'>('credit');
  const [entryAmount, setEntryAmount] = useState('');
  const [entryDate, setEntryDate] = useState('2026-12-13');
  const [entryMode, setEntryMode] = useState('');
  const [entryNote, setEntryNote] = useState('');

  const [editName, setEditName] = useState('');
  const [editPhone, setEditPhone] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [editConsent, setEditConsent] = useState(false);

  const [remLang, setRemLang] = useState<'en' | 'ta'>('ta');
  const [remTone, setRemTone] = useState<'polite' | 'firm'>('polite');

  const nameInputRef = useRef<HTMLInputElement>(null);

  const dict: Record<string, string> = lang === 'ta' ? taDict : enDict;
  const t = (key: string) => dict[key] ?? (enDict as Record<string, string>)[key] ?? key;

  useEffect(() => {
    const root = document.documentElement;
    root.lang = lang;
    root.dataset.theme = themeMode;
    root.classList.toggle('dark', themeMode === 'dark');
    if (preset === 'atelier-indigo') {
      delete root.dataset.preset;
    } else {
      root.dataset.preset = preset;
    }
  }, [lang, themeMode, preset]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((v) => !v);
        setCmdQuery('');
      } else if (e.key === 'Escape') {
        setCmdOpen(false);
        setShortcutsOpen(false);
        setConfirmOpen(false);
        setDrawerOpen(false);
      } else if (
        e.key === '?' &&
        !['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target as HTMLElement)?.tagName || '')
      ) {
        e.preventDefault();
        setShortcutsOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const flash = (msg: string) => {
    setToastMsg(msg);
    window.setTimeout(() => {
      setToastMsg((cur) => (cur === msg ? null : cur));
    }, 3600);
  };

  const customerSummaries = useMemo(() => {
    return customers.map((c) => {
      const ledger = computeLedger(c.entries);
      return { customer: c, ...ledger, isOverdue: c.overdue && ledger.balance > 0 };
    });
  }, [customers]);

  const dashboardMetrics = useMemo(() => {
    let total = 0;
    let dues = 0;
    let overdue = 0;
    const debtors: { customer: DemoCustomer; balance: number }[] = [];
    for (const item of customerSummaries) {
      total += item.balance;
      if (item.balance > 0) {
        dues += 1;
        debtors.push({ customer: item.customer, balance: item.balance });
      }
      if (item.isOverdue) overdue += 1;
    }
    debtors.sort((a, b) => b.balance - a.balance);
    return { total, dues, overdue, top: debtors.slice(0, 5) };
  }, [customerSummaries]);

  const activeSummary = useMemo(
    () => customerSummaries.find((s) => s.customer.id === selectedId) || customerSummaries[0],
    [customerSummaries, selectedId],
  );

  const filteredCustomers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return customerSummaries.filter(({ customer, advance, isOverdue }) => {
      if (q && !customer.name.toLowerCase().includes(q)) return false;
      if (custFilter === 'overdue') return isOverdue;
      if (custFilter === 'advance') return advance > 0;
      return true;
    });
  }, [customerSummaries, searchQuery, custFilter]);

  const openCustomer = (cust: DemoCustomer, nextScreen: Screen = 'customer_detail') => {
    setSelectedId(cust.id);
    setEditName(cust.name);
    setEditPhone(cust.phone);
    setEditNotes(cust.notes);
    setEditConsent(cust.consent_messaging);
    setScreen(nextScreen);
    setDrawerOpen(false);
  };

  const handleAddCustomer = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = newName.trim();
    if (!clean) return;
    const created: DemoCustomer = {
      id: Date.now(),
      name: clean,
      phone: newPhone.trim(),
      notes: newNotes.trim(),
      consent_messaging: newConsent,
      overdue: false,
      risk: { level: 'unknown', probability: null, reasons: ['Not enough history yet (needs 3 credits)'] },
      entries: [],
    };
    setCustomers((prev) => [created, ...prev]);
    setNewName('');
    setNewPhone('');
    setNewNotes('');
    flash(`Added customer "${created.name}"`);
    openCustomer(created, 'customer_detail');
  };

  const handleAddEntry = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSummary) return;
    const amt = Number.parseFloat(entryAmount);
    if (!Number.isFinite(amt) || amt <= 0) {
      flash('Enter a positive rupee amount.');
      return;
    }
    const nextEntry: LedgerEntry = {
      id: Date.now(),
      entry_date: entryDate || '2026-12-13',
      entry_type: entryType,
      amount: Math.round(amt * 100) / 100,
      mode: entryMode,
      note: entryNote.trim(),
    };
    setCustomers((prev) =>
      prev.map((c) =>
        c.id === activeSummary.customer.id
          ? { ...c, entries: [...c.entries, nextEntry] }
          : c,
      ),
    );
    setEntryAmount('');
    setEntryNote('');
    flash('Entry saved.');
  };

  const handleEditSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSummary || !editName.trim()) return;
    setCustomers((prev) =>
      prev.map((c) =>
        c.id === activeSummary.customer.id
          ? {
              ...c,
              name: editName.trim(),
              phone: editPhone.trim(),
              notes: editNotes.trim(),
              consent_messaging: editConsent,
            }
          : c,
      ),
    );
    flash('Customer updated.');
    setScreen('customer_detail');
  };

  const handleDeleteConfirm = () => {
    if (!activeSummary) return;
    const remaining = customers.filter((c) => c.id !== activeSummary.customer.id);
    setCustomers(remaining);
    setConfirmOpen(false);
    flash(`Archived "${activeSummary.customer.name}".`);
    if (remaining[0]) setSelectedId(remaining[0].id);
    setScreen('customers');
  };

  const chartMax = Math.max(...MONTHLY_SUMMARY.map((m) => Math.max(m.credit, m.payment)), 1);

  if (screen === 'statement' && activeSummary) {
    const { customer, rowsAsc, balance, totalCredits, totalPayments } = activeSummary;
    return (
      <div style={{ background: '#ffffff', color: '#000000', minHeight: '100vh', padding: '28px 18px 40px' }}>
        <style>{'@media print { .no-print { display: none !important; } }'}</style>
        <div style={{ maxWidth: 900, margin: '0 auto' }}>
          <div className="no-print" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 10, marginBottom: 24 }}>
            <button
              type="button"
              onClick={() => setScreen('customer_detail')}
              className="sk-btn"
              style={{ border: '1px solid #000', background: '#fff', color: '#000' }}
            >
              ← {t('back_to_customer')}
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="sk-btn"
              style={{ background: '#000', color: '#fff' }}
            >
              {t('print_save_pdf')}
            </button>
          </div>

          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              gap: 16,
              paddingBottom: 18,
              marginBottom: 22,
              borderBottom: '1.5px solid #000',
            }}
          >
            <div>
              <h1 className="font-display" style={{ fontSize: 24 }}>Kaveri Kirana Stores</h1>
              <div style={{ fontSize: 13, color: '#222' }}>{t('account_statement')}</div>
            </div>
            <div style={{ fontSize: 13, textAlign: 'right' }}>
              <div><strong>{t('customer_name')}:</strong> {customer.name}</div>
              <div><strong>{t('phone_label')}:</strong> {customer.phone || '-'}</div>
              <div style={{ color: '#333' }}>{t('generated_on')}: <span className="sk-nowrap tabular-nums">2026-12-13</span></div>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14, marginBottom: 22 }}>
            {[
              { label: t('total_credits'), value: totalCredits },
              { label: t('total_payments'), value: totalPayments },
              { label: t('net_balance'), value: balance },
            ].map((b) => (
              <div key={b.label} style={{ border: '1px solid #111', borderRadius: 12, padding: '14px 16px' }}>
                <div className="font-mono-label" style={{ color: '#333', marginBottom: 4 }}>{b.label}</div>
                <div className="font-display tabular-nums" style={{ fontSize: 18 }}>Rs. {b.value.toFixed(2)}</div>
              </div>
            ))}
          </div>

          <div className="sk-table-wrap">
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr>
                  {[t('date_label'), t('entry_type'), t('amount_rs'), t('mode_optional'), t('note_optional'), t('running_balance')].map((h, i) => (
                    <th
                      key={h}
                      style={{
                        border: '1px solid #222',
                        padding: '9px 11px',
                        background: '#f3f3f3',
                        textAlign: i === 5 ? 'right' : 'left',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rowsAsc.map((r) => (
                  <tr key={r.entry.id}>
                    <td style={{ border: '1px solid #222', padding: '9px 11px', whiteSpace: 'nowrap' }} className="tabular-nums">{r.entry.entry_date}</td>
                    <td style={{ border: '1px solid #222', padding: '9px 11px' }}>{t(r.entry.entry_type)}</td>
                    <td style={{ border: '1px solid #222', padding: '9px 11px', whiteSpace: 'nowrap' }} className="tabular-nums">Rs. {r.entry.amount.toFixed(2)}</td>
                    <td style={{ border: '1px solid #222', padding: '9px 11px' }}>{r.entry.mode || '-'}</td>
                    <td style={{ border: '1px solid #222', padding: '9px 11px' }}>{r.entry.note || '-'}</td>
                    <td style={{ border: '1px solid #222', padding: '9px 11px', textAlign: 'right', whiteSpace: 'nowrap', fontWeight: 700 }} className="tabular-nums">
                      Rs. {r.running_balance.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  const isAuthScreen = screen === 'login' || screen === 'register';

  const previewRibbon = (
    <div
      style={{
        background: 'var(--surface)',
        borderBottom: '1px solid var(--rule)',
        padding: '8px 14px',
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 8,
      }}
    >
      <span className="font-mono-label" style={{ color: 'var(--mute)' }}>
        Preview Screens
      </span>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {ALL_SCREENS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              setScreen(item.id);
              setDrawerOpen(false);
            }}
            className={`sk-pill-btn ${screen === item.id ? 'is-active' : ''}`}
            style={{ minHeight: 32, padding: '4px 12px', border: '1px solid var(--rule)' }}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );

  return (
    <>
      <div className="atelier-ambient-backdrop" aria-hidden="true" />
      {previewRibbon}

      {toastMsg && (
        <div className="sk-toast-viewport" role="status" aria-live="polite">
          <div className="sk-toast is-open">
            <span style={{ fontSize: 13, fontWeight: 600 }}>{toastMsg}</span>
            <button
              type="button"
              onClick={() => setToastMsg(null)}
              className="sk-btn sk-btn-sm"
              style={{ background: 'transparent', color: 'var(--monolith-ink)', minHeight: 30, padding: '2px 8px' }}
              aria-label="Dismiss"
            >
              ×
            </button>
          </div>
        </div>
      )}

      {isAuthScreen ? (
        <div className="sk-auth-col">
          <header className="sk-topbar">
            <button
              type="button"
              onClick={() => setScreen('dashboard')}
              style={{ display: 'flex', alignItems: 'center', gap: 10, background: 'transparent', border: 0, color: 'var(--ink)', cursor: 'pointer' }}
            >
              <span className="sk-brand-mark" style={{ background: 'var(--accent)', color: 'var(--accent-ink)' }}>S</span>
              <span className="font-display" style={{ fontSize: 18 }}>SmartKhata</span>
            </button>

            <div className="sk-topbar-right">
              <div className="sk-pill-group" role="group" aria-label="Surface theme">
                <button
                  type="button"
                  onClick={() => setThemeMode('light')}
                  className={`sk-pill-btn ${themeMode === 'light' ? 'is-active' : ''}`}
                >
                  {t('theme_light')}
                </button>
                <button
                  type="button"
                  onClick={() => setThemeMode('dark')}
                  className={`sk-pill-btn ${themeMode === 'dark' ? 'is-active' : ''}`}
                >
                  {t('theme_dark')}
                </button>
              </div>
              <select
                className="sk-select sk-select-compact sk-hide-xs"
                value={preset}
                onChange={(e) => setPreset(e.target.value as Preset)}
                aria-label="Color palette"
              >
                <option value="atelier-indigo">{t('palette_cobalt')}</option>
                <option value="crextio-gold">{t('palette_amber')}</option>
                <option value="piship-parchment">{t('palette_parchment')}</option>
                <option value="obsidian-noir">{t('palette_mono')}</option>
              </select>
              <button
                type="button"
                onClick={() => setLang((l) => (l === 'en' ? 'ta' : 'en'))}
                className="sk-btn sk-btn-outline sk-btn-sm"
              >
                {lang === 'en' ? 'தமிழ்' : 'EN'}
              </button>
            </div>
          </header>

          <main className="sk-grid">
            <div className="bento-card sk-grid sk-grid-auth sk-auth-shell">
              <div className="sk-auth-form-pane">
                <div>
                  <div className="font-mono-label" style={{ color: 'var(--accent-display)', marginBottom: 8 }}>
                    SmartKhata
                  </div>
                  <h1 className="font-display" style={{ fontSize: 'var(--step-3)', marginBottom: 8 }}>
                    {screen === 'login' ? t('shop_login') : t('register_your_shop')}
                  </h1>
                  <p style={{ fontSize: 14, color: 'var(--ink-soft)', margin: '0 0 22px' }}>
                    {screen === 'login' ? t('login_subtitle') : t('register_subtitle')}
                  </p>

                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      flash(screen === 'login' ? 'Signed in to Kaveri Kirana Stores' : 'Created shop account');
                      setScreen('dashboard');
                    }}
                    style={{ display: 'flex', flexDirection: 'column', gap: 14 }}
                  >
                    {screen === 'register' && (
                      <>
                        <div>
                          <label className="sk-label">{t('shop_name')}</label>
                          <input type="text" className="sk-input" defaultValue="Kaveri Kirana Stores" required />
                        </div>
                        <div>
                          <label className="sk-label">{t('owner_name')}</label>
                          <input type="text" className="sk-input" defaultValue="Naveen" required />
                        </div>
                      </>
                    )}
                    <div>
                      <label className="sk-label">{t('mobile_number')}</label>
                      <input type="tel" className="sk-input" defaultValue="9876543210" required />
                    </div>
                    <div>
                      <label className="sk-label">{screen === 'login' ? t('password_label') : t('password_min_8')}</label>
                      <input type="password" className="sk-input" defaultValue="TestPass123" required />
                    </div>
                    <div style={{ paddingTop: 4 }}>
                      <button type="submit" className="sk-btn sk-btn-primary" style={{ width: '100%' }}>
                        <span>{screen === 'login' ? t('sign_in') : t('create_shop_account')}</span>
                        <span aria-hidden="true">→</span>
                      </button>
                    </div>
                  </form>
                </div>

                <div style={{ paddingTop: 16, borderTop: '1px solid var(--rule)', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, fontSize: 13, color: 'var(--mute)' }}>
                  <span>{t('auth_tagline')}</span>
                  <button
                    type="button"
                    onClick={() => setScreen(screen === 'login' ? 'register' : 'login')}
                    style={{ background: 'transparent', border: 0, padding: 0, color: 'var(--accent-display)', fontWeight: 700, cursor: 'pointer' }}
                  >
                    {screen === 'login' ? `${t('new_shop_register')} →` : `${t('already_registered')} →`}
                  </button>
                </div>
              </div>

              <div className="sk-auth-visual">
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
                    <span style={{ width: 24, height: 2, background: 'rgba(255,255,255,0.75)' }} />
                    <span className="font-mono-label" style={{ color: 'rgba(255,255,255,0.9)' }}>SmartKhata</span>
                  </div>
                  <h2 className="font-display" style={{ fontSize: 'var(--step-3)', lineHeight: 1.08, marginBottom: 14 }}>
                    {t('auth_tagline')}
                  </h2>
                  <p style={{ fontSize: 14, opacity: 0.92, margin: 0, lineHeight: 1.6 }}>
                    {screen === 'login' ? t('auth_login_desc') : t('auth_register_desc')}
                  </p>
                </div>

                <div className="sk-auth-card-mini">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 6 }}>
                    <span style={{ fontSize: 13, fontWeight: 700 }}>
                      {screen === 'login' ? `${t('credit_given')} & ${t('recovered')}` : `${t('printable_statement')} & ${t('export_csv')}`}
                    </span>
                    <span className="font-mono-label" style={{ color: 'var(--ok)' }}>
                      {screen === 'login' ? 'FIFO' : 'EN / தமிழ்'}
                    </span>
                  </div>
                  <p style={{ margin: 0, fontSize: 12, color: 'var(--mute)' }}>
                    {screen === 'login' ? t('auth_register_desc') : t('auth_login_desc')}
                  </p>
                </div>
              </div>
            </div>
          </main>
        </div>
      ) : (
        <>
          <div
            className={`sk-drawer-backdrop ${drawerOpen ? 'is-open' : ''}`}
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />

          <div className="sk-shell">
            <aside className={`sk-sidebar ${drawerOpen ? 'is-open' : ''}`} aria-label="Primary navigation">
              <div className="sk-sidebar-head">
                <a
                  href="#dashboard"
                  onClick={(e) => {
                    e.preventDefault();
                    setScreen('dashboard');
                    setDrawerOpen(false);
                  }}
                  style={{ display: 'flex', alignItems: 'center', gap: 12, color: '#fff', textDecoration: 'none', minWidth: 0 }}
                >
                  <span className="sk-brand-mark" aria-hidden="true">S</span>
                  <span style={{ minWidth: 0 }}>
                    <span className="font-display" style={{ display: 'block', fontSize: 17, lineHeight: 1.15 }}>SmartKhata</span>
                    <span style={{ display: 'block', fontSize: 12, opacity: 0.86, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      Kaveri Kirana Stores
                    </span>
                  </span>
                </a>
                <button
                  type="button"
                  className="sk-drawer-close"
                  onClick={() => setDrawerOpen(false)}
                  aria-label={t('close_menu')}
                >
                  ×
                </button>
              </div>

              <nav className="sk-sidebar-nav" aria-label="Workspace links">
                <a
                  href="#dashboard"
                  onClick={(e) => {
                    e.preventDefault();
                    setScreen('dashboard');
                    setDrawerOpen(false);
                  }}
                  className={`sk-side-link ${screen === 'dashboard' ? 'is-active' : ''}`}
                >
                  <span>{t('dashboard')}</span>
                </a>
                <a
                  href="#customers"
                  onClick={(e) => {
                    e.preventDefault();
                    setScreen('customers');
                    setDrawerOpen(false);
                  }}
                  className={`sk-side-link ${['customers', 'customer_detail', 'customer_edit'].includes(screen) ? 'is-active' : ''}`}
                >
                  <span>{t('customers')}</span>
                </a>
                <a
                  href="#export"
                  onClick={(e) => {
                    e.preventDefault();
                    flash('Downloaded smartkhata_entries.csv');
                    setDrawerOpen(false);
                  }}
                  className="sk-side-link"
                >
                  <span>{t('export_csv')}</span>
                </a>
              </nav>

              <div className="sk-sidebar-foot">
                <div className="sk-mobile-drawer-tools">
                  <select
                    className="sk-select"
                    style={{ minHeight: 44, borderRadius: 'var(--r-pill)', background: 'rgba(255,255,255,0.14)', color: '#fff', borderColor: 'rgba(255,255,255,0.24)' }}
                    value={preset}
                    onChange={(e) => setPreset(e.target.value as Preset)}
                    aria-label="Color palette"
                  >
                    <option value="atelier-indigo" style={{ color: '#0f1121' }}>{t('palette_cobalt')}</option>
                    <option value="crextio-gold" style={{ color: '#0f1121' }}>{t('palette_amber')}</option>
                    <option value="piship-parchment" style={{ color: '#0f1121' }}>{t('palette_parchment')}</option>
                    <option value="obsidian-noir" style={{ color: '#0f1121' }}>{t('palette_mono')}</option>
                  </select>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setDrawerOpen(false);
                    setScreen('login');
                  }}
                  className="sk-side-logout"
                >
                  <span>{t('logout')}</span>
                  <span aria-hidden="true">↗</span>
                </button>
              </div>
            </aside>

            <div className="sk-main-col">
              <header className="sk-topbar">
                <div className="sk-topbar-left">
                  <button
                    type="button"
                    className="sk-menu-trigger"
                    onClick={() => setDrawerOpen(true)}
                    aria-label={t('open_menu')}
                    aria-expanded={drawerOpen}
                  >
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                      <line x1="4" y1="7" x2="20" y2="7" />
                      <line x1="4" y1="12" x2="20" y2="12" />
                      <line x1="4" y1="17" x2="20" y2="17" />
                    </svg>
                  </button>

                  <div className="sk-breadcrumb">
                    <a
                      href="#dashboard"
                      onClick={(e) => {
                        e.preventDefault();
                        setScreen('dashboard');
                      }}
                      className="font-display"
                      style={{ color: 'var(--ink)', fontSize: 16, textDecoration: 'none', whiteSpace: 'nowrap' }}
                    >
                      SmartKhata
                    </a>
                    <span className="sk-breadcrumb-sep" aria-hidden="true">/</span>
                    <span className="sk-breadcrumb-shop">Kaveri Kirana Stores</span>
                  </div>

                  <button
                    type="button"
                    className="sk-btn sk-btn-outline sk-btn-sm sk-topbar-cmd"
                    onClick={() => {
                      setCmdOpen(true);
                      setCmdQuery('');
                    }}
                  >
                    <span>{t('command_palette')}</span>
                    <kbd className="font-mono-label" style={{ fontSize: 10, opacity: 0.75 }}>Ctrl+K</kbd>
                  </button>
                </div>

                <div className="sk-topbar-right">
                  <div className="sk-pill-group" role="group" aria-label="Surface theme">
                    <button
                      type="button"
                      onClick={() => setThemeMode('light')}
                      className={`sk-pill-btn ${themeMode === 'light' ? 'is-active' : ''}`}
                    >
                      {t('theme_light')}
                    </button>
                    <button
                      type="button"
                      onClick={() => setThemeMode('dark')}
                      className={`sk-pill-btn ${themeMode === 'dark' ? 'is-active' : ''}`}
                    >
                      {t('theme_dark')}
                    </button>
                  </div>

                  <select
                    className="sk-select sk-select-compact sk-hide-xs"
                    value={preset}
                    onChange={(e) => setPreset(e.target.value as Preset)}
                    aria-label="Color palette"
                  >
                    <option value="atelier-indigo">{t('palette_cobalt')}</option>
                    <option value="crextio-gold">{t('palette_amber')}</option>
                    <option value="piship-parchment">{t('palette_parchment')}</option>
                    <option value="obsidian-noir">{t('palette_mono')}</option>
                  </select>

                  <button
                    type="button"
                    onClick={() => setLang((l) => (l === 'en' ? 'ta' : 'en'))}
                    className="sk-btn sk-btn-outline sk-btn-sm"
                  >
                    {lang === 'en' ? 'தமிழ்' : 'EN'}
                  </button>

                  <button
                    type="button"
                    className="sk-btn sk-btn-outline sk-btn-sm sk-hide-xs"
                    onClick={() => setShortcutsOpen(true)}
                    aria-label={t('shortcuts_title')}
                  >
                    ?
                  </button>
                </div>
              </header>

              <main id="main-content" className="sk-grid">
                {screen === 'dashboard' && (
                  <>
                    <section className="bento-card bento-pad">
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
                        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-end', gap: 16 }}>
                          <div>
                            <div className="font-mono-label" style={{ color: 'var(--accent-display)', marginBottom: 6 }}>
                              {t('dashboard')} · Naveen
                            </div>
                            <h1 className="font-display" style={{ fontSize: 'var(--step-3)' }}>
                              Kaveri Kirana Stores
                            </h1>
                          </div>
                          <button
                            type="button"
                            onClick={() => flash('Downloaded smartkhata_entries.csv')}
                            className="sk-btn sk-btn-outline sk-btn-sm"
                          >
                            {t('export_csv')}
                          </button>
                        </div>

                        <div className="sk-actions-grid" aria-label={t('quick_actions')}>
                          <button
                            type="button"
                            onClick={() => {
                              setScreen('customers');
                              window.setTimeout(() => nameInputRef.current?.focus(), 60);
                            }}
                            className="sk-btn sk-btn-primary"
                          >
                            {t('add_customer')}
                          </button>
                          <button type="button" onClick={() => setScreen('customers')} className="sk-btn sk-btn-outline">
                            {t('record_credit')}
                          </button>
                          <button type="button" onClick={() => setScreen('customers')} className="sk-btn sk-btn-outline">
                            {t('record_payment')}
                          </button>
                          <button type="button" onClick={() => setScreen('customers')} className="sk-btn sk-btn-outline">
                            {t('send_reminder')}
                          </button>
                        </div>
                      </div>
                    </section>

                    <section className="sk-grid sk-grid-3">
                      <div className="bento-card bento-pad bento-interactive">
                        <div className="font-mono-label" style={{ color: 'var(--mute)', marginBottom: 10 }}>
                          {t('total_outstanding')}
                        </div>
                        <div className="fs-4 fw-bold font-display tabular-nums">
                          Rs. {dashboardMetrics.total.toFixed(2)}
                        </div>
                        <div style={{ marginTop: 8, fontSize: 13, color: 'var(--mute)' }}>
                          {t('net_balance')}
                        </div>
                      </div>

                      <div className="bento-card bento-pad bento-interactive" style={{ background: 'var(--tint-lavender)' }}>
                        <div className="font-mono-label" style={{ color: 'var(--mute)', marginBottom: 10 }}>
                          {t('customers_with_dues')}
                        </div>
                        <div className="fs-4 fw-bold">{dashboardMetrics.dues}</div>
                        <div style={{ marginTop: 8, fontSize: 13, color: 'var(--ink-soft)' }}>
                          {t('active_credit_accounts')}
                        </div>
                      </div>

                      <div className="bento-card bento-pad bento-interactive" style={{ background: 'var(--tint-blush)' }}>
                        <div className="font-mono-label" style={{ color: 'var(--mute)', marginBottom: 10 }}>
                          {t('overdue_customers')}
                        </div>
                        <div className="fs-4 fw-bold text-danger">{dashboardMetrics.overdue}</div>
                        <div style={{ marginTop: 8, fontSize: 13, fontWeight: 600, color: 'var(--hot)' }}>
                          {dashboardMetrics.overdue > 0 ? t('needs_follow_up') : t('all_clear')}
                        </div>
                      </div>
                    </section>

                    <section className="sk-grid sk-grid-split">
                      <div className="bento-card bento-pad">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
                          <h2 className="font-display" style={{ fontSize: 'var(--step-2)' }}>{t('top_debtors')}</h2>
                          <span className="font-mono-label" style={{ color: 'var(--mute)' }}>{t('top_5_label')}</span>
                        </div>
                        <div className="sk-table-wrap">
                          <table className="sk-table">
                            <thead>
                              <tr>
                                <th>{t('customer_name')}</th>
                                <th style={{ textAlign: 'right' }}>{t('balance_label')}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {dashboardMetrics.top.map((item) => (
                                <tr key={item.customer.id}>
                                  <td>
                                    <a
                                      href={`#customer-${item.customer.id}`}
                                      onClick={(e) => {
                                        e.preventDefault();
                                        openCustomer(item.customer);
                                      }}
                                      style={{ display: 'inline-flex', alignItems: 'center', gap: 10, fontWeight: 700, color: 'var(--ink)' }}
                                    >
                                      <span className="sk-avatar" aria-hidden="true">{item.customer.name.slice(0, 1).toUpperCase()}</span>
                                      <span>{item.customer.name}</span>
                                    </a>
                                  </td>
                                  <td style={{ textAlign: 'right', fontWeight: 700 }} className="tabular-nums sk-nowrap">
                                    Rs. {item.balance.toFixed(2)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div className="bento-card bento-pad">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
                          <h2 className="font-display" style={{ fontSize: 'var(--step-2)' }}>{t('monthly_chart')}</h2>
                          <span className="font-mono-label" style={{ color: 'var(--mute)' }}>{t('last_6_months')}</span>
                        </div>

                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 16, fontSize: 12, fontWeight: 600, marginBottom: 12 }}>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            <span style={{ width: 10, height: 10, borderRadius: 999, background: 'var(--accent)' }} />
                            {t('credit_given')}
                          </span>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            <span style={{ width: 10, height: 10, borderRadius: 999, background: 'var(--ok)' }} />
                            {t('recovered')}
                          </span>
                        </div>

                        <div style={{ height: 210, display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: 12, alignItems: 'end', paddingTop: 12, borderBottom: '1px solid var(--rule)' }}>
                          {MONTHLY_SUMMARY.map((m) => (
                            <div key={m.label} style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 4, height: '100%' }}>
                              <div
                                title={`${m.label} ${t('credit_given')}: Rs. ${m.credit}`}
                                style={{
                                  width: '38%',
                                  maxWidth: 22,
                                  height: `${Math.max(12, Math.round((m.credit / chartMax) * 100))}%`,
                                  background: 'var(--accent)',
                                  borderRadius: '8px 8px 0 0',
                                }}
                              />
                              <div
                                title={`${m.label} ${t('recovered')}: Rs. ${m.payment}`}
                                style={{
                                  width: '38%',
                                  maxWidth: 22,
                                  height: `${Math.max(12, Math.round((m.payment / chartMax) * 100))}%`,
                                  background: 'var(--ok)',
                                  borderRadius: '8px 8px 0 0',
                                }}
                              />
                            </div>
                          ))}
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: 12, paddingTop: 8 }}>
                          {MONTHLY_SUMMARY.map((m) => (
                            <div key={m.label} className="font-mono-label" style={{ textAlign: 'center', color: 'var(--mute)' }}>
                              {m.label}
                            </div>
                          ))}
                        </div>
                      </div>
                    </section>
                  </>
                )}

                {screen === 'customers' && (
                  <div className="sk-grid sk-grid-detail">
                    <div className="bento-card bento-pad">
                      <div className="font-mono-label" style={{ color: 'var(--accent-display)', marginBottom: 4 }}>
                        {t('customers')}
                      </div>
                      <h1 className="font-display" style={{ fontSize: 'var(--step-2)', marginBottom: 18 }}>
                        {t('add_customer')}
                      </h1>
                      <form onSubmit={handleAddCustomer} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                        <div>
                          <label className="sk-label">{t('customer_name')}</label>
                          <input
                            ref={nameInputRef}
                            type="text"
                            className="sk-input"
                            value={newName}
                            onChange={(e) => setNewName(e.target.value)}
                            placeholder="Anand Stores"
                            required
                          />
                        </div>
                        <div>
                          <label className="sk-label">{t('mobile_optional')}</label>
                          <input
                            type="tel"
                            className="sk-input"
                            value={newPhone}
                            onChange={(e) => setNewPhone(e.target.value)}
                            placeholder="9876543210"
                          />
                        </div>
                        <div>
                          <label className="sk-label">{t('notes_optional')}</label>
                          <textarea
                            className="sk-textarea"
                            rows={2}
                            value={newNotes}
                            onChange={(e) => setNewNotes(e.target.value)}
                          />
                        </div>
                        <label className="sk-check">
                          <input
                            type="checkbox"
                            checked={newConsent}
                            onChange={(e) => setNewConsent(e.target.checked)}
                          />
                          <span>{t('consent_checkbox')}</span>
                        </label>
                        <button type="submit" className="sk-btn sk-btn-primary" style={{ width: '100%' }}>
                          {t('save_customer')}
                        </button>
                      </form>
                    </div>

                    <div className="bento-card bento-pad">
                      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 14 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                          <h2 className="font-display" style={{ fontSize: 'var(--step-2)' }}>{t('customers')}</h2>
                          <span className="font-mono-label tabular-nums" style={{ color: 'var(--mute)' }}>
                            {filteredCustomers.length}
                          </span>
                        </div>

                        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                          <input
                            type="search"
                            className="sk-input"
                            style={{ minHeight: 40, padding: '8px 14px', fontSize: 13, width: 'min(220px, 100%)', borderRadius: 'var(--r-pill)' }}
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            placeholder={t('search_by_name')}
                          />
                          <button type="button" className="sk-btn sk-btn-outline sk-btn-sm">
                            {t('search')}
                          </button>
                        </div>
                      </div>

                      <div style={{ marginBottom: 16 }}>
                        <div className="sk-pill-group" role="group" aria-label={t('status_label')}>
                          {(['all', 'overdue', 'advance'] as const).map((mode) => (
                            <button
                              key={mode}
                              type="button"
                              onClick={() => setCustFilter(mode)}
                              className={`sk-pill-btn ${custFilter === mode ? 'is-active' : ''}`}
                            >
                              {t(`filter_${mode}`)}
                            </button>
                          ))}
                        </div>
                      </div>

                      {filteredCustomers.length > 0 ? (
                        <div className="sk-table-wrap">
                          <table className="sk-table sk-cust-table">
                            <thead>
                              <tr>
                                <th>{t('customer_name')}</th>
                                <th style={{ textAlign: 'right' }}>{t('balance_label')}</th>
                                <th>{t('risk_label')}</th>
                                <th>{t('reminders_label')}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {filteredCustomers.map(({ customer, balance, advance, isOverdue }) => (
                                <tr key={customer.id}>
                                  <td className="sk-cust-cell-name">
                                    <a
                                      href={`#cust-${customer.id}`}
                                      onClick={(e) => {
                                        e.preventDefault();
                                        openCustomer(customer);
                                      }}
                                      style={{ display: 'flex', alignItems: 'center', gap: 12, textDecoration: 'none', color: 'var(--ink)' }}
                                    >
                                      <span className="sk-avatar" aria-hidden="true">{customer.name.slice(0, 1).toUpperCase()}</span>
                                      <span style={{ minWidth: 0 }}>
                                        <span style={{ display: 'block', fontWeight: 700 }}>{customer.name}</span>
                                        <span style={{ display: 'block', fontSize: 12, color: 'var(--mute)' }} className="tabular-nums">
                                          {customer.phone || '-'}
                                        </span>
                                      </span>
                                    </a>
                                  </td>
                                  <td className="sk-cust-cell-bal tabular-nums sk-nowrap" style={{ textAlign: 'right' }}>
                                    <div style={{ fontWeight: 700 }}>Rs. {balance.toFixed(2)}</div>
                                    <div style={{ fontSize: 12, fontWeight: 600, color: isOverdue ? 'var(--hot)' : advance > 0 ? 'var(--ok)' : 'var(--mute)' }}>
                                      {isOverdue ? t('status_overdue') : advance > 0 ? t('status_advance') : balance > 0 ? t('status_due') : t('status_settled')}
                                    </div>
                                  </td>
                                  <td className="sk-cust-cell-meta">
                                    <span className={`badge ${customer.risk.level === 'low' ? 'text-bg-success' : customer.risk.level === 'medium' ? 'text-bg-warning' : customer.risk.level === 'high' ? 'text-bg-danger' : 'text-bg-secondary'}`}>
                                      {t(`risk_${customer.risk.level}`)}
                                    </span>
                                  </td>
                                  <td className="sk-cust-cell-meta">
                                    <span className={`badge ${customer.consent_messaging ? 'text-bg-success' : 'text-bg-secondary'}`}>
                                      {customer.consent_messaging ? t('consent_given') : t('no_consent')}
                                    </span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : (
                        <div className="sk-empty">{t('no_filtered_matches')}</div>
                      )}
                    </div>
                  </div>
                )}

                {screen === 'customer_detail' && activeSummary && (
                  <>
                    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
                      <button type="button" onClick={() => setScreen('customers')} className="sk-btn sk-btn-outline sk-btn-sm">
                        ← {t('all_customers')}
                      </button>
                      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                        <button type="button" onClick={() => setScreen('statement')} className="sk-btn sk-btn-outline sk-btn-sm">
                          {t('printable_statement')}
                        </button>
                        <button
                          type="button"
                          onClick={() => openCustomer(activeSummary.customer, 'customer_edit')}
                          className="sk-btn sk-btn-outline sk-btn-sm"
                        >
                          {t('edit')}
                        </button>
                        <button type="button" onClick={() => setConfirmOpen(true)} className="sk-btn sk-btn-danger sk-btn-sm">
                          {t('delete')}
                        </button>
                      </div>
                    </div>

                    <section className="bento-card bento-pad">
                      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-start', gap: 18 }}>
                        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 14, minWidth: 0, flex: '1 1 280px' }}>
                          <span className="sk-avatar sk-avatar-lg" aria-hidden="true">
                            {activeSummary.customer.name.slice(0, 1).toUpperCase()}
                          </span>
                          <div>
                            <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
                              <h1 className="font-display" style={{ fontSize: 'var(--step-3)' }}>
                                {activeSummary.customer.name}
                              </h1>
                              <span className={`badge ${activeSummary.customer.consent_messaging ? 'text-bg-success' : 'text-bg-secondary'}`}>
                                {activeSummary.customer.consent_messaging ? t('consent_given') : t('no_consent')}
                              </span>
                              {activeSummary.isOverdue && (
                                <span className="badge text-bg-danger">{t('status_overdue')}</span>
                              )}
                            </div>
                            <p style={{ margin: '0 0 4px', fontSize: 14, color: 'var(--ink-soft)' }}>
                              <strong>{t('phone_label')}:</strong> <span className="tabular-nums">{activeSummary.customer.phone || '-'}</span>
                            </p>
                            {activeSummary.customer.notes && (
                              <p style={{ margin: 0, fontSize: 14, color: 'var(--mute)' }}>
                                <strong>{t('notes_label')}:</strong> {activeSummary.customer.notes}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="sk-detail-balance">
                          <div className="font-mono-label" style={{ color: 'var(--mute)', marginBottom: 4 }}>
                            {t('net_balance')}
                          </div>
                          <div id="balance" className="fs-4 fw-bold font-display tabular-nums sk-nowrap">
                            Rs. {activeSummary.balance.toFixed(2)}
                          </div>
                          {activeSummary.advance > 0 && (
                            <div style={{ color: 'var(--ok)', fontSize: 13, fontWeight: 700, marginTop: 4 }} className="tabular-nums sk-nowrap">
                              {t('status_advance')}: Rs. {activeSummary.advance.toFixed(2)}
                            </div>
                          )}
                        </div>
                      </div>
                    </section>

                    <div className="sk-grid sk-grid-detail">
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
                        <div className="bento-card bento-pad">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                            <h2 className="font-display" style={{ fontSize: 'var(--step-2)' }}>{t('late_payment_risk')}</h2>
                            <span className={`badge ${activeSummary.customer.risk.level === 'low' ? 'text-bg-success' : activeSummary.customer.risk.level === 'medium' ? 'text-bg-warning' : activeSummary.customer.risk.level === 'high' ? 'text-bg-danger' : 'text-bg-secondary'}`}>
                              {t(`risk_${activeSummary.customer.risk.level}`)}
                            </span>
                          </div>
                          {activeSummary.customer.risk.probability !== null && (
                            <>
                              <p style={{ margin: '0 0 8px', fontSize: 13, color: 'var(--ink-soft)' }}>
                                {t('estimated_late_prob')}: <strong className="tabular-nums">{Math.round(activeSummary.customer.risk.probability * 100)}%</strong>
                              </p>
                              <div className="hatched-track" style={{ marginBottom: 12 }}>
                                <div className="hatched-fill" style={{ width: `${Math.round(activeSummary.customer.risk.probability * 100)}%` }} />
                              </div>
                            </>
                          )}
                          <ul style={{ margin: '0 0 10px', paddingLeft: 18, fontSize: 13, color: 'var(--ink-soft)' }}>
                            {activeSummary.customer.risk.reasons.map((r) => <li key={r}>{r}</li>)}
                          </ul>
                          <p style={{ margin: 0, fontSize: 12, color: 'var(--mute)' }}>
                            {t('risk_advisory')}
                          </p>
                        </div>

                        <div className="bento-card bento-pad">
                          <h2 className="font-display" style={{ fontSize: 'var(--step-2)', marginBottom: 16 }}>
                            {t('add_entry')}
                          </h2>
                          <form onSubmit={handleAddEntry} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                            <div>
                              <label className="sk-label">{t('entry_type')}</label>
                              <select className="sk-select" value={entryType} onChange={(e) => setEntryType(e.target.value as 'credit' | 'payment')}>
                                <option value="credit">{t('credit')}</option>
                                <option value="payment">{t('payment')}</option>
                              </select>
                            </div>
                            <div>
                              <label className="sk-label">{t('amount_rs')}</label>
                              <input type="text" inputMode="decimal" className="sk-input" value={entryAmount} onChange={(e) => setEntryAmount(e.target.value)} placeholder="0.00" required />
                            </div>
                            <div>
                              <label className="sk-label">{t('date_label')}</label>
                              <input type="date" className="sk-input" value={entryDate} onChange={(e) => setEntryDate(e.target.value)} />
                            </div>
                            <div>
                              <label className="sk-label">{t('mode_optional')}</label>
                              <select className="sk-select" value={entryMode} onChange={(e) => setEntryMode(e.target.value)}>
                                <option value="">--</option>
                                <option value="cash">{t('mode_cash')}</option>
                                <option value="upi">{t('mode_upi')}</option>
                                <option value="other">{t('mode_other')}</option>
                              </select>
                            </div>
                            <div>
                              <label className="sk-label">{t('note_optional')}</label>
                              <input type="text" className="sk-input" value={entryNote} onChange={(e) => setEntryNote(e.target.value)} maxLength={200} />
                            </div>
                            <button type="submit" className="sk-btn sk-btn-primary" style={{ width: '100%' }}>
                              {t('save_entry')}
                            </button>
                          </form>
                        </div>

                        <div className="bento-card bento-pad">
                          <h2 className="font-display" style={{ fontSize: 'var(--step-2)', marginBottom: 16 }}>
                            {t('whatsapp_reminder')}
                          </h2>
                          <div className="sk-two-col" style={{ marginBottom: 14 }}>
                            <div>
                              <label className="sk-label">{t('language_label')}</label>
                              <select className="sk-select" value={remLang} onChange={(e) => setRemLang(e.target.value as 'en' | 'ta')}>
                                <option value="en">{t('lang_english')}</option>
                                <option value="ta">{t('lang_tamil')}</option>
                              </select>
                            </div>
                            <div>
                              <label className="sk-label">{t('tone_label')}</label>
                              <select className="sk-select" value={remTone} onChange={(e) => setRemTone(e.target.value as 'polite' | 'firm')}>
                                <option value="polite">{t('tone_polite')}</option>
                                <option value="firm">{t('tone_firm')}</option>
                              </select>
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={!(activeSummary.customer.consent_messaging && activeSummary.customer.phone && activeSummary.balance > 0)}
                            onClick={() => flash(`Prepared WhatsApp reminder (${remLang.toUpperCase()} / ${remTone})`)}
                            className="sk-btn sk-btn-success"
                            style={{ width: '100%' }}
                          >
                            {t('send_reminder')}
                          </button>
                          {!(activeSummary.customer.consent_messaging && activeSummary.customer.phone && activeSummary.balance > 0) && (
                            <p style={{ margin: '10px 0 0', fontSize: 12, color: 'var(--mute)' }}>
                              {!activeSummary.customer.consent_messaging
                                ? t('need_consent_msg')
                                : !activeSummary.customer.phone
                                  ? t('need_phone_msg')
                                  : t('need_balance_msg')}
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="bento-card bento-pad">
                        <h2 className="font-display" style={{ fontSize: 'var(--step-2)', marginBottom: 16 }}>
                          {t('ledger_entries')}
                        </h2>
                        <div className="sk-table-wrap">
                          <table className="sk-table">
                            <thead>
                              <tr>
                                <th>{t('date_label')}</th>
                                <th>{t('entry_type')}</th>
                                <th>{t('amount_rs')}</th>
                                <th>{t('mode_optional')}</th>
                                <th>{t('note_optional')}</th>
                                <th style={{ textAlign: 'right' }}>{t('running_balance')}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {activeSummary.rowsDesc.map((row) => (
                                <tr key={row.entry.id}>
                                  <td className="tabular-nums sk-nowrap">{row.entry.entry_date}</td>
                                  <td>
                                    <span className={`badge ${row.entry.entry_type === 'credit' ? 'text-bg-warning' : 'text-bg-success'}`}>
                                      {t(row.entry.entry_type)}
                                    </span>
                                  </td>
                                  <td className="tabular-nums sk-nowrap">Rs. {row.entry.amount.toFixed(2)}</td>
                                  <td className="sk-nowrap">{row.entry.mode || '-'}</td>
                                  <td>{row.entry.note || '-'}</td>
                                  <td style={{ textAlign: 'right', fontWeight: 700 }} className="tabular-nums sk-nowrap">
                                    Rs. {row.running_balance.toFixed(2)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {screen === 'customer_edit' && activeSummary && (
                  <div className="bento-card bento-pad" style={{ maxWidth: 620, width: '100%', margin: '0 auto' }}>
                    <div className="font-mono-label" style={{ color: 'var(--accent-display)', marginBottom: 6 }}>
                      {activeSummary.customer.name}
                    </div>
                    <h1 className="font-display" style={{ fontSize: 'var(--step-3)', marginBottom: 20 }}>
                      {t('edit_customer')}
                    </h1>
                    <form onSubmit={handleEditSave} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                      <div>
                        <label className="sk-label">{t('customer_name')}</label>
                        <input type="text" className="sk-input" value={editName} onChange={(e) => setEditName(e.target.value)} required />
                      </div>
                      <div>
                        <label className="sk-label">{t('mobile_optional')}</label>
                        <input type="tel" className="sk-input" value={editPhone} onChange={(e) => setEditPhone(e.target.value)} />
                      </div>
                      <div>
                        <label className="sk-label">{t('notes_optional')}</label>
                        <textarea className="sk-textarea" rows={3} value={editNotes} onChange={(e) => setEditNotes(e.target.value)} />
                      </div>
                      <label className="sk-check">
                        <input type="checkbox" checked={editConsent} onChange={(e) => setEditConsent(e.target.checked)} />
                        <span>{t('consent_checkbox')}</span>
                      </label>
                      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', paddingTop: 8 }}>
                        <button type="submit" className="sk-btn sk-btn-primary">{t('save_changes')}</button>
                        <button type="button" onClick={() => setScreen('customer_detail')} className="sk-btn sk-btn-outline">{t('cancel')}</button>
                      </div>
                    </form>
                  </div>
                )}

                {screen === '404' && (
                  <div className="bento-card bento-pad" style={{ maxWidth: 520, width: '100%', margin: '32px auto', textAlign: 'center' }}>
                    <div className="font-mono-label" style={{ color: 'var(--accent-display)', marginBottom: 8 }}>404</div>
                    <h1 className="font-display" style={{ fontSize: 'var(--step-3)', marginBottom: 10 }}>{t('page_not_found')}</h1>
                    <p style={{ color: 'var(--ink-soft)', margin: '0 0 24px', fontSize: 14 }}>
                      {t('page_not_found_desc')}
                    </p>
                    <button type="button" onClick={() => setScreen('dashboard')} className="sk-btn sk-btn-primary">
                      {t('back_to_dashboard')}
                    </button>
                  </div>
                )}

                {screen === '500' && (
                  <div className="bento-card bento-pad" style={{ maxWidth: 520, width: '100%', margin: '32px auto', textAlign: 'center' }}>
                    <div className="font-mono-label" style={{ color: 'var(--hot)', marginBottom: 8 }}>500</div>
                    <h1 className="font-display" style={{ fontSize: 'var(--step-3)', marginBottom: 10 }}>{t('something_went_wrong')}</h1>
                    <p style={{ color: 'var(--ink-soft)', margin: '0 0 24px', fontSize: 14 }}>
                      {t('something_went_wrong_desc')}
                    </p>
                    <button type="button" onClick={() => setScreen('dashboard')} className="sk-btn sk-btn-primary">
                      {t('back_to_dashboard')}
                    </button>
                  </div>
                )}
              </main>
            </div>
          </div>
        </>
      )}

      {cmdOpen && (
        <div className="sk-modal-backdrop is-open" onClick={() => setCmdOpen(false)}>
          <div className="sk-modal-card" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '12px 16px', borderBottom: '1px solid var(--rule)' }}>
              <input
                type="text"
                autoFocus
                className="sk-input"
                style={{ border: 0, background: 'transparent', padding: '4px 0', boxShadow: 'none' }}
                placeholder={t('command_placeholder')}
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
              />
              <button type="button" className="sk-btn sk-btn-outline sk-btn-sm" onClick={() => setCmdOpen(false)}>
                Esc
              </button>
            </div>
            <div>
              {[
                { label: t('dashboard'), tag: 'GO', action: () => setScreen('dashboard') },
                { label: t('customers'), tag: 'GO', action: () => setScreen('customers') },
                { label: 'தமிழ் / EN', tag: 'LANG', action: () => setLang((l) => (l === 'en' ? 'ta' : 'en')) },
                { label: `${t('theme_light')} / ${t('theme_dark')}`, tag: 'THEME', action: () => setThemeMode((m) => (m === 'light' ? 'dark' : 'light')) },
              ]
                .filter((i) => !cmdQuery || i.label.toLowerCase().includes(cmdQuery.toLowerCase()))
                .map((item) => (
                  <button
                    key={item.label}
                    type="button"
                    className="sk-cmd-item"
                    onClick={() => {
                      item.action();
                      setCmdOpen(false);
                    }}
                  >
                    <span>{item.label}</span>
                    <span className="font-mono-label" style={{ color: 'var(--mute)' }}>{item.tag}</span>
                  </button>
                ))}
            </div>
          </div>
        </div>
      )}

      {shortcutsOpen && (
        <div className="sk-modal-backdrop is-open" onClick={() => setShortcutsOpen(false)}>
          <div className="sk-modal-card bento-pad" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 12, borderBottom: '1px solid var(--rule)', marginBottom: 14 }}>
              <h3 className="font-display" style={{ fontSize: 'var(--step-2)' }}>{t('shortcuts_title')}</h3>
              <button type="button" className="sk-btn sk-btn-outline sk-btn-sm" onClick={() => setShortcutsOpen(false)}>Esc</button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12, fontSize: 14 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>{t('command_palette')}</span>
                <kbd className="font-mono-label" style={{ padding: '4px 8px', background: 'var(--paper-2)', border: '1px solid var(--rule)', borderRadius: 8 }}>
                  Ctrl / Cmd + K
                </kbd>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>{t('shortcuts_title')}</span>
                <kbd className="font-mono-label" style={{ padding: '4px 8px', background: 'var(--paper-2)', border: '1px solid var(--rule)', borderRadius: 8 }}>
                  ?
                </kbd>
              </div>
            </div>
          </div>
        </div>
      )}

      {confirmOpen && (
        <div className="sk-modal-backdrop is-open" onClick={() => setConfirmOpen(false)}>
          <div className="sk-modal-card bento-pad" style={{ maxWidth: 440 }} onClick={(e) => e.stopPropagation()}>
            <h3 className="font-display" style={{ fontSize: 'var(--step-2)', marginBottom: 8 }}>
              {t('confirm_delete_title')}
            </h3>
            <p style={{ fontSize: 14, color: 'var(--ink-soft)', margin: '0 0 20px' }}>
              {t('confirm_delete_body')}
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button type="button" className="sk-btn sk-btn-outline" onClick={() => setConfirmOpen(false)}>
                {t('cancel')}
              </button>
              <button
                type="button"
                className="sk-btn sk-btn-danger"
                style={{ background: 'var(--hot)', color: '#fff', borderColor: 'var(--hot)' }}
                onClick={handleDeleteConfirm}
              >
                {t('confirm')}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
