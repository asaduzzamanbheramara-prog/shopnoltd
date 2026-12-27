import React,{useEffect,useState} from 'react'
import {platformApi} from '../lib/platformApi'

export default function ResetEmailStatus(){
 const [rows,setRows]=useState(null),[error,setError]=useState(''),[q,setQ]=useState(''),[mail,setMail]=useState('all')
 useEffect(()=>{platformApi.resetEmailStatus().then(setRows).catch(e=>setError(e.message))},[])
 if(error)return <main style={{padding:32}}>Could not load reset email status: {error}</main>
 if(!rows)return <main style={{padding:32}}>Loading reset email status…</main>
 const shown=rows.filter(r=>(mail==='all'||r.mail===mail)&&(r.email||'').toLowerCase().includes(q.toLowerCase()))
 const count=name=>rows.filter(r=>r.mail===name).length
 const cell={textAlign:'left',padding:'8px 10px',borderTop:'1px solid #e2e8f0'}
 return <main style={{maxWidth:1050,margin:'0 auto',padding:'32px 18px 80px',fontFamily:'system-ui,sans-serif'}}>
  <h1>Reset email status</h1>
  <p>{rows.length} users. {rows.filter(r=>r.password_pending).length} still need a new password. Email status covers only Brevo events carrying the configured password-reset tag in the last 30 days. “none” means no matching tagged event was found; it does not prove that no email was sent.</p>
  <input aria-label="Search email" placeholder="Search email" value={q} onChange={e=>setQ(e.target.value)}/>{' '}
  <select aria-label="Email status" value={mail} onChange={e=>setMail(e.target.value)}>
   <option value="all">All email statuses</option>
   {[...new Set(rows.map(r=>r.mail))].map(n=><option key={n} value={n}>{n} ({count(n)})</option>)}
  </select>
  <div style={{overflowX:'auto',marginTop:16}}><table style={{width:'100%',borderCollapse:'collapse'}}>
   <thead><tr><th style={cell}>Email</th><th style={cell}>Email status</th><th style={cell}>Password</th></tr></thead>
   <tbody>{shown.map(r=><tr key={r.id}><td style={cell}>{r.email||'No email'}</td><td style={cell}>{r.mail}</td><td style={cell}>{r.password_pending?'Update pending':'No update pending'}</td></tr>)}</tbody>
  </table></div>
 </main>
}
