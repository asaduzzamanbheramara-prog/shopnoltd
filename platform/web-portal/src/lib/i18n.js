import { useEffect, useState } from 'react'
const STORAGE_KEY = 'shopno_locale'
const CHANGE_EVENT = 'shopno:locale-change'
export const SUPPORTED_LOCALES = Object.freeze([{ code: 'en', label: 'English' }, { code: 'bn', label: 'বাংলা' }])
const translations = { bn: {
'About':'পরিচিতি','AI':'এআই','Affiliate & Tools':'অ্যাফিলিয়েট ও টুলস','Advertise':'বিজ্ঞাপন','Android Cloud':'অ্যান্ড্রয়েড ক্লাউড','Automation':'অটোমেশন','Blog':'ব্লগ','Connect Device':'ডিভাইস সংযোগ','Contact':'যোগাযোগ','Create Website':'ওয়েবসাইট তৈরি','Discover':'আবিষ্কার','Domains':'ডোমেইন','Downloads':'ডাউনলোড','Feed':'ফিড','Interior':'ইন্টেরিয়র','Offers':'অফার','Phone':'ফোন','Pricing':'মূল্য','Profiles':'প্রোফাইল','Services':'সেবাসমূহ','VPN':'ভিপিএন','Work':'কাজ','Language':'ভাষা','Main navigation':'প্রধান নেভিগেশন','Install Shopnoltd':'Shopnoltd ইনস্টল করুন','Menu':'মেনু','Close':'বন্ধ','Login':'লগইন','Register':'নিবন্ধন','Dashboard':'ড্যাশবোর্ড','Platform Accounts':'প্ল্যাটফর্ম অ্যাকাউন্ট','Platform Directory':'প্ল্যাটফর্ম তালিকা','Create Work':'কাজ তৈরি','My Created Work':'আমার তৈরি কাজ','Refer & Earn':'রেফার করুন ও আয় করুন','Wallet':'ওয়ালেট','Transactions':'লেনদেন','Exchange':'এক্সচেঞ্জ','Notifications':'নোটিফিকেশন','Account':'অ্যাকাউন্ট','My Domains':'আমার ডোমেইন','My Active Works':'আমার চলমান কাজ','My Submission':'আমার জমা','Work Review':'কাজ পর্যালোচনা','My Blog':'আমার ব্লগ','Admin':'অ্যাডমিন','Authorized Devices':'অনুমোদিত ডিভাইস','Analytics':'অ্যানালিটিক্স','Advertising Control':'বিজ্ঞাপন নিয়ন্ত্রণ','Payment Accounts':'পেমেন্ট অ্যাকাউন্ট','Database':'ডেটাবেস','Task Rates':'কাজের রেট','Work Marketplace':'কাজের মার্কেটপ্লেস','Referral Rewards':'রেফারেল পুরস্কার','Infrastructure':'ইনফ্রাস্ট্রাকচার','Profile Videos':'প্রোফাইল ভিডিও','Service Orders':'সেবা অর্ডার','Logout':'লগআউট','Shopnoltd Services':'Shopnoltd সেবাসমূহ','Business Applications':'ব্যবসায়িক অ্যাপ্লিকেশন','Connected Platforms':'সংযুক্ত প্ল্যাটফর্ম','Administration':'প্রশাসন','All':'সব','Search services, tools or integrations…':'সেবা, টুল বা ইন্টিগ্রেশন খুঁজুন…','Search services':'সেবা খুঁজুন','Filter by category':'ক্যাটাগরি অনুযায়ী বাছাই','Open administration':'প্রশাসন খুলুন','Create application':'অ্যাপ্লিকেশন তৈরি','Configure integration':'ইন্টিগ্রেশন কনফিগার','Open workspace':'ওয়ার্কস্পেস খুলুন','Open service':'সেবা খুলুন'
}}
export function getLocale() {
 if (typeof window === 'undefined') return 'en'
 try { const saved=window.localStorage.getItem(STORAGE_KEY); return SUPPORTED_LOCALES.some(item=>item.code===saved)?saved:'en' } catch { return 'en' }
}
export function setLocale(locale) {
 const next=SUPPORTED_LOCALES.some(item=>item.code===locale)?locale:'en'
 if (typeof window !== 'undefined') { try { window.localStorage.setItem(STORAGE_KEY,next) } catch {} window.dispatchEvent(new Event(CHANGE_EVENT)) }
 return next
}
export function useLocale() {
 const [locale,setCurrentLocale]=useState(getLocale)
 useEffect(()=>{ const update=()=>setCurrentLocale(getLocale()); window.addEventListener(CHANGE_EVENT,update); return ()=>window.removeEventListener(CHANGE_EVENT,update) },[])
 return locale
}
export function translate(message,locale='en') { return translations[locale]?.[message] || message }
export function sortByLocale(items,getLabel=item=>item?.name??'',locale='en') {
 const collator=new Intl.Collator(locale,{sensitivity:'base',numeric:true})
 return [...items].sort((a,b)=>collator.compare(getLabel(a),getLabel(b)))
}
