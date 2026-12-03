import os, re, tempfile, shutil, ipaddress, socket
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, HttpUrl, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import yt_dlp
from dotenv import load_dotenv

load_dotenv()
MAX_MB = int(os.getenv("MAX_DOWNLOAD_MB", "250"))
ALLOWED_HOSTS = {x.strip().lower() for x in os.getenv("ALLOWED_HOSTS","").split(",") if x.strip()}
API_KEY = os.getenv("API_KEY", "").strip()
limiter = Limiter(key_func=get_remote_address, default_limits=[os.getenv("RATE_LIMIT","10/minute")])
app = FastAPI(title="MediaDrop API", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
origins=[x.strip() for x in os.getenv("ALLOWED_ORIGINS","").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET","POST"], allow_headers=["Content-Type","Authorization"])

class URLRequest(BaseModel):
    url: HttpUrl
    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        validate_public_url(str(v))
        return v

class DownloadRequest(URLRequest):
    format_id: str
    kind: str
    @field_validator("kind")
    @classmethod
    def valid_kind(cls,v):
        if v not in ("video","audio"): raise ValueError("Invalid media type")
        return v
    @field_validator("format_id")
    @classmethod
    def valid_format(cls,v):
        if not re.fullmatch(r"[A-Za-z0-9._+-]{1,80}",v): raise ValueError("Invalid format")
        return v

def validate_public_url(url: str):
    p=urlparse(url)
    if p.scheme not in ("http","https") or not p.hostname: raise HTTPException(400,"Only public HTTP/HTTPS URLs are accepted.")
    host=p.hostname.lower().rstrip(".")
    if host=="localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise HTTPException(400,"Local/private addresses are not allowed.")
    try:
        ip=ipaddress.ip_address(host)
        if not ip.is_global: raise HTTPException(400,"Private or reserved IP addresses are not allowed.")
        raise HTTPException(400,"Direct IP URLs are not supported; use a public domain.")
    except ValueError: pass
    if not any(host==d or host.endswith("."+d) for d in ALLOWED_HOSTS):
        raise HTTPException(400,"This domain is not enabled. Check ALLOWED_HOSTS.")
    try:
        for item in socket.getaddrinfo(host,None):
            addr=ipaddress.ip_address(item[4][0])
            if not addr.is_global: raise HTTPException(400,"The domain resolves to a private or reserved address.")
    except socket.gaierror:
        raise HTTPException(400,"Could not resolve this public domain.")

def check_key(auth: Optional[str]):
    if API_KEY and auth != f"Bearer {API_KEY}":
        raise HTTPException(401,"API key required.")

def ydl_options():
    return {"quiet":True,"no_warnings":True,"noplaylist":True,"ignoreerrors":False,
            "socket_timeout":15,"retries":1,"fragment_retries":1,"nocheckcertificate":False,
            "restrictfilenames":True,"cachedir":False,"cookiefile":None,"allow_unplayable_formats":False}

@app.get("/health")
def health(): return {"status":"ok"}

@app.post("/api/inspect")
@limiter.limit(os.getenv("RATE_LIMIT","10/minute"))
def inspect(req: URLRequest, request: Request, authorization: Optional[str]=Header(default=None)):
    check_key(authorization)
    url=str(req.url); validate_public_url(url)
    opts=ydl_options(); opts["skip_download"]=True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl: info=ydl.extract_info(url,download=False)
    except Exception as e:
        raise HTTPException(422,"Could not inspect this URL. The platform may block access or the link may be unsupported.")
    if not info: raise HTTPException(422,"No media information was returned.")
    formats=[]
    for f in info.get("formats",[]):
        fid=f.get("format_id")
        if not fid: continue
        has_video=f.get("vcodec") not in (None,"none")
        has_audio=f.get("acodec") not in (None,"none")
        if has_video:
            h=f.get("height"); ext=f.get("ext","?")
            label=f"{h or 'Unknown'}p · {ext}" if h else f"Video · {ext}"
            formats.append({"format_id":str(fid),"kind":"video","label":label})
        elif has_audio:
            abr=f.get("abr"); ext=f.get("ext","?")
            formats.append({"format_id":str(fid),"kind":"audio","label":f"Audio · {abr or '?'} kbps · {ext}"})
    # Deduplicate while preserving order
    seen=set(); formats=[x for x in formats if not (x["format_id"] in seen or seen.add(x["format_id"]))]
    return {"title":info.get("title","Media"),"duration":info.get("duration"),
            "extractor":info.get("extractor_key"),"thumbnail":info.get("thumbnail"),
            "formats":formats[:80]}

@app.post("/api/download")
@limiter.limit("3/minute")
def download(req: DownloadRequest, request: Request, authorization: Optional[str]=Header(default=None)):
    check_key(authorization)
    url=str(req.url); validate_public_url(url)
    tempdir=tempfile.mkdtemp(prefix="mediadrop_")
    try:
        opts=ydl_options()
        opts.update({"outtmpl":str(Path(tempdir)/"%(title).80B-%(id)s.%(ext)s"),
                     "max_filesize":MAX_MB*1024*1024,
                     "format":req.format_id,
                     "merge_output_format":"mp4",
                     "postprocessors":[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":"192"}] if req.kind=="audio" else []})
        # Re-check requested format belongs to this URL and requested media kind.
        inspect_opts=ydl_options(); inspect_opts["skip_download"]=True
        with yt_dlp.YoutubeDL(inspect_opts) as ydl:
            info=ydl.extract_info(url,download=False)
        valid={str(f.get("format_id")):f for f in info.get("formats",[]) if f.get("format_id")}
        chosen=valid.get(req.format_id)
        if not chosen: raise HTTPException(400,"Selected format is not available for this URL.")
        is_video=chosen.get("vcodec") not in (None,"none")
        is_audio=chosen.get("acodec") not in (None,"none")
        if req.kind=="video" and not is_video: raise HTTPException(400,"Choose a video format.")
        if req.kind=="audio" and not is_audio: raise HTTPException(400,"Choose an audio format.")
        with yt_dlp.YoutubeDL(opts) as ydl: ydl.download([url])
        candidates=[p for p in Path(tempdir).iterdir() if p.is_file() and not p.name.endswith((".part",".ytdl"))]
        if not candidates: raise HTTPException(500,"The media engine did not create a file.")
        file=max(candidates,key=lambda p:p.stat().st_size)
        if file.stat().st_size>MAX_MB*1024*1024: raise HTTPException(413,"File exceeds the configured size limit.")
        return FileResponse(file,filename=file.name,media_type="application/octet-stream",
                            background=BackgroundTask(shutil.rmtree,tempdir,ignore_errors=True))
    except HTTPException:
        shutil.rmtree(tempdir,ignore_errors=True); raise
    except Exception:
        shutil.rmtree(tempdir,ignore_errors=True)
        raise HTTPException(422,"Download failed. The source may restrict downloads or the format may require unavailable processing.")
