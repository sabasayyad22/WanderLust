from __future__ import annotations
import os, json, secrets, asyncio, time
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse
import httpx
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, Float, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session, relationship

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / '.env')
DATABASE_URL = os.getenv(
    'DATABASE_URL',
    f'sqlite:///{BASE_DIR / "wanderlust.db"}'
).strip()

# Use the installed psycopg 3 driver for PostgreSQL connections.
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace(
        'postgres://',
        'postgresql+psycopg://',
        1
    )
elif DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace(
        'postgresql://',
        'postgresql+psycopg://',
        1
    )

SECRET_KEY = os.getenv(
    'SECRET_KEY',
    'dev-only-change-this-secret-before-deployment'
)
if os.getenv('APP_ENV','development').lower()=='production' and (len(SECRET_KEY)<32 or SECRET_KEY.startswith('dev-only') or SECRET_KEY.startswith('replace-with')):
    raise RuntimeError('Set a unique SECRET_KEY of at least 32 characters before production startup.')
ALGORITHM = 'HS256'
UPLOAD_DIR = Path(os.getenv('UPLOAD_DIR', str(BASE_DIR / 'private_uploads')))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120))
    email: Mapped[str]=mapped_column(String(255),unique=True,index=True)
    password_hash: Mapped[str]=mapped_column(String(255))
    nationality: Mapped[str]=mapped_column(String(80),default='India')
    currency: Mapped[str]=mapped_column(String(8),default='INR')
    preferred_travel_modes_json: Mapped[str]=mapped_column(Text,default='[]')
    travel_companion: Mapped[str]=mapped_column(String(30),default='solo')
    travel_preferences_json: Mapped[str]=mapped_column(Text,default='{}')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    trips: Mapped[list['Trip']]=relationship(back_populates='owner',cascade='all, delete-orphan')
class Trip(Base):
    __tablename__='trips'
    id: Mapped[int]=mapped_column(primary_key=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    title: Mapped[str]=mapped_column(String(180)); destination: Mapped[str]=mapped_column(String(180))
    start_date: Mapped[Optional[str]]=mapped_column(String(20),nullable=True)
    days: Mapped[int]=mapped_column(Integer,default=5); budget: Mapped[float]=mapped_column(Float,default=0)
    vibe: Mapped[str]=mapped_column(String(80),default='Balanced'); currency: Mapped[str]=mapped_column(String(8),default='INR')
    itinerary_json: Mapped[str]=mapped_column(Text,default='[]')
    travel_bookings_json: Mapped[str]=mapped_column(Text,default='[]')
    travel_mode: Mapped[str]=mapped_column(String(30),default='not_specified')
    status: Mapped[str]=mapped_column(String(24),default='planning')
    archived: Mapped[bool]=mapped_column(Boolean,default=False)
    trip_preferences_json: Mapped[str]=mapped_column(Text,default='{}')
    route_json: Mapped[str]=mapped_column(Text,default='{}')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    owner: Mapped['User']=relationship(back_populates='trips')
class Expense(Base):
    __tablename__='expenses'
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True); title: Mapped[str]=mapped_column(String(160))
    amount: Mapped[float]=mapped_column(Float); currency: Mapped[str]=mapped_column(String(8),default='INR')
    category: Mapped[str]=mapped_column(String(60),default='Other'); created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
class SavedPlace(Base):
    __tablename__='saved_places'
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    name: Mapped[str]=mapped_column(String(180)); source_url: Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    notes: Mapped[str]=mapped_column(Text,default=''); created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
class PackingItem(Base):
    __tablename__='packing_items'
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True); title: Mapped[str]=mapped_column(String(160))
    packed: Mapped[bool]=mapped_column(Boolean,default=False)
class GroupIdea(Base):
    __tablename__='group_ideas'
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True); title: Mapped[str]=mapped_column(String(180))
    votes: Mapped[int]=mapped_column(Integer,default=0)
class TravelDocument(Base):
    __tablename__='travel_documents'
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[Optional[int]]=mapped_column(Integer,nullable=True); filename: Mapped[str]=mapped_column(String(255))
    stored_name: Mapped[str]=mapped_column(String(255)); content_type: Mapped[str]=mapped_column(String(120)); size: Mapped[int]=mapped_column(Integer)


class TripCollectionItem(Base):
    __tablename__='trip_collection_items'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[int]=mapped_column(ForeignKey('trips.id'),index=True)
    kind: Mapped[str]=mapped_column(String(24),default='favourite')
    title: Mapped[str]=mapped_column(String(180))
    description: Mapped[str]=mapped_column(Text,default='')
    source_url: Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class TripReview(Base):
    __tablename__='trip_reviews'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    trip_id: Mapped[int]=mapped_column(ForeignKey('trips.id'),unique=True,index=True)
    rating: Mapped[int]=mapped_column(Integer)
    feedback_json: Mapped[str]=mapped_column(Text,default='{}')
    public: Mapped[bool]=mapped_column(Boolean,default=False)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

Base.metadata.create_all(bind=engine)
# Additive forward-compatible schema upgrades for existing SQLite/PostgreSQL installs.
# This intentionally never drops tables or recreates user data. Production teams should
# promote these changes into versioned Alembic revisions before multi-instance deployment.
from sqlalchemy import inspect
existing=set(inspect(engine).get_table_names())
if 'users' in existing:
    user_cols={c['name'] for c in inspect(engine).get_columns('users')}
    user_additions={
        'preferred_travel_modes_json':"TEXT NOT NULL DEFAULT '[]'",
        'travel_companion':"VARCHAR(30) NOT NULL DEFAULT 'solo'",
        'travel_preferences_json':"TEXT NOT NULL DEFAULT '{}'",
    }
    for col,ddl in user_additions.items():
        if col not in user_cols:
            with engine.begin() as conn:
                conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
if 'trips' in existing:
    trip_cols={c['name'] for c in inspect(engine).get_columns('trips')}
    trip_additions={
        'currency':"VARCHAR(8) NOT NULL DEFAULT 'INR'",
        'travel_bookings_json':"TEXT NOT NULL DEFAULT '[]'",
        'travel_mode':"VARCHAR(30) NOT NULL DEFAULT 'not_specified'",
        'status':"VARCHAR(24) NOT NULL DEFAULT 'planning'",
        'archived':"BOOLEAN NOT NULL DEFAULT FALSE",
        'trip_preferences_json':"TEXT NOT NULL DEFAULT '{}'",
        'route_json':"TEXT NOT NULL DEFAULT '{}'",
    }
    for col,ddl in trip_additions.items():
        if col not in trip_cols:
            with engine.begin() as conn:
                conn.exec_driver_sql(f"ALTER TABLE trips ADD COLUMN {col} {ddl}")

pwd=CryptContext(schemes=['bcrypt'],deprecated='auto')
oauth2=OAuth2PasswordBearer(tokenUrl='/api/auth/token')
app=FastAPI(title='Wanderlust API',version='2.0.0',description='Personal travel planning, itinerary, expenses and travel utilities.')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_credentials=True,allow_methods=['*'],allow_headers=['*'])

def db():
    s=SessionLocal()
    try: yield s
    finally: s.close()
