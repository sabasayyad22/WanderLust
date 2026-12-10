"""Additive APIs for itinerary editing, source-safe imports, trip collaboration and alerts.
These endpoints intentionally expose provider limitations rather than inventing live data."""
from __future__ import annotations
import ipaddress, json, secrets, socket
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse
import httpx
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import String, Integer, DateTime, ForeignKey, Boolean, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, Session
from .main import app, Base, engine, db, current_user, owned_trip, Trip, User

class TripMember(Base):
    __tablename__ = 'trip_members'
    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey('trips.id'), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    role: Mapped[str] = mapped_column(String(16), default='editor')
    invited_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint('trip_id','user_id',name='uq_trip_member_trip_user'),)

class TripInvite(Base):
    __tablename__ = 'trip_invites'
    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey('trips.id'), index=True)
    token: Mapped[str] = mapped_column(String(96), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(16), default='editor')
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

Base.metadata.create_all(bind=engine)

class ActivityEdit(BaseModel):
    day_index: int = Field(ge=0, le=30)
    activity_index: int = Field(ge=0, le=20)
    activity: dict

class InviteIn(BaseModel):
    role: str = Field(default='editor', pattern='^(viewer|editor)$')
    expires_days: int = Field(default=7, ge=1, le=30)

class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=20, max_length=96)

