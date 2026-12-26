import React, { useState } from 'react'

const CODES = 'AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' ')
const PRESETS = [['United States', 'US'], ['North America', 'US,CA,MX'], ['Europe', 'GB,DE,FR,IT,ES,NL,SE,PL,CH,IE'], ['South Asia', 'BD,IN,PK,LK,NP'], ['Gulf', 'AE,SA,QA,KW,OM,BH'], ['Worldwide', '']]
const names = new Intl.DisplayNames(['en'], { type: 'region' })
const chip = on => ({ padding: '7px 12px', borderRadius: 999, border: '1px solid ' + (on ? '#0369a1' : '#cbd5e1'), background: on ? '#e0f2fe' : '#fff', color: '#0f172a', font: 'inherit', cursor: 'pointer' })

export default function CountryPicker({ value, onChange }) {
  const [query, setQuery] = useState('')
  const picked = value.split(',').map(x => x.trim()).filter(Boolean)
  const q = query.trim().toLowerCase()
  const matches = q ? CODES.filter(c => !picked.includes(c) && (c.toLowerCase() === q || names.of(c).toLowerCase().includes(q))).slice(0, 8) : []
  const add = code => { if (picked.length < 30) onChange([...picked, code].join(',')); setQuery('') }
  const row = { display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }

  return <fieldset style={{ gridColumn: '1 / -1', border: '1px solid #cbd5e1', borderRadius: 10, padding: 14 }}>
    <legend>Target countries</legend>
    <div style={row}>{PRESETS.map(([label, v]) => <button key={label} type="button" aria-pressed={value === v} style={chip(value === v)} onClick={() => onChange(v)}>{label}</button>)}</div>
    <input aria-label="Search countries" placeholder="Search a country" value={query} onChange={e => setQuery(e.target.value)}
      onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); if (matches[0]) add(matches[0]) } }}
      style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', marginTop: 10, border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit' }} />
    <select aria-label="All countries" value="" onChange={e => add(e.target.value)} style={{ width: '100%', padding: 10, marginTop: 8, borderRadius: 8, font: 'inherit' }}><option value="" disabled>Or choose from all countries</option>{[...CODES].sort((a, b) => names.of(a).localeCompare(names.of(b))).filter(c => !picked.includes(c)).map(c => <option key={c} value={c}>{names.of(c)}</option>)}</select>
    {matches.length > 0 && <div style={row}>{matches.map(c => <button key={c} type="button" style={chip(false)} onClick={() => add(c)}>+ {names.of(c)}</button>)}</div>}
    <div style={row}>{picked.length ? picked.map(c => <button key={c} type="button" style={chip(true)} aria-label={'Remove ' + c} onClick={() => onChange(picked.filter(x => x !== c).join(','))}>{CODES.includes(c) ? names.of(c) : c} ×</button>) : <span>All countries</span>}</div>
    <small style={{ color: '#64748b' }}>{picked.length}/30 selected</small>
  </fieldset>
}
