const state=document.getElementById('state');
const toggle=document.getElementById('toggle');
const grant=document.getElementById('grant');

async function render(){
  const {enabled=false}=await chrome.storage.local.get('enabled');
  const broker=await chrome.runtime.sendMessage({type:'browser.status'}).catch(()=>({connected:false}));
  await chrome.action.setBadgeText({text:enabled?'ON':''});
  await chrome.action.setBadgeBackgroundColor({color:enabled?'#b91c1c':'#64748b'});
  await chrome.action.setTitle({title:enabled?'Shopnoltd Browser Control — ON':'Shopnoltd Browser Control — OFF'});
  const tabs=await chrome.tabs.query({active:true,lastFocusedWindow:true});
  const tab=tabs[0];
  state.textContent=(enabled?'Browser control is enabled.':'Browser control is disabled.')+(broker.connected?' Remote session connected.':'');
  toggle.textContent=enabled?'Disable browser control':'Enable for this browser';
  toggle.className=enabled?'off':'';
  if(tab?.url){
    try{
      const u=new URL(tab.url);
      grant.textContent='Allow access to '+u.hostname;
      grant.disabled=!['http:','https:'].includes(u.protocol);
    }catch{grant.disabled=true;}
  }else grant.disabled=true;
}

toggle.addEventListener('click',async()=>{
  const {enabled=false}=await chrome.storage.local.get('enabled');
  await chrome.storage.local.set({enabled:!enabled});
  if(enabled)await chrome.runtime.sendMessage({type:'browser.disable'}).catch(()=>{});
  await render();
});

grant.addEventListener('click',async()=>{
  const tabs=await chrome.tabs.query({active:true,lastFocusedWindow:true});
  const tab=tabs[0];
  if(!tab?.url)return;
  try{
    const u=new URL(tab.url);
    if(!['http:','https:'].includes(u.protocol))return;
    const granted=await chrome.permissions.request({origins:[u.origin+'/*']});
    state.textContent=granted?'Website access granted for '+u.hostname:'Website access was not granted.';
  }catch(error){state.textContent=String(error.message||error);}
  await render();
});

render();