def current_user(token:str=Depends(oauth2),session:Session=Depends(db)):
    try: uid=int(jwt.decode(token,SECRET_KEY,algorithms=[ALGORITHM])['sub'])
    except (JWTError,KeyError,ValueError): raise HTTPException(401,'Invalid or expired login. Please sign in again.')
    user=session.get(User,uid)
    if not user: raise HTTPException(401,'Account not found')
    return user
def token_for(user): return jwt.encode({'sub':str(user.id),'exp':datetime.now(timezone.utc)+timedelta(days=7)},SECRET_KEY,algorithm=ALGORITHM)
def user_json(u):
    return {'id':u.id,'name':u.name,'email':u.email,'nationality':u.nationality,'currency':u.currency,
            'preferred_travel_modes':json.loads(u.preferred_travel_modes_json or '[]'),
            'travel_companion':u.travel_companion or 'solo',
            'travel_preferences':json.loads(u.travel_preferences_json or '{}')}
def owned_trip(trip_id,user,session):
    t=session.query(Trip).filter_by(id=trip_id,owner_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    return t

class RegisterIn(BaseModel): name:str=Field(min_length=2,max_length=120); email:EmailStr; password:str=Field(min_length=8,max_length=128)
class LoginIn(BaseModel): email:EmailStr; password:str=Field(min_length=1,max_length=128)
class TripIn(BaseModel): title:str='My trip'; destination:str=Field(min_length=2,max_length=180); days:int=Field(default=5,ge=1,le=30); budget:float=Field(default=0,ge=0); vibe:str='Balanced'; currency:str='INR'; start_date:Optional[str]=None; itinerary:list[dict]=Field(default_factory=list); travel_mode:str=Field(default='not_specified',pattern='^(bike|car|road_trip|flight|train|bus|not_specified)$')
class TripUpdate(BaseModel): title:Optional[str]=None; destination:Optional[str]=None; days:Optional[int]=Field(default=None,ge=1,le=30); budget:Optional[float]=Field(default=None,ge=0); vibe:Optional[str]=None; currency:Optional[str]=None; start_date:Optional[str]=None; itinerary:Optional[list[dict]]=None; travel_mode:Optional[str]=Field(default=None,pattern='^(bike|car|road_trip|flight|train|bus|not_specified)$')

class TravelBookingIn(BaseModel):
    kind: str = Field(pattern='^(flight|hotel)$')
    provider: str = Field(default='Google Travel', max_length=80)
    search_url: str = Field(min_length=10, max_length=2000)
    details: dict = Field(default_factory=dict)

class ExpenseIn(BaseModel): title:str=Field(min_length=1,max_length=160); amount:float=Field(gt=0); currency:str='INR'; category:str='Other'; trip_id:Optional[int]=None
class PlannerIn(BaseModel): destination:str=Field(min_length=2,max_length=180); days:int=Field(default=5,ge=1,le=14); budget:float=Field(default=0,ge=0); vibe:str='Balanced'; interests:list[str]=Field(default_factory=list); start_date:Optional[str]=None; travellers:int=Field(default=1,ge=1,le=30); currency:str='INR'; trip_preferences:dict=Field(default_factory=dict)
class AssistantIn(BaseModel): message:str=Field(min_length=1,max_length=2000); trip_id:Optional[int]=None
class SavePlaceIn(BaseModel): name:str=Field(min_length=1,max_length=180); source_url:Optional[str]=None; notes:str=''
class PackingIn(BaseModel): title:str=Field(min_length=1,max_length=160); trip_id:Optional[int]=None
class GroupIdeaIn(BaseModel): title:str=Field(min_length=2,max_length=180); trip_id:Optional[int]=None
class ProfileIn(BaseModel): name:Optional[str]=None; nationality:Optional[str]=None; currency:Optional[str]=None
class TripStatusIn(BaseModel):
    status:str=Field(pattern='^(planning|upcoming|ongoing|completed)$')
    archived:Optional[bool]=None
class TripPreferencesIn(BaseModel):
    companion:str=Field(default='solo',max_length=30)
    companion_preferences:list[str]=Field(default_factory=list,max_length=20)
    preferred_travel_modes:list[str]=Field(default_factory=list,max_length=6)
    interests:list[str]=Field(default_factory=list,max_length=40)
    travel_personality:str=Field(default='',max_length=80)
    food_preferences:list[str]=Field(default_factory=list,max_length=30)
    dietary_restrictions:list[str]=Field(default_factory=list,max_length=30)
    accessibility:list[str]=Field(default_factory=list,max_length=30)
    accommodation_style:str=Field(default='',max_length=80)
    budget_style:str=Field(default='',max_length=80)
    avoid:list[str]=Field(default_factory=list,max_length=50)
    notes:str=Field(default='',max_length=2000)
class CollectionItemIn(BaseModel):
    kind:str=Field(pattern='^(favourite|memory|note)$')
    title:str=Field(min_length=1,max_length=180)
    description:str=Field(default='',max_length=4000)
    source_url:Optional[str]=Field(default=None,max_length=2000)
class ReviewIn(BaseModel):
    rating:int=Field(ge=1,le=5)
    feedback:dict=Field(default_factory=dict)
    public:bool=False
class RouteRequestIn(BaseModel):
    origin:str=Field(min_length=2,max_length=180)
    destination:str=Field(min_length=2,max_length=180)
    profile:str=Field(default='car',pattern='^(bike|car|road_trip)$')
class TravelPreferencesIn(BaseModel):
    preferred_travel_modes:list[str]=Field(min_length=1,max_length=6)
    travel_companion:str=Field(default='solo',pattern='^(solo|friends|family|couples|senior-friendly)$')

@app.patch('/api/auth/preferences')
def update_travel_preferences(data:TravelPreferencesIn,user=Depends(current_user),session:Session=Depends(db)):
    allowed_modes={'bike','car','road_trip','flight','train','bus'}
    modes=list(dict.fromkeys(data.preferred_travel_modes))
    if not modes or any(mode not in allowed_modes for mode in modes):
        raise HTTPException(400,'Choose one or more valid travel modes.')
    user.preferred_travel_modes_json=json.dumps(modes)
    user.travel_companion=data.travel_companion
    session.commit()
    session.refresh(user)
    return user_json(user)

@app.get('/api/health')
def health(): return {'status':'ok','service':'wanderlust-api','version':'2.0.0'}
@app.post('/api/auth/register')
def register(data:RegisterIn,session:Session=Depends(db)):
    email=data.email.lower()
    if session.query(User).filter_by(email=email).first(): raise HTTPException(409,'An account with this email already exists')
    u=User(name=data.name.strip(),email=email,password_hash=pwd.hash(data.password));session.add(u);session.commit();session.refresh(u)
    return {'access_token':token_for(u),'token_type':'bearer','user':user_json(u)}
@app.post('/api/auth/login')
def login(form:LoginIn,session:Session=Depends(db)):
    u=session.query(User).filter_by(email=form.email.lower()).first()
    if not u or not pwd.verify(form.password,u.password_hash): raise HTTPException(401,'Incorrect email or password')
    return {'access_token':token_for(u),'token_type':'bearer','user':user_json(u)}
@app.post('/api/auth/token')
def login_token(form:OAuth2PasswordRequestForm=Depends(),session:Session=Depends(db)):
    u=session.query(User).filter_by(email=form.username.lower()).first()
    if not u or not pwd.verify(form.password,u.password_hash): raise HTTPException(401,'Incorrect email or password')
    return {'access_token':token_for(u),'token_type':'bearer'}
@app.get('/api/auth/me')
def me(user=Depends(current_user)): return user_json(user)
@app.patch('/api/auth/me')
def update_profile(data:ProfileIn,user=Depends(current_user),session:Session=Depends(db)):
    for k,v in data.model_dump(exclude_none=True).items(): setattr(user,k,v)
    session.commit();session.refresh(user);return user_json(user)

@app.get('/api/trips')
def list_trips(user=Depends(current_user),session:Session=Depends(db)):
    return [trip_json(t) for t in session.query(Trip).filter_by(owner_id=user.id).order_by(Trip.created_at.desc()).all()]
def trip_json(t): return {'id':t.id,'title':t.title,'destination':t.destination,'days':t.days,'budget':t.budget,'vibe':t.vibe,'currency':t.currency,'start_date':t.start_date,'itinerary':json.loads(t.itinerary_json or '[]'),'travel_bookings':json.loads(t.travel_bookings_json or '[]'),'travel_mode':t.travel_mode or 'not_specified','status':t.status or 'planning','archived':bool(t.archived),
            'trip_preferences':json.loads(t.trip_preferences_json or '{}'),'route':json.loads(t.route_json or '{}'),
            'created_at':t.created_at.isoformat()}
@app.post('/api/trips')
def create_trip(data:TripIn,user=Depends(current_user),session:Session=Depends(db)):
    t=Trip(owner_id=user.id,title=data.title or f'{data.destination} getaway',destination=data.destination,days=data.days,budget=data.budget,vibe=data.vibe,currency=data.currency,start_date=data.start_date,itinerary_json=json.dumps(data.itinerary),travel_mode=data.travel_mode,status='planning')
    session.add(t);session.commit();session.refresh(t);return trip_json(t)
@app.get('/api/trips/{trip_id}')
def get_trip(trip_id:int,user=Depends(current_user),session:Session=Depends(db)): return trip_json(owned_trip(trip_id,user,session))
@app.patch('/api/trips/{trip_id}')
def update_trip(trip_id:int,data:TripUpdate,user=Depends(current_user),session:Session=Depends(db)):
    t=owned_trip(trip_id,user,session)
    for k,v in data.model_dump(exclude_none=True).items(): setattr(t,'itinerary_json',json.dumps(v)) if k=='itinerary' else setattr(t,k,v)
    session.commit();session.refresh(t);return trip_json(t)
@app.delete('/api/trips/{trip_id}')
def delete_trip(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    t=owned_trip(trip_id,user,session);session.delete(t);session.commit();return {'deleted':True}

@app.post('/api/trips/{trip_id}/bookings')
def add_trip_booking(trip_id:int,data:TravelBookingIn,user=Depends(current_user),session:Session=Depends(db)):
    t=owned_trip(trip_id,user,session)

    parsed=urlparse(data.search_url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.google.com':
        raise HTTPException(400,'Only secure Google Travel search links are accepted.')
    if data.kind == 'flight' and not parsed.path.startswith('/travel/flights'):
        raise HTTPException(400,'This link is not a Google Flights search.')
    if data.kind == 'hotel' and not parsed.path.startswith('/travel/search'):
        raise HTTPException(400,'This link is not a Google Hotels search.')

    bookings=json.loads(t.travel_bookings_json or '[]')
    item={
        'id':secrets.token_urlsafe(8),
        'kind':data.kind,
        'provider':'Google Travel',
        'search_url':data.search_url,
        'details':data.details,
        'created_at':datetime.utcnow().isoformat()
    }
    bookings.append(item)
    t.travel_bookings_json=json.dumps(bookings)
    session.commit()
    session.refresh(t)
    return {'travel_bookings':bookings}

@app.delete('/api/trips/{trip_id}/bookings/{booking_id}')
def delete_trip_booking(trip_id:int,booking_id:str,user=Depends(current_user),session:Session=Depends(db)):
    t=owned_trip(trip_id,user,session)
    bookings=json.loads(t.travel_bookings_json or '[]')
    updated=[b for b in bookings if b.get('id') != booking_id]
    if len(updated)==len(bookings):
        raise HTTPException(404,'Saved travel search not found.')
    t.travel_bookings_json=json.dumps(updated)
    session.commit()
    return {'travel_bookings':updated}

async def ai_chat(system:str,prompt:str):
    url=os.getenv('OLLAMA_URL','http://localhost:11434/api/chat')
    model=os.getenv('OLLAMA_MODEL','qwen3:8b')
    try:
        async with httpx.AsyncClient(timeout=180) as c:
            r=await c.post(url,json={
                'model':model,
                'messages':[
                    {'role':'system','content':system},
                    {'role':'user','content':prompt}
                ],
                'stream':False,
                'options':{'temperature':0.6}
            })
            r.raise_for_status()
            return r.json().get('message',{}).get('content','').strip() or None
    except (httpx.TimeoutException, httpx.HTTPError):
        # AI is optional: callers must fall back to a clearly labelled non-AI response.
        return None
@app.post('/api/ai/itinerary')
async def generate_itinerary(data:PlannerIn,user=Depends(current_user)):
    system='You are a careful travel planner. Return ONLY valid JSON with keys days (array). Each day has day, title, activities. Each activity has time, title, description, estimated_cost, category, duration_hours. Do not claim current opening hours, live availability or verified routes. Use recognizable real places where reasonably confident; label suggestions unverified. Respect budget, interests, vibe, traveller count. Never invent booking availability.'
    profile=json.loads(user.travel_preferences_json or '{}')
    prompt=f'Plan {data.days} days in {data.destination}; vibe {data.vibe}; interests {", ".join(data.interests)}; budget {data.budget} {data.currency}; travellers {data.travellers}; start date {data.start_date or "not set"}. Optional traveller profile defaults: {json.dumps(profile)}. Trip-specific preferences for this journey: {json.dumps(data.trip_preferences)}. Treat the actual trip inputs as authoritative and never let profile defaults override the selected trip settings. Provide 3 activities/day and realistic cost estimates.'
    content=await ai_chat(system,prompt)
    if content:
        try: days=json.loads(content).get('days',[])
        except Exception: raise HTTPException(502,'AI returned an invalid itinerary. Please retry.')
        return {'mode':'ai','destination':data.destination,'days':days,'notice':'AI-generated suggestions. Verify opening hours, transport and availability before travelling.'}
    slots=['Morning','Afternoon','Evening']; patterns=[('Explore the historic centre','Walk the central district and orient yourself around local landmarks.','Culture'),('Visit a major local attraction','Choose a signature museum, landmark or nature attraction and check its current hours.','Sightseeing'),('Try a local food experience','Explore a market or well-reviewed local dining area.','Food'),('Scenic neighbourhood walk','Spend time in a scenic neighbourhood, park or waterfront.','Nature'),('Discover a local market','Browse independent shops and regional products.','Shopping'),('Flexible time','Keep this slot open for rest or weather-dependent alternatives.','Leisure')]
    days=[]
    for d in range(1,data.days+1):
        acts=[]
        for i,slot in enumerate(slots):
            title,desc,cat=patterns[(d+i-2)%len(patterns)];acts.append({'time':slot,'title':title,'description':f'{desc} Destination: {data.destination}.','estimated_cost':round(data.budget/max(1,data.days*3)*0.35,2) if data.budget else 0,'category':cat,'duration_hours':2,'verified':False})
        days.append({'day':d,'title':f'{data.destination} · Day {d}','activities':acts})
    return {'mode':'fallback','destination':data.destination,'days':days,'notice':'Structured starter itinerary. Make sure Ollama is running for personalized AI planning; verify specific places and prices.'}
@app.post('/api/ai/destinations')
async def discover_destinations(data:dict,user=Depends(current_user)):
    content=await ai_chat('Suggest destinations. Return ONLY JSON {"recommendations":[{"name":"","reason":"","best_for":"","budget_level":""}]}. Do not state live prices or visa eligibility.',json.dumps(data))
    if content:
        try: return {'mode':'ai',**json.loads(content)}
        except Exception: raise HTTPException(502,'Could not parse destination suggestions')
    return {'mode':'curated-fallback','recommendations':[{'name':'Coorg, India','reason':'Coffee estates, forested hills and a relaxed pace.','best_for':'Nature, food, slow travel','budget_level':'Mid-range'},{'name':'Udaipur, India','reason':'Lakeside heritage, architecture and regional cuisine.','best_for':'Culture, couples, photography','budget_level':'Mid-range'},{'name':'Bali, Indonesia','reason':'Beaches, temples, wellness and varied landscapes.','best_for':'Beach, adventure, wellness','budget_level':'Varies'}]}
@app.post('/api/ai/assistant')
async def assistant(data:AssistantIn,user=Depends(current_user),session:Session=Depends(db)):
    trip=owned_trip(data.trip_id,user,session) if data.trip_id else None
    profile=json.loads(user.travel_preferences_json or '{}')
    if trip:
        context=f'Current trip: {trip.destination}, {trip.days} days, budget {trip.budget} {trip.currency}, mode {trip.travel_mode}. Trip-specific preferences: {trip.trip_preferences_json}. Itinerary: {trip.itinerary_json}.'
    else:
        context='No trip selected.'
    content=await ai_chat('You are Wanderlust, a practical travel assistant. Use trip-specific settings as authoritative; profile preferences are defaults only. Be transparent about uncertainty. Never invent live flight/hotel prices, weather, opening hours, visa rules or emergency numbers. Recommend checking official sources.',context+' Traveller profile defaults: '+json.dumps(profile)+' User question: '+data.message)
    return {'mode':'ai' if content else 'guided-fallback','reply':content or 'I can help with itinerary ideas, packing, budgeting and trip adjustments. For current conditions, use the Weather panel; for flights and hotels, check supplier results. Start Ollama and configure OLLAMA_URL / OLLAMA_MODEL to enable contextual local AI chat.'}

@app.get('/api/expenses')
def list_expenses(user=Depends(current_user),session:Session=Depends(db)):
    return [{'id':e.id,'title':e.title,'amount':e.amount,'currency':e.currency,'category':e.category,'trip_id':e.trip_id,'created_at':e.created_at.isoformat()} for e in session.query(Expense).filter_by(user_id=user.id).order_by(Expense.created_at.desc()).all()]
@app.post('/api/expenses')
def add_expense(data:ExpenseIn,user=Depends(current_user),session:Session=Depends(db)):
    if data.trip_id: owned_trip(data.trip_id,user,session)
    e=Expense(user_id=user.id,**data.model_dump());session.add(e);session.commit();session.refresh(e);return {'id':e.id,'title':e.title,'amount':e.amount,'currency':e.currency,'category':e.category,'trip_id':e.trip_id}
@app.delete('/api/expenses/{expense_id}')
def delete_expense(expense_id:int,user=Depends(current_user),session:Session=Depends(db)):
    e=session.query(Expense).filter_by(id=expense_id,user_id=user.id).first()
    if not e: raise HTTPException(404,'Expense not found')
    session.delete(e);session.commit();return {'deleted':True}
@app.get('/api/expenses/summary')
def expense_summary(user=Depends(current_user),session:Session=Depends(db)):
    rows=session.query(Expense).filter_by(user_id=user.id).all();return {'total':sum(e.amount for e in rows if e.currency==user.currency),'currency':user.currency,'count':len(rows),'by_category':{c:sum(e.amount for e in rows if e.category==c and e.currency==user.currency) for c in {e.category for e in rows}}}

@app.get('/api/places/saved')
def saved_places(user=Depends(current_user),session:Session=Depends(db)):
    return [{'id':p.id,'name':p.name,'source_url':p.source_url,'notes':p.notes} for p in session.query(SavedPlace).filter_by(user_id=user.id).all()]
@app.post('/api/places/saved')
def save_place(data:SavePlaceIn,user=Depends(current_user),session:Session=Depends(db)):
    p=SavedPlace(user_id=user.id,**data.model_dump());session.add(p);session.commit();session.refresh(p);return {'id':p.id,'name':p.name}
@app.delete('/api/places/saved/{place_id}')
def remove_place(place_id:int,user=Depends(current_user),session:Session=Depends(db)):
    p=session.query(SavedPlace).filter_by(id=place_id,user_id=user.id).first()
    if not p: raise HTTPException(404,'Saved place not found')
    session.delete(p);session.commit();return {'deleted':True}
@app.post('/api/import/social')
def import_social(data:dict,user=Depends(current_user),session:Session=Depends(db)):
    url=str(data.get('url','')).strip()
    if not url.startswith(('https://','http://')): raise HTTPException(400,'Enter a valid http or https URL')
    p=SavedPlace(user_id=user.id,name='Social inspiration — review place details',source_url=url,notes='Link saved for manual review. Automatic extraction depends on platform permissions and supported APIs.')
    session.add(p);session.commit();session.refresh(p);return {'status':'saved_for_review','saved_place_id':p.id,'message':'Link saved. Many social platforms restrict automated extraction; review the source and add places manually.'}

@app.get('/api/packing')
def packing_list(user=Depends(current_user),session:Session=Depends(db)):
    return [{'id':x.id,'title':x.title,'packed':x.packed,'trip_id':x.trip_id} for x in session.query(PackingItem).filter_by(user_id=user.id).all()]
@app.post('/api/packing')
def add_packing(data:PackingIn,user=Depends(current_user),session:Session=Depends(db)):
    if data.trip_id: owned_trip(data.trip_id,user,session)
    x=PackingItem(user_id=user.id,**data.model_dump());session.add(x);session.commit();session.refresh(x);return {'id':x.id,'title':x.title,'packed':x.packed,'trip_id':x.trip_id}
@app.patch('/api/packing/{item_id}')
def toggle_packing(item_id:int,packed:bool=Query(...),user=Depends(current_user),session:Session=Depends(db)):
    x=session.query(PackingItem).filter_by(id=item_id,user_id=user.id).first()
    if not x: raise HTTPException(404,'Packing item not found')
    x.packed=packed;session.commit();return {'id':x.id,'packed':x.packed}
@app.delete('/api/packing/{item_id}')
def delete_packing(item_id:int,user=Depends(current_user),session:Session=Depends(db)):
    x=session.query(PackingItem).filter_by(id=item_id,user_id=user.id).first()
    if not x: raise HTTPException(404,'Packing item not found')
    session.delete(x);session.commit();return {'deleted':True}

@app.get('/api/groups/ideas')
def list_ideas(trip_id:Optional[int]=None,user=Depends(current_user),session:Session=Depends(db)):
    q=session.query(GroupIdea).filter_by(user_id=user.id)
    if trip_id: q=q.filter_by(trip_id=trip_id)
    return [{'id':x.id,'title':x.title,'votes':x.votes,'trip_id':x.trip_id} for x in q.all()]
@app.post('/api/groups/ideas')
def add_idea(data:GroupIdeaIn,user=Depends(current_user),session:Session=Depends(db)):
    if data.trip_id: owned_trip(data.trip_id,user,session)
    x=GroupIdea(user_id=user.id,**data.model_dump());session.add(x);session.commit();session.refresh(x);return {'id':x.id,'title':x.title,'votes':x.votes}
@app.post('/api/groups/ideas/{idea_id}/vote')
def vote_idea(idea_id:int,user=Depends(current_user),session:Session=Depends(db)):
    x=session.query(GroupIdea).filter_by(id=idea_id,user_id=user.id).first()
    if not x: raise HTTPException(404,'Idea not found')
    x.votes+=1;session.commit();return {'id':x.id,'votes':x.votes}

@app.post('/api/wallet/documents')
async def upload_document(file:UploadFile=File(...),trip_id:Optional[int]=None,user=Depends(current_user),session:Session=Depends(db)):
    if trip_id: owned_trip(trip_id,user,session)
    allowed={'application/pdf','image/jpeg','image/png','image/webp'}
    if file.content_type not in allowed: raise HTTPException(415,'Only PDF, JPG, PNG and WEBP files are accepted')
    content=await file.read(MAX_UPLOAD_BYTES+1)
    if len(content)>MAX_UPLOAD_BYTES: raise HTTPException(413,'Maximum file size is 10 MB')
    UPLOAD_DIR.mkdir(parents=True,exist_ok=True); stored=f'{user.id}_{secrets.token_hex(16)}{Path(file.filename or "file").suffix.lower()}'
    (UPLOAD_DIR/stored).write_bytes(content)
    d=TravelDocument(user_id=user.id,trip_id=trip_id,filename=Path(file.filename or 'document').name,stored_name=stored,content_type=file.content_type,size=len(content))
    session.add(d);session.commit();session.refresh(d);return {'id':d.id,'filename':d.filename,'content_type':d.content_type,'size':d.size}
@app.get('/api/wallet/documents')
def list_documents(user=Depends(current_user),session:Session=Depends(db)):
    return [{'id':d.id,'filename':d.filename,'content_type':d.content_type,'size':d.size,'trip_id':d.trip_id} for d in session.query(TravelDocument).filter_by(user_id=user.id).all()]
@app.get('/api/wallet/documents/{doc_id}')
def download_document(doc_id:int,user=Depends(current_user),session:Session=Depends(db)):
    from fastapi.responses import FileResponse
    d=session.query(TravelDocument).filter_by(id=doc_id,user_id=user.id).first()
    if not d: raise HTTPException(404,'Document not found')
    path=UPLOAD_DIR/d.stored_name
    if not path.exists(): raise HTTPException(404,'Document file is missing')
    return FileResponse(path,media_type=d.content_type,filename=d.filename)
@app.delete('/api/wallet/documents/{doc_id}')
def delete_document(doc_id:int,user=Depends(current_user),session:Session=Depends(db)):
    d=session.query(TravelDocument).filter_by(id=doc_id,user_id=user.id).first()
    if not d: raise HTTPException(404,'Document not found')
    (UPLOAD_DIR/d.stored_name).unlink(missing_ok=True);session.delete(d);session.commit();return {'deleted':True}

@app.get('/api/weather')
async def weather(location:str=Query(min_length=2,max_length=120)):
    async with httpx.AsyncClient(timeout=15) as c:
        geo=await c.get('https://geocoding-api.open-meteo.com/v1/search',params={'name':location,'count':1,'language':'en','format':'json'})
        geo.raise_for_status(); results=geo.json().get('results',[])
        if not results: raise HTTPException(404,'Could not find that location')
        place=results[0]
        r=await c.get('https://api.open-meteo.com/v1/forecast',params={'latitude':place['latitude'],'longitude':place['longitude'],'daily':'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max','timezone':'auto','forecast_days':7})
        r.raise_for_status();return {'location':f"{place['name']}, {place.get('country','')}",'timezone':r.json().get('timezone'),'daily':r.json().get('daily'),'source':'Open-Meteo','updated_at':datetime.now(timezone.utc).isoformat()}
@app.get('/api/currency/convert')
async def currency_convert(amount:float=Query(gt=0),base:str='INR',target:str='USD'):
    base=base.upper();target=target.upper()
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.get(f'https://open.er-api.com/v6/latest/{base}');r.raise_for_status();data=r.json()
    rate=data.get('rates',{}).get(target)
    if not rate: raise HTTPException(400,'Unsupported currency code')
    return {'amount':amount,'base':base,'target':target,'rate':rate,'converted':round(amount*rate,2),'updated_at':data.get('time_last_update_utc'),'source':'open.er-api.com'}

# Cache successful searches for one hour.
# Place-search cache: results for one hour.
_PLACES_CACHE = {}
_PLACES_CACHE_TTL = 3600

# Destination geocoding cache: one day.
_DESTINATION_CACHE = {}
_DESTINATION_CACHE_TTL = 86400


def get_place_search_tags(query: str):
    """Convert common search terms into OpenStreetMap category filters."""

    q = query.lower().strip()

    if any(word in q for word in ["beach", "coast", "seaside"]):
        return [("natural", "beach"), ("leisure", "beach_resort")]

    if any(word in q for word in ["restaurant", "food", "dining", "eat"]):
        return [("amenity", "restaurant|cafe|fast_food|food_court")]

    if any(word in q for word in ["cafe", "coffee"]):
        return [("amenity", "cafe")]

    if any(word in q for word in ["museum", "gallery", "art"]):
        return [("tourism", "museum|gallery")]

    if any(word in q for word in ["hotel", "hostel", "stay", "accommodation"]):
        return [("tourism", "hotel|hostel|guest_house|motel")]

    if any(word in q for word in ["park", "garden", "nature"]):
        return [("leisure", "park|garden")]

    if any(word in q for word in ["temple", "church", "mosque", "religious"]):
        return [("amenity", "place_of_worship")]

    if any(word in q for word in ["shopping", "mall", "market"]):
        return [("shop", "mall|department_store|supermarket")]

    if any(word in q for word in ["viewpoint", "sunset", "scenic"]):
        return [("tourism", "viewpoint")]

    if any(word in q for word in ["nightlife", "bar", "pub", "club"]):
        return [("amenity", "bar|pub|nightclub")]

    # General sightseeing, tourist attractions and hidden gems.
    return [
        ("tourism", "attraction|viewpoint|museum|gallery|zoo|aquarium|theme_park"),
        ("historic", "monument|castle|ruins|archaeological_site")
    ]



@app.get('/api/places/search')
async def places_search(
    location: str = Query(min_length=2, max_length=120),
    query: str = Query(default='tourist attractions', min_length=2, max_length=100)
):
    """Find OpenStreetMap places with multiple free search endpoints."""

    location_key = location.strip().lower()
    query_key = query.strip().lower()
    cache_key = (location_key, query_key)

    cached = _PLACES_CACHE.get(cache_key)
    if cached and time.monotonic() - cached["time"] < _PLACES_CACHE_TTL:
        return cached["data"]

    headers = {
        "User-Agent": "WanderlustTravelPlanner/1.0 (travel planning application)"
    }

    # Resolve destination, using the existing one-day cache.
    destination_entry = _DESTINATION_CACHE.get(location_key)

    try:
        if (
            destination_entry
            and time.monotonic() - destination_entry["time"] < _DESTINATION_CACHE_TTL
        ):
            bounds = destination_entry["bounds"]
        else:
            async with httpx.AsyncClient(timeout=12, headers=headers) as client:
                geo_response = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={
                        "q": location,
                        "format": "jsonv2",
                        "limit": 1
                    }
                )
                geo_response.raise_for_status()
                geo_results = geo_response.json()

            if not geo_results:
                raise HTTPException(
                    404,
                    "Destination not found. Try including the country name."
                )

            raw_bounds = geo_results[0].get("boundingbox")
            if not raw_bounds or len(raw_bounds) != 4:
                raise HTTPException(502, "Could not determine destination boundaries.")

            south, north, west, east = map(float, raw_bounds)
            bounds = (south, north, west, east)

            _DESTINATION_CACHE[location_key] = {
                "time": time.monotonic(),
                "bounds": bounds
            }

    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(504, "Destination lookup timed out. Please try again.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not look up this destination.")

    south, north, west, east = bounds
    bbox = f"({south},{west},{north},{east})"

    selectors = []
    for tag, values in get_place_search_tags(query):
        for element_type in ("node", "way", "relation"):
            selectors.append(
                f'{element_type}["{tag}"~"{values}"]{bbox};'
            )

    overpass_query = (
        "[out:json][timeout:10];"
        "(" + "".join(selectors) + ");"
        "out center 30;"
    )

    overpass_data = None

    # Try two independent public Overpass servers.
    overpass_servers = [
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter"
    ]

    for server in overpass_servers:
        try:
            async with httpx.AsyncClient(timeout=8, headers=headers) as client:
                response = await client.post(
                    server,
                    data={"data": overpass_query}
                )
                response.raise_for_status()
                result = response.json()

                if isinstance(result, dict) and "elements" in result:
                    overpass_data = result
                    break

        except (httpx.HTTPError, ValueError, TypeError):
            continue

    # Fallback: bounded Nominatim search if Overpass is unavailable
    # or returns no matching places.
    if not overpass_data or not overpass_data.get("elements"):
        try:
            async with httpx.AsyncClient(timeout=8, headers=headers) as client:
                response = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={
                        "q": query,
                        "format": "jsonv2",
                        "limit": 30,
                        "addressdetails": 1,
                        "viewbox": f"{west},{north},{east},{south}",
                        "bounded": 1
                    }
                )
                response.raise_for_status()
                nominatim_results = response.json()

            fallback_elements = []

            for result in nominatim_results:
                address_data = result.get("address", {})
                osm_type = str(result.get("osm_type", "")).lower()
                osm_id = result.get("osm_id")

                if osm_type not in ("node", "way", "relation") or not osm_id:
                    continue

                tags = {
                    "name": result.get("name") or
                            result.get("display_name", "").split(",")[0],
                    "addr:street": address_data.get("road"),
                    "addr:housenumber": address_data.get("house_number"),
                    "addr:suburb": address_data.get("suburb"),
                    "addr:city": address_data.get("city") or
                                 address_data.get("town") or
                                 address_data.get("village"),
                    "addr:state": address_data.get("state"),
                    "addr:postcode": address_data.get("postcode"),
                    "addr:country": address_data.get("country")
                }

                category_class = result.get("class")
                category_type = result.get("type")

                if category_class in (
                    "amenity", "tourism", "natural",
                    "leisure", "historic", "shop"
                ):
                    tags[category_class] = category_type

                fallback_elements.append({
                    "type": osm_type,
                    "id": osm_id,
                    "lat": result.get("lat"),
                    "lon": result.get("lon"),
                    "tags": tags
                })

            overpass_data = {"elements": fallback_elements}

        except (httpx.HTTPError, ValueError, TypeError):
            if not overpass_data:
                overpass_data = {"elements": []}

    # Convert results into the format expected by the frontend.
    places = []
    seen = set()

    for item in overpass_data.get("elements", []):
        tags = item.get("tags", {})

        try:
            if "lat" in item and "lon" in item:
                lat = float(item["lat"])
                lon = float(item["lon"])
            else:
                center = item.get("center", {})
                lat = float(center["lat"])
                lon = float(center["lon"])

            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue

        except (KeyError, TypeError, ValueError):
            continue

        osm_type = item.get("type")
        osm_id = item.get("id")

        if not osm_type or not osm_id:
            continue

        place_id = f"{osm_type}/{osm_id}"
        if place_id in seen:
            continue
        seen.add(place_id)

        name = (
            tags.get("name")
            or tags.get("brand")
            or tags.get("operator")
            or "Unnamed place"
        )

        address_parts = []
        street = tags.get("addr:street")
        house_number = tags.get("addr:housenumber")

        if street:
            address_parts.append(
                f"{house_number} {street}".strip()
                if house_number else street
            )

        for field in (
            "addr:suburb", "addr:city", "addr:state",
            "addr:postcode", "addr:country"
        ):
            value = tags.get(field)
            if value and value not in address_parts:
                address_parts.append(value)

        address = ", ".join(address_parts) if address_parts else location

        category = (
            tags.get("amenity")
            or tags.get("tourism")
            or tags.get("natural")
            or tags.get("leisure")
            or tags.get("historic")
            or tags.get("shop")
            or "place"
        )

        places.append({
            "id": place_id,
            "name": name,
            "address": address,
            "lat": lat,
            "lon": lon,
            "category": category,
            "maps_url": f"https://www.openstreetmap.org/{place_id}"
        })

    data = {
        "mode": "openstreetmap",
        "source": "OpenStreetMap contributors",
        "places": places,
        "message": "No matching places found." if not places else None
    }

    _PLACES_CACHE[cache_key] = {
        "time": time.monotonic(),
        "data": data
    }

    return data


@app.get('/api/hotels/search')
async def hotel_search(cityCode:str,checkInDate:str,checkOutDate:str,adults:int=1):
    cid=os.getenv('AMADEUS_CLIENT_ID');secret=os.getenv('AMADEUS_CLIENT_SECRET')
    if not cid or not secret: return {'mode':'provider-not-configured','hotels':[],'message':'Add Amadeus API credentials to enable hotel search. No prices or availability are fabricated.'}
    async with httpx.AsyncClient(timeout=25) as c:
        auth=await c.post('https://test.api.amadeus.com/v1/security/oauth2/token',data={'grant_type':'client_credentials','client_id':cid,'client_secret':secret},headers={'Content-Type':'application/x-www-form-urlencoded'})
        auth.raise_for_status();token=auth.json()['access_token']
        ids=await c.get('https://test.api.amadeus.com/v1/reference-data/locations/hotels/by-city',headers={'Authorization':f'Bearer {token}'},params={'cityCode':cityCode.upper(),'hotelSource':'ALL'})
        if ids.status_code>=400: raise HTTPException(502,'Hotel directory search failed')
        hotel_ids=[h.get('hotelId') for h in ids.json().get('data',[])[:20] if h.get('hotelId')]
        if not hotel_ids: return {'mode':'amadeus-test','hotels':[],'notice':'No hotel properties were returned for this city code.'}
        offers=await c.get('https://test.api.amadeus.com/v3/shopping/hotel-offers',headers={'Authorization':f'Bearer {token}'},params=[('hotelIds',','.join(hotel_ids)),('checkInDate',checkInDate),('checkOutDate',checkOutDate),('adults',adults)])
        if offers.status_code>=400: raise HTTPException(502,'Hotel offers search failed')
        return {'mode':'amadeus-test','hotels':offers.json().get('data',[]),'notice':'Test-environment inventory only. Confirm final rates, taxes and availability with the supplier.'}

@app.get('/api/travel/requirements')
def travel_requirements(nationality:str=Query(min_length=2),destination:str=Query(min_length=2)):
    return {'nationality':nationality,'destination':destination,'notice':'Entry rules change frequently. This tool does not determine visa eligibility. Confirm requirements with the destination government or embassy before booking.','official_sources':[{'name':'IATA Travel Centre','url':'https://www.iatatravelcentre.com/'},{'name':'Government travel advice (UK FCDO)','url':'https://www.gov.uk/foreign-travel-advice'},{'name':'India MEA','url':'https://www.mea.gov.in/'}]}
@app.get('/api/flights/search')
async def flight_search(origin:str,destination:str,date:str,adults:int=1):
    cid=os.getenv('AMADEUS_CLIENT_ID');secret=os.getenv('AMADEUS_CLIENT_SECRET')
    if not cid or not secret: return {'mode':'provider-not-configured','offers':[],'message':'Add Amadeus API credentials to enable live flight search. No prices or availability are fabricated.'}
    async with httpx.AsyncClient(timeout=25) as c:
        auth=await c.post('https://test.api.amadeus.com/v1/security/oauth2/token',data={'grant_type':'client_credentials','client_id':cid,'client_secret':secret},headers={'Content-Type':'application/x-www-form-urlencoded'})
        auth.raise_for_status();token=auth.json()['access_token']
        r=await c.get('https://test.api.amadeus.com/v2/shopping/flight-offers',headers={'Authorization':f'Bearer {token}'},params={'originLocationCode':origin.upper(),'destinationLocationCode':destination.upper(),'departureDate':date,'adults':adults,'max':10,'currencyCode':'INR'})
        if r.status_code>=400: raise HTTPException(502,'Flight provider search failed. Check airport codes and date.')
        return {'mode':'amadeus-test','offers':r.json().get('data',[]),'dictionaries':r.json().get('dictionaries',{}),'notice':'Amadeus test-environment results. Confirm final fare and availability with the airline or booking provider.'}

@app.get('/api/features')
def feature_catalog():
    return {'features':[{'id':1,'name':'AI itinerary generator','status':'working with AI key or structured fallback'},{'id':2,'name':'Destination discovery','status':'working with AI key or curated fallback'},{'id':3,'name':'Budget planner','status':'persistent expense tracking'},{'id':4,'name':'Interactive map','status':'Google Maps links; add maps key for embedded map/places'},{'id':5,'name':'Vibe-based planning','status':'connected to itinerary generation'},{'id':6,'name':'Social import','status':'secure URL intake; platform extraction requires supported API/permission'},{'id':7,'name':'Travel assistant','status':'AI key enables contextual responses'},{'id':8,'name':'Group planner','status':'personal trip idea voting MVP; invitations/realtime require deployment setup'},{'id':9,'name':'Travel wallet','status':'private local document upload/download'},{'id':10,'name':'Local insider','status':'AI suggestions; live place verification requires Maps key'},{'id':11,'name':'Flight intelligence','status':'Amadeus test API adapter; hotel provider not configured'},{'id':12,'name':'Travel safety','status':'official source links; live advisories need a licensed feed'},{'id':13,'name':'Visa requirements','status':'official source links; no automated eligibility decision'},{'id':14,'name':'Multi-currency','status':'live exchange-rate conversion'},{'id':15,'name':'Voice assistant','status':'browser speech API can be integrated in supported browsers'}]}
@app.get('/api/integrations/status')
def integration_status():
    return {'ollama':bool(os.getenv('OLLAMA_URL')),'ollama_model':os.getenv('OLLAMA_MODEL','qwen3:8b'),'google_maps':bool(os.getenv('GOOGLE_MAPS_API_KEY')),'amadeus':bool(os.getenv('AMADEUS_CLIENT_ID') and os.getenv('AMADEUS_CLIENT_SECRET')),'routing':'public-osrm-demo','geocoding':'openstreetmap-nominatim','database':'postgresql' if DATABASE_URL.startswith('postgres') else 'sqlite','currency':'public-rate-api','weather':'open-meteo'}


# -------------------- Complete trip workspace APIs --------------------
@app.get('/api/trips/{trip_id}/collection')
def get_trip_collection(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    owned_trip(trip_id,user,session)
    rows=session.query(TripCollectionItem).filter_by(trip_id=trip_id,user_id=user.id).order_by(TripCollectionItem.created_at.desc()).all()
    return [{'id':x.id,'kind':x.kind,'title':x.title,'description':x.description,'source_url':x.source_url,'created_at':x.created_at.isoformat()} for x in rows]

@app.post('/api/trips/{trip_id}/collection')
def add_trip_collection_item(trip_id:int,data:CollectionItemIn,user=Depends(current_user),session:Session=Depends(db)):
    owned_trip(trip_id,user,session)
    if data.source_url:
        parsed=urlparse(data.source_url)
        if parsed.scheme not in ('http','https') or not parsed.hostname:
            raise HTTPException(400,'Enter a valid web link.')
    item=TripCollectionItem(user_id=user.id,trip_id=trip_id,**data.model_dump())
    session.add(item);session.commit();session.refresh(item)
    return {'id':item.id,'kind':item.kind,'title':item.title,'description':item.description,'source_url':item.source_url}

@app.delete('/api/trips/{trip_id}/collection/{item_id}')
def delete_trip_collection_item(trip_id:int,item_id:int,user=Depends(current_user),session:Session=Depends(db)):
    owned_trip(trip_id,user,session)
    item=session.query(TripCollectionItem).filter_by(id=item_id,trip_id=trip_id,user_id=user.id).first()
    if not item: raise HTTPException(404,'Trip item not found.')
    session.delete(item);session.commit();return {'deleted':True}

@app.put('/api/trips/{trip_id}/status')
def update_trip_status(trip_id:int,data:TripStatusIn,user=Depends(current_user),session:Session=Depends(db)):
    trip=owned_trip(trip_id,user,session)
    trip.status=data.status
    if data.archived is not None: trip.archived=data.archived
    session.commit();session.refresh(trip)
    return {'id':trip.id,'status':trip.status,'archived':trip.archived}

@app.put('/api/trips/{trip_id}/preferences')
def update_trip_preferences(trip_id:int,data:TripPreferencesIn,user=Depends(current_user),session:Session=Depends(db)):
    trip=owned_trip(trip_id,user,session)
    trip.trip_preferences_json=json.dumps(data.model_dump())
    session.commit()
    return {'trip_id':trip.id,'preferences':data.model_dump()}

@app.post('/api/trips/{trip_id}/duplicate')
def duplicate_trip(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    source=owned_trip(trip_id,user,session)
    copy=Trip(owner_id=user.id,title=f'{source.title} (copy)',destination=source.destination,start_date=None,
        days=source.days,budget=source.budget,vibe=source.vibe,currency=source.currency,
        itinerary_json=source.itinerary_json,travel_mode=source.travel_mode,status='planning',
        trip_preferences_json=source.trip_preferences_json,route_json='{}')
    session.add(copy);session.commit();session.refresh(copy)
    return trip_json(copy)

@app.get('/api/trips/{trip_id}/review')
def get_trip_review(trip_id:int,user=Depends(current_user),session:Session=Depends(db)):
    owned_trip(trip_id,user,session)
    review=session.query(TripReview).filter_by(trip_id=trip_id,user_id=user.id).first()
    if not review: return None
    return {'id':review.id,'rating':review.rating,'feedback':json.loads(review.feedback_json or '{}'),'public':review.public,'created_at':review.created_at.isoformat()}

@app.put('/api/trips/{trip_id}/review')
def save_trip_review(trip_id:int,data:ReviewIn,user=Depends(current_user),session:Session=Depends(db)):
    trip=owned_trip(trip_id,user,session)
    if trip.status!='completed':
        raise HTTPException(409,'Mark the trip completed before writing its post-trip review.')
    review=session.query(TripReview).filter_by(trip_id=trip_id,user_id=user.id).first()
    if not review:
        review=TripReview(user_id=user.id,trip_id=trip_id,rating=data.rating,feedback_json=json.dumps(data.feedback),public=False)
        session.add(review)
    review.rating=data.rating
    review.feedback_json=json.dumps(data.feedback)
    # Public sharing is opt-in and explicitly persisted from the request.
    review.public=data.public
    session.commit();session.refresh(review)
    return {'id':review.id,'rating':review.rating,'feedback':json.loads(review.feedback_json),'public':review.public}

@app.put('/api/auth/travel-profile')
def update_full_travel_profile(data:TripPreferencesIn,user=Depends(current_user),session:Session=Depends(db)):
    user.travel_preferences_json=json.dumps(data.model_dump())
    session.commit()
    return {'travel_preferences':data.model_dump()}

@app.get('/api/auth/travel-profile')
def get_full_travel_profile(user=Depends(current_user)):
    return {'travel_preferences':json.loads(user.travel_preferences_json or '{}'),
            'preferred_travel_modes':json.loads(user.preferred_travel_modes_json or '[]'),
            'travel_companion':user.travel_companion or 'solo'}

@app.post('/api/routes/alternatives')
async def route_alternatives(data:RouteRequestIn,user=Depends(current_user)):
    # Public OSM/OSRM endpoints are a development adapter, not production SLA infrastructure.
    headers={'User-Agent':'WanderlustTravelPlanner/1.0 (route discovery)'}
    async with httpx.AsyncClient(timeout=25,headers=headers,follow_redirects=True) as client:
        coords=[]
        for place in (data.origin,data.destination):
            geo=await client.get('https://nominatim.openstreetmap.org/search',params={'q':place,'format':'jsonv2','limit':1})
            if geo.status_code>=400: raise HTTPException(502,'OpenStreetMap geocoding is temporarily unavailable.')
            matches=geo.json()
            if not matches: raise HTTPException(404,f'Could not locate {place}. Try a more specific city or address.')
            coords.append((float(matches[0]['lon']),float(matches[0]['lat'])))
        a,b=coords
        route=await client.get(f'https://router.project-osrm.org/route/v1/driving/{a[0]},{a[1]};{b[0]},{b[1]}',
            params={'alternatives':'true','overview':'full','geometries':'geojson','steps':'true'})
        if route.status_code>=400: raise HTTPException(502,'The route provider could not calculate this journey.')
        payload=route.json()
        if payload.get('code')!='Ok' or not payload.get('routes'):
            raise HTTPException(404,'No drivable route was returned for these locations.')
        routes=payload['routes']
        shortest=min(routes,key=lambda x:x.get('distance',float('inf')))
        fastest=min(routes,key=lambda x:x.get('duration',float('inf')))
        result=[]
        for index,r in enumerate(routes):
            if r is shortest: label='Shortest'
            elif r is fastest: label='Fastest'
            else: label=f'Alternative {index+1}'
            result.append({'id':str(index),'label':label,'distance_km':round(r['distance']/1000,1),
                'duration_minutes':round(r['duration']/60),'geometry':r.get('geometry'),
                'legs':r.get('legs',[]),'provider':'OSRM / OpenStreetMap',
                'scores':{'shortest':round(100*r['distance']/max(shortest['distance'],1),1) if r is shortest else round(100*shortest['distance']/max(r['distance'],1),1),
                          'fastest':round(100*fastest['duration']/max(r['duration'],1),1) if r is fastest else round(100*fastest['duration']/max(r['duration'],1),1),
                          'scenic':None,'adventure':None,'better_road':None},
                'confidence':'Distance and duration are provider measurements. Scenic, adventure and road-quality scores are unavailable because this provider response does not contain verified scenery, road-surface, elevation, toll or condition data.'})
        return {'origin':data.origin,'destination':data.destination,'mode':data.profile,
            'alternatives':result,'provider':'OSRM demo routing service',
            'strategy_availability':{'shortest':'available','fastest':'available','scenic':'requires scenic/landscape datasets','adventure':'requires activity and terrain datasets','better_road':'requires road-surface and road-condition datasets'},
            'notice':'Shortest and fastest are ranked from route distance and estimated duration. Scenic, adventure and better-road ranking are deliberately not fabricated; they require additional verified datasets. Public OSRM is a demo endpoint, not production infrastructure. Bike-specific restrictions, live traffic, tolls and closures are not guaranteed.'}

@app.get('/api/account/export')
def export_account(user=Depends(current_user),session:Session=Depends(db)):
    trips=session.query(Trip).filter_by(owner_id=user.id).all()
    expenses=session.query(Expense).filter_by(user_id=user.id).all()
    places=session.query(SavedPlace).filter_by(user_id=user.id).all()
    packing=session.query(PackingItem).filter_by(user_id=user.id).all()
    return {'profile':user_json(user),'trips':[trip_json(t) for t in trips],
        'expenses':[{'title':x.title,'amount':x.amount,'currency':x.currency,'category':x.category,'trip_id':x.trip_id} for x in expenses],
        'saved_places':[{'name':x.name,'source_url':x.source_url,'notes':x.notes} for x in places],
        'packing':[{'title':x.title,'packed':x.packed,'trip_id':x.trip_id} for x in packing],
        'exported_at':datetime.now(timezone.utc).isoformat()}


# Lightweight single-process abuse protection for local/single-instance deployments.
# Use a shared Redis-backed limiter at multi-worker/production scale.
from collections import defaultdict, deque
from fastapi import Request
_rate_windows=defaultdict(deque)
@app.middleware('http')
async def basic_rate_limit(request: Request, call_next):
    if request.url.path.startswith('/api/'):
        now=time.time(); key=(request.client.host if request.client else 'unknown', request.url.path)
        window=_rate_windows[key]
        while window and now-window[0]>60: window.popleft()
        limit=8 if request.url.path in {'/api/auth/login','/api/auth/register','/api/auth/token'} else 180
        if len(window)>=limit:
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=429,content={'detail':'Too many requests. Please wait a minute and try again.'},headers={'Retry-After':'60'})
        window.append(now)
    return await call_next(request)

# Register additive feature routes only after core models, dependencies and app are defined.
from . import extended_features  # noqa: E402,F401
