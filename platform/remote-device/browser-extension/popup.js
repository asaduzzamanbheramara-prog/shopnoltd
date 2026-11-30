const state=document.getElementById('state');const toggle=document.getElementById('toggle');
async function render(){const {enabled=false}=await chrome.storage.local.get('enabled');state.textContent=enabled?'Browser access is enabled on this device.':'Browser access is disabled.';toggle.textContent=enabled?'Disable browser access':'Enable for this browser';toggle.className=enabled?'off':'';}
toggle.addEventListener('click',async()=>{const {enabled=false}=await chrome.storage.local.get('enabled');await chrome.storage.local.set({enabled:!enabled});await render();});render();
