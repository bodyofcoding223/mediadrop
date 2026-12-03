const $ = (id) => document.getElementById(id);
let currentUrl = "";
let availableFormats = [];
const api = (window.MEDIA_API_BASE || "").replace(/\/$/, "");
function showStatus(message, ok=false) {
  const el=$("status"); el.hidden=false; el.textContent=message; el.className="status"+(ok?" ok":"");
}
function clearStatus(){ $("status").hidden=true; }
function setBusy(button,busy,label){button.disabled=busy;button.textContent=busy?label:button.dataset.original;}
$("inspectBtn").dataset.original="Inspect URL →";
$("downloadBtn").dataset.original="Download file ↓";

$("kind").addEventListener("change", renderFormats);
$("inspectBtn").addEventListener("click", inspect);
$("downloadBtn").addEventListener("click", download);

async function inspect(){
  clearStatus();
  const url=$("mediaUrl").value.trim();
  if(!url){showStatus("Please paste a URL.");return;}
  try{new URL(url);}catch{showStatus("That URL is not valid.");return;}
  currentUrl=url;
  setBusy($("inspectBtn"),true,"Inspecting…");
  try{
    const r=await fetch(api+"/api/inspect",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const data=await r.json();
    if(!r.ok)throw new Error(data.detail||"Could not inspect this URL.");
    availableFormats=data.formats||[];
    $("mediaTitle").textContent=data.title||"Untitled media";
    $("mediaMeta").textContent=[data.extractor,data.duration?`${Math.round(data.duration)} sec`:null].filter(Boolean).join(" · ");
    const img=$("thumb"); if(data.thumbnail){img.src=data.thumbnail;img.hidden=false;}else{img.hidden=true;}
    $("result").hidden=false;renderFormats();showStatus("Media information loaded. Choose an available format.",true);
  }catch(e){showStatus(e.message||"Request failed.");}
  finally{setBusy($("inspectBtn"),false);}
}
function renderFormats(){
  const kind=$("kind").value;
  const select=$("format");select.innerHTML="";
  const list=availableFormats.filter(f=>kind==="audio"?f.kind==="audio":f.kind==="video");
  list.forEach(f=>{const o=document.createElement("option");o.value=f.format_id;o.textContent=f.label;select.appendChild(o);});
  if(!list.length){const o=document.createElement("option");o.value="";o.textContent="No formats available";select.appendChild(o);}
}
async function download(){
  const format_id=$("format").value;
  if(!currentUrl||!format_id){showStatus("Inspect a URL and select an available format first.");return;}
  setBusy($("downloadBtn"),true,"Preparing file…");
  try{
    const r=await fetch(api+"/api/download",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:currentUrl,format_id,kind:$("kind").value})});
    if(!r.ok){let d={};try{d=await r.json()}catch{}throw new Error(d.detail||"Download failed.");}
    const blob=await r.blob();
    const disposition=r.headers.get("content-disposition")||"";
    const match=disposition.match(/filename="?([^";]+)"?/i);
    const filename=match?match[1]:"media-download";
    const a=document.createElement("a");const objectUrl=URL.createObjectURL(blob);a.href=objectUrl;a.download=filename;document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(objectUrl);
    showStatus("Your file has been prepared.",true);
  }catch(e){showStatus(e.message||"Download failed.");}
  finally{setBusy($("downloadBtn"),false);}
}
