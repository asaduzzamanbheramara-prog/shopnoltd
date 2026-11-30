const ALLOWED_ORIGINS=new Set(['https://shopnoltd.dpdns.org','https://devices.shopnoltd.dpdns.org']);
async function isEnabled(){const value=await chrome.storage.local.get('enabled');return value.enabled===true;}
async function requireTabPermission(tab){if(!tab?.url)throw new Error('The active tab has no web URL.');const url=new URL(tab.url);if(!['http:','https:'].includes(url.protocol))throw new Error('Only HTTP and HTTPS tabs are supported.');const allowed=await chrome.permissions.contains({origins:[url.origin+'/*']});if(!allowed)throw new Error('This website has not been allowed in the extension popup. Open the target site and grant access there first.');return tab;}
function safeUrl(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:null;}catch{return null;}}
async function activeTab(){const tabs=await chrome.tabs.query({active:true,lastFocusedWindow:true});return tabs[0]||null;}
async function executeOnActiveTab(func,args=[]){const tab=await requireTabPermission(await activeTab());if(!tab?.id)throw new Error('No active tab is available.');const results=await chrome.scripting.executeScript({target:{tabId:tab.id},func,args});return results?.[0]?.result??null;}
chrome.runtime.onMessageExternal.addListener((message,sender,sendResponse)=>{
  (async()=>{try{
    const origin=sender.url?new URL(sender.url).origin:'';if(!ALLOWED_ORIGINS.has(origin))throw new Error('Untrusted Shopnoltd origin.');
    if(!await isEnabled())throw new Error('Browser access is disabled. Enable it from the extension popup first.');
    if(!message||typeof message.type!=='string')throw new Error('Invalid request.');
    if(message.type==='status')return {enabled:true,browser: navigator.userAgent};
    if(message.type==='tabs.list'){const tabs=await chrome.tabs.query({});return {tabs:tabs.map(t=>({id:t.id,title:t.title||'Untitled',url:t.url||'',active:!!t.active}))};}
    if(message.type==='screen.capture'){const tab=await requireTabPermission(await activeTab());if(!tab?.id)throw new Error('No active tab.');return {tab:{id:tab.id,title:tab.title||'',url:tab.url||''},dataUrl:await chrome.tabs.captureVisibleTab(tab.windowId,{format:'jpeg',quality:65})};}
    if(message.type==='tab.click'){const selector=String(message.selector||'').slice(0,500);if(!selector)throw new Error('A CSS selector is required.');return await executeOnActiveTab((s)=>{const el=document.querySelector(s);if(!el)throw new Error('Element not found.');el.click();return {clicked:true,tag:el.tagName};},[selector]);}
    if(message.type==='tab.type'){const selector=String(message.selector||'').slice(0,500);const value=String(message.value??'').slice(0,4000);if(!selector)throw new Error('A CSS selector is required.');return await executeOnActiveTab((s,v)=>{const el=document.querySelector(s);if(!el)throw new Error('Element not found.');if(!('value'in el)&&!el.isContentEditable)throw new Error('Target is not editable.');el.focus();if(el.isContentEditable)el.textContent=v;else{const setter=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),'value')?.set;if(setter)setter.call(el,v);else el.value=v;}el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));return {typed:true};},[selector,value]);}
    if(message.type==='tab.navigate'){const url=safeUrl(message.url);if(!url)throw new Error('Only HTTP and HTTPS navigation is allowed.');const tab=await requireTabPermission(await activeTab());const target=new URL(url);const targetAllowed=await chrome.permissions.contains({origins:[target.origin+'/*']});if(!targetAllowed)throw new Error('Grant access to the destination website from its tab before navigating there.');if(!tab?.id)throw new Error('No active tab.');await chrome.tabs.update(tab.id,{url});return {navigated:true};}
    throw new Error('Unsupported browser command.');
  }catch(error){return {error:String(error.message||error)};}})().then(sendResponse);return true;
});