class ImportLinkIn(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


def _trip_access(trip_id: int, user: User, session: Session, write: bool = False):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(404, 'Trip not found.')
    if trip.owner_id == user.id:
        return trip, 'owner'
    member = session.query(TripMember).filter_by(trip_id=trip_id, user_id=user.id).first()
    if not member:
        raise HTTPException(404, 'Trip not found.')
    if write and member.role != 'editor':
        raise HTTPException(403, 'You have view-only access to this trip.')
    return trip, member.role

@app.patch('/api/trips/{trip_id}/itinerary/activity')
def edit_itinerary_activity(trip_id: int, data: ActivityEdit, user=Depends(current_user), session: Session=Depends(db)):
    trip, _ = _trip_access(trip_id, user, session, write=True)
    days = json.loads(trip.itinerary_json or '[]')
    if data.day_index >= len(days): raise HTTPException(404, 'Itinerary day not found.')
    activities = days[data.day_index].get('activities', [])
    if data.activity_index >= len(activities): raise HTTPException(404, 'Activity not found.')
    # Keep arbitrary provider/model keys, while bounding the serialized payload.
    if len(json.dumps(data.activity)) > 12000: raise HTTPException(413, 'Activity content is too large.')
    activities[data.activity_index] = data.activity
    days[data.day_index]['activities'] = activities
    trip.itinerary_json = json.dumps(days)
    session.commit()
    return {'itinerary': days, 'updated': True}

@app.post('/api/trips/{trip_id}/itinerary/activity')
def add_itinerary_activity(trip_id: int, day_index: int=Query(ge=0,le=30), activity: dict=None, user=Depends(current_user), session: Session=Depends(db)):
    trip, _ = _trip_access(trip_id, user, session, write=True)
    days = json.loads(trip.itinerary_json or '[]')
    if day_index >= len(days): raise HTTPException(404, 'Itinerary day not found.')
    if activity is None or not str(activity.get('title','')).strip(): raise HTTPException(422, 'An activity title is required.')
    if len(days[day_index].get('activities', [])) >= 20: raise HTTPException(400, 'A day can contain at most 20 activities.')
    days[day_index].setdefault('activities', []).append(activity)
    trip.itinerary_json = json.dumps(days); session.commit()
    return {'itinerary': days, 'added': True}

@app.delete('/api/trips/{trip_id}/itinerary/activity')
def delete_itinerary_activity(trip_id: int, day_index: int=Query(ge=0,le=30), activity_index: int=Query(ge=0,le=20), user=Depends(current_user), session: Session=Depends(db)):
    trip, _ = _trip_access(trip_id, user, session, write=True)
    days = json.loads(trip.itinerary_json or '[]')
    if day_index >= len(days) or activity_index >= len(days[day_index].get('activities', [])): raise HTTPException(404, 'Activity not found.')
    days[day_index]['activities'].pop(activity_index); trip.itinerary_json=json.dumps(days); session.commit()
    return {'itinerary':days,'deleted':True}

@app.post('/api/trips/{trip_id}/invites')
def create_trip_invite(trip_id: int, data: InviteIn, user=Depends(current_user), session: Session=Depends(db)):
    trip = owned_trip(trip_id, user, session)
    raw_token=secrets.token_urlsafe(36)
    invite = TripInvite(trip_id=trip.id, token=sha256(raw_token.encode()).hexdigest(), role=data.role, created_by=user.id, expires_at=datetime.utcnow()+timedelta(days=data.expires_days))
    session.add(invite); session.commit()
    return {'token':raw_token,'role':invite.role,'expires_at':invite.expires_at.isoformat(),'share_url':'/join-trip?token='+raw_token,'notice':'Share this private invitation link only with the intended traveller. No email is sent by this development build.'}

@app.post('/api/trips/invites/accept')
def accept_trip_invite(data: AcceptInviteIn, user=Depends(current_user), session: Session=Depends(db)):
    invite=session.query(TripInvite).filter_by(token=sha256(data.token.encode()).hexdigest(),revoked=False).first()
    if not invite or invite.expires_at < datetime.utcnow(): raise HTTPException(404,'This invitation is invalid, expired or revoked.')
    if invite.created_by == user.id: raise HTTPException(400,'The trip owner already has access.')
    member=session.query(TripMember).filter_by(trip_id=invite.trip_id,user_id=user.id).first()
    if member: return {'joined':True,'trip_id':invite.trip_id,'role':member.role}
    session.add(TripMember(trip_id=invite.trip_id,user_id=user.id,role=invite.role,invited_by=invite.created_by));session.commit()
    return {'joined':True,'trip_id':invite.trip_id,'role':invite.role}

@app.get('/api/trips/{trip_id}/shared')
def get_shared_trip(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    trip,role=_trip_access(trip_id,user,session)
    return {'trip':{'id':trip.id,'title':trip.title,'destination':trip.destination,'days':trip.days,'budget':trip.budget,'currency':trip.currency,'itinerary':json.loads(trip.itinerary_json or '[]')},'role':role}

@app.post('/api/import/preview')
async def preview_import(data:ImportLinkIn,user=Depends(current_user)):
    parsed=urlparse(data.url)
    if parsed.scheme!='https' or not parsed.hostname: raise HTTPException(400,'Only public HTTPS links are accepted.')
    host=parsed.hostname.lower()
    if host in {'localhost','metadata.google.internal'} or host.endswith(('.local','.internal')): raise HTTPException(400,'Private or local URLs cannot be imported.')
    try:
        addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
        if not addresses: raise ValueError()
        for addr in addresses:
            ip=ipaddress.ip_address(addr[4][0])
            if not ip.is_global: raise HTTPException(400,'Private network addresses cannot be imported.')
    except HTTPException: raise
    except Exception: raise HTTPException(400,'Could not validate the public destination for this URL.')
    # Social platforms frequently restrict automated extraction. Fetch only public page metadata;
    # never bypass login, robots controls, private content or DRM.
    try:
        async with httpx.AsyncClient(timeout=12,follow_redirects=False,headers={'User-Agent':'WanderlustLinkPreview/1.0'}) as client:
            response=await client.get(data.url)
        if response.is_redirect: raise HTTPException(400,'Redirected links are not fetched automatically. Paste the final public URL instead.')
        if response.status_code>=400: raise HTTPException(424,'This site does not allow public preview extraction. Paste its caption or transcript manually.')
        content=response.text[:500000]
    except HTTPException: raise
    except Exception: raise HTTPException(424,'Could not retrieve this public page. You can still save the link and add recommendations manually.')
    import re, html
    def meta(pattern):
        m=re.search(pattern,content,re.I|re.S); return html.unescape(re.sub(r'<[^>]+>','',m.group(1))).strip()[:500] if m else ''
    title=meta(r'<title[^>]*>(.*?)</title>') or meta(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']')
    description=meta(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']') or meta(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']')
    return {'url':data.url,'domain':host,'title':title or host,'description':description,'extracted_places':[],'status':'metadata_only','notice':'Only public page metadata was inspected. Destination and place extraction from Instagram/YouTube is not guaranteed; paste captions or transcripts for AI-assisted extraction. No platform login or access control was bypassed.'}

@app.get('/api/travel/alerts')
async def travel_alerts(location:str=Query(min_length=2,max_length=120), nationality:str=Query(default='India',min_length=2,max_length=80)):
    # Weather alerts are heuristic from a forecast; visa/safety links are official starting points,
    # not eligibility determinations or live government alert feeds.
    weather=None
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            geo=await c.get('https://geocoding-api.open-meteo.com/v1/search',params={'name':location,'count':1,'language':'en','format':'json'})
            item=(geo.json().get('results') or [None])[0]
            if item:
                w=await c.get('https://api.open-meteo.com/v1/forecast',params={'latitude':item['latitude'],'longitude':item['longitude'],'daily':'precipitation_probability_max,temperature_2m_max,wind_speed_10m_max','forecast_days':7,'timezone':'auto'})
                if w.status_code<400: weather=w.json().get('daily')
    except Exception: pass
    flags=[]
    if weather:
        for i,day in enumerate(weather.get('time',[])):
            rain=(weather.get('precipitation_probability_max') or [0])[i]
            wind=(weather.get('wind_speed_10m_max') or [0])[i]
            temp=(weather.get('temperature_2m_max') or [0])[i]
            if rain>=70 or wind>=45 or temp>=38: flags.append({'date':day,'rain_probability':rain,'max_wind_kmh':wind,'max_temperature_c':temp,'level':'check_conditions','message':'Forecast suggests conditions worth checking before outdoor travel.'})
    return {'location':location,'weather_flags':flags,'forecast_available':weather is not None,'official_resources':[{'label':'Destination entry and visa information','url':'https://www.iatatravelcentre.com/'},{'label':'Government travel advisories (US State Department)','url':'https://travel.state.gov/content/travel/en/traveladvisories/traveladvisories.html'},{'label':'Government travel advice (UK FCDO)','url':'https://www.gov.uk/foreign-travel-advice'}],'notice':'Forecast-based prompts are not emergency warnings. Visa rules depend on passport, destination, purpose and dates; verify with the destination government or embassy. These links are references, not automated visa eligibility or a live safety-alert feed.'}

@app.get('/api/trips/{trip_id}/members')
def list_trip_members(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    trip=owned_trip(trip_id,user,session)
    rows=session.query(TripMember,User).join(User,User.id==TripMember.user_id).filter(TripMember.trip_id==trip.id).all()
    return [{'user_id':u.id,'name':u.name,'email':u.email,'role':m.role} for m,u in rows]

@app.delete('/api/trips/{trip_id}/invites/{invite_id}')
def revoke_trip_invite(trip_id:int,invite_id:int,user=Depends(current_user),session:Session=Depends(db)):
    owned_trip(trip_id,user,session)
    invite=session.query(TripInvite).filter_by(id=invite_id,trip_id=trip_id).first()
    if not invite: raise HTTPException(404,'Invitation not found.')
    invite.revoked=True;session.commit();return {'revoked':True}

# Password recovery uses expiring, single-use tokens. Production requires SMTP settings.
from hashlib import sha256
from fastapi import Body
from .main import pwd
from sqlalchemy import String, DateTime
class PasswordResetToken(Base):
    __tablename__='password_reset_tokens'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    token_hash: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime)
    used: Mapped[bool]=mapped_column(Boolean,default=False)
Base.metadata.create_all(bind=engine)

@app.post('/api/auth/password/forgot')
def request_password_reset(email: str=Body(embed=True), session:Session=Depends(db)):
    from os import getenv
    from email.message import EmailMessage
    import smtplib
    user=session.query(User).filter(User.email==email.lower().strip()).first()
    # Same public response whether or not the account exists.
    result={'message':'If the account exists, password recovery instructions have been sent.'}
    if not user:return result
    raw=secrets.token_urlsafe(36); digest=sha256(raw.encode()).hexdigest()
    session.add(PasswordResetToken(user_id=user.id,token_hash=digest,expires_at=datetime.utcnow()+timedelta(minutes=30)))
    session.commit()
    host=getenv('SMTP_HOST'); sender=getenv('SMTP_FROM')
    if host and sender:
        msg=EmailMessage();msg['Subject']='Reset your Wanderlust password';msg['From']=sender;msg['To']=user.email
        msg.set_content(f'Use this one-time link within 30 minutes: {getenv("APP_PUBLIC_URL","http://localhost:5173")}/reset-password?token={raw}')
        with smtplib.SMTP(host,int(getenv('SMTP_PORT','587')),timeout=15) as smtp:
            smtp.starttls();smtp.login(getenv('SMTP_USER',''),getenv('SMTP_PASSWORD',''));smtp.send_message(msg)
    elif getenv('APP_ENV','development').lower()!='production':
        # Dev-only convenience; never return reset tokens in production.
        result['development_reset_token']=raw
    else:
        raise HTTPException(503,'Password recovery email is not configured. Contact the site administrator.')
    return result

@app.post('/api/auth/password/reset')
def reset_password(token: str=Body(embed=True), new_password: str=Body(embed=True), session:Session=Depends(db)):
    if len(new_password)<8 or len(new_password)>128:raise HTTPException(422,'Password must be 8–128 characters.')
    digest=sha256(token.encode()).hexdigest()
    item=session.query(PasswordResetToken).filter_by(token_hash=digest,used=False).first()
    if not item or item.expires_at<datetime.utcnow():raise HTTPException(400,'This reset link is invalid or expired.')
    user=session.get(User,item.user_id)
    if not user:raise HTTPException(400,'This reset link is invalid or expired.')
    user.password_hash=pwd.hash(new_password);item.used=True
    session.query(PasswordResetToken).filter(PasswordResetToken.user_id==user.id,PasswordResetToken.id!=item.id).update({'used':True})
    session.commit();return {'reset':True,'message':'Password updated. Please sign in again.'}

@app.get('/api/trips/shared/list')
def list_shared_trips(user=Depends(current_user),session:Session=Depends(db)):
    rows=session.query(TripMember,Trip).join(Trip,Trip.id==TripMember.trip_id).filter(TripMember.user_id==user.id).all()
    return [{'id':t.id,'destination':t.destination,'title':t.title,'role':m.role,'days':t.days} for m,t in rows]

# Private trip-photo memories. Sharing is opt-in and limited to accepted trip members.
from .main import UPLOAD_DIR, MAX_UPLOAD_BYTES
from fastapi import UploadFile, File
from fastapi.responses import FileResponse
class TripPhoto(Base):
    __tablename__='trip_photos'
    id: Mapped[int]=mapped_column(primary_key=True)
    trip_id: Mapped[int]=mapped_column(ForeignKey('trips.id'),index=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    filename: Mapped[str]=mapped_column(String(255))
    stored_name: Mapped[str]=mapped_column(String(255),unique=True)
    content_type: Mapped[str]=mapped_column(String(40))
    shared_with_trip: Mapped[bool]=mapped_column(Boolean,default=False)
    caption: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
Base.metadata.create_all(bind=engine)

@app.post('/api/trips/{trip_id}/memories/photos')
async def upload_trip_photo(trip_id:int,file:UploadFile=File(...),caption:str=Query(default='',max_length=500),share_with_trip:bool=Query(default=False),user=Depends(current_user),session:Session=Depends(db)):
    trip,_=_trip_access(trip_id,user,session,write=True)
    allowed={'image/jpeg':('.jpg',b'\xff\xd8\xff'),'image/png':('.png',b'\x89PNG\r\n\x1a\n'),'image/webp':('.webp',b'RIFF')}
    if file.content_type not in allowed:raise HTTPException(415,'Upload a JPEG, PNG or WebP photo.')
    data=await file.read(MAX_UPLOAD_BYTES+1)
    if len(data)>MAX_UPLOAD_BYTES:raise HTTPException(413,'Photo must be 10 MB or smaller.')
    ext,signature=allowed[file.content_type]
    if not data.startswith(signature):raise HTTPException(415,'The file content does not match its image type.')
    if file.content_type=='image/webp' and data[8:12]!=b'WEBP':raise HTTPException(415,'Invalid WebP image.')
    folder=UPLOAD_DIR/'memories';folder.mkdir(parents=True,exist_ok=True)
    stored=secrets.token_hex(24)+ext;(folder/stored).write_bytes(data)
    photo=TripPhoto(trip_id=trip.id,user_id=user.id,filename=(file.filename or 'memory'+ext)[:255],stored_name=stored,content_type=file.content_type,shared_with_trip=share_with_trip,caption=caption)
    session.add(photo);session.commit()
    return {'id':photo.id,'filename':photo.filename,'caption':photo.caption,'shared_with_trip':photo.shared_with_trip,'created_at':photo.created_at.isoformat()}

@app.get('/api/trips/{trip_id}/memories/photos')
def list_trip_photos(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    trip,role=_trip_access(trip_id,user,session)
    q=session.query(TripPhoto).filter(TripPhoto.trip_id==trip.id)
    if role!='owner':q=q.filter(TripPhoto.shared_with_trip==True)
    else:q=q.filter((TripPhoto.user_id==user.id)|(TripPhoto.shared_with_trip==True))
    return [{'id':p.id,'filename':p.filename,'caption':p.caption,'shared_with_trip':p.shared_with_trip,'created_at':p.created_at.isoformat(),'download_url':f'/api/trips/{trip_id}/memories/photos/{p.id}'} for p in q.order_by(TripPhoto.created_at.desc()).all()]

@app.get('/api/trips/{trip_id}/memories/photos/{photo_id}')
def get_trip_photo(trip_id:int,photo_id:int,user=Depends(current_user),session:Session=Depends(db)):
    trip,role=_trip_access(trip_id,user,session)
    photo=session.query(TripPhoto).filter_by(id=photo_id,trip_id=trip.id).first()
    if not photo or (photo.user_id!=user.id and not photo.shared_with_trip):raise HTTPException(404,'Photo not found.')
    path=UPLOAD_DIR/'memories'/photo.stored_name
    if not path.is_file():raise HTTPException(404,'Photo file is unavailable.')
    return FileResponse(path,media_type=photo.content_type,filename=photo.filename)

@app.delete('/api/trips/{trip_id}/memories/photos/{photo_id}')
def delete_trip_photo(trip_id:int,photo_id:int,user=Depends(current_user),session:Session=Depends(db)):
    trip,_=_trip_access(trip_id,user,session,write=True)
    photo=session.query(TripPhoto).filter_by(id=photo_id,trip_id=trip.id,user_id=user.id).first()
    if not photo:raise HTTPException(404,'Photo not found or not owned by you.')
    path=UPLOAD_DIR/'memories'/photo.stored_name
    if path.is_file():path.unlink()
    session.delete(photo);session.commit();return {'deleted':True}
