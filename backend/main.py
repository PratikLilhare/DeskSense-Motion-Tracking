from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, DateTime, String, Float
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.sql import func
from pydantic import BaseModel
import asyncio
from datetime import datetime, timezone, timedelta
import os
import google.generativeai as genai

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://motionuser:motionpassword@localhost:5432/motiondb")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class MotionEvent(Base):
    __tablename__ = "motion_events"
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    device_ip = Column(String, index=True)
    location = Column(String, index=True, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    rssi = Column(Integer, nullable=True)
    light_level = Column(Integer, nullable=True)
    temperature_c = Column(Float, nullable=True)
    trigger_count = Column(Integer, default=1)
    quiet_time_ms = Column(Integer, nullable=True)

class DeviceHeartbeat(Base):
    __tablename__ = "device_heartbeats"
    id = Column(Integer, primary_key=True, index=True)
    device_ip = Column(String, unique=True, index=True)
    last_seen = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    status = Column(String, default="online")
    location = Column(String, nullable=True)
    uptime_ms = Column(Integer, nullable=True)
    free_heap = Column(Integer, nullable=True)
    battery_v = Column(Float, nullable=True)
    firmware_version = Column(String, nullable=True)

class MotionPayload(BaseModel):
    location: str = "unknown"
    duration_ms: int = 0
    rssi: int = 0
    light_level: int | None = None
    temperature_c: float | None = None
    trigger_count: int = 1
    quiet_time_ms: int | None = None

class HeartbeatPayload(BaseModel):
    location: str = "unknown"
    uptime_ms: int = 0
    free_heap: int = 0
    battery_v: float = 0.0
    firmware_version: str = "1.0.0"

class AnalyticsPayload(BaseModel):
    total_desk_time_min: int
    focus_blocks: list[int]
    interruptions: int
    avg_break_min: int

Base.metadata.create_all(bind=engine)

app = FastAPI(title="MotionWatch API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for d in disconnected:
            self.disconnect(d)

manager = ConnectionManager()

@app.post("/motion")
async def record_motion(request: Request, db: Session = Depends(get_db)):
    client_host = request.client.host
    
    try:
        data = await request.json()
    except Exception:
        data = {}
        
    payload = MotionPayload(**data)
    
    new_event = MotionEvent(
        device_ip=client_host,
        location=payload.location,
        duration_ms=payload.duration_ms,
        rssi=payload.rssi,
        light_level=payload.light_level,
        temperature_c=payload.temperature_c,
        trigger_count=payload.trigger_count,
        quiet_time_ms=payload.quiet_time_ms
    )
    db.add(new_event)
    db.commit()
    db.refresh(new_event)
    
    device = db.query(DeviceHeartbeat).filter(DeviceHeartbeat.device_ip == client_host).first()
    if not device:
        device = DeviceHeartbeat(device_ip=client_host, location=payload.location)
        db.add(device)
    else:
        device.last_seen = func.now()
        device.status = "online"
        device.location = payload.location
    db.commit()

    event_data = {
        "type": "motion",
        "id": new_event.id,
        "timestamp": new_event.timestamp.isoformat(),
        "device_ip": client_host,
        "location": payload.location,
        "duration_ms": payload.duration_ms,
        "rssi": payload.rssi,
        "light_level": payload.light_level,
        "temperature_c": payload.temperature_c,
        "trigger_count": payload.trigger_count,
        "quiet_time_ms": payload.quiet_time_ms
    }
    await manager.broadcast(event_data)
    
    return {"status": "success", "id": new_event.id}

@app.post("/heartbeat")
async def record_heartbeat(request: Request, db: Session = Depends(get_db)):
    client_host = request.client.host
    
    try:
        data = await request.json()
    except Exception:
        data = {}
        
    payload = HeartbeatPayload(**data)
    
    device = db.query(DeviceHeartbeat).filter(DeviceHeartbeat.device_ip == client_host).first()
    if not device:
        device = DeviceHeartbeat(
            device_ip=client_host,
            location=payload.location,
            uptime_ms=payload.uptime_ms,
            free_heap=payload.free_heap,
            battery_v=payload.battery_v,
            firmware_version=payload.firmware_version
        )
        db.add(device)
    else:
        device.last_seen = func.now()
        device.status = "online"
        device.location = payload.location
        device.uptime_ms = payload.uptime_ms
        device.free_heap = payload.free_heap
        device.battery_v = payload.battery_v
        device.firmware_version = payload.firmware_version
    db.commit()
    return {"status": "success"}

@app.get("/events")
def get_events(limit: int = 100, db: Session = Depends(get_db)):
    events = db.query(MotionEvent).order_by(MotionEvent.timestamp.desc()).limit(limit).all()
    return events

@app.get("/devices")
def get_devices(db: Session = Depends(get_db)):
    # Consider device offline if not seen in 5 minutes
    devices = db.query(DeviceHeartbeat).all()
    now_utc = datetime.now(timezone.utc)
    
    for device in devices:
        if device.last_seen:
            last_seen_aware = device.last_seen
            if last_seen_aware.tzinfo is None:
                last_seen_aware = last_seen_aware.replace(tzinfo=timezone.utc)
                
            if now_utc - last_seen_aware > timedelta(minutes=5):
                device.status = "offline"
            else:
                device.status = "online"
    
    db.commit()
    return devices

@app.get("/heatmap")
def get_heatmap(db: Session = Depends(get_db)):
    events = db.query(MotionEvent.timestamp).all()
    heatmap_data = {str(i): 0 for i in range(24)}
    
    for (ts,) in events:
        if ts:
            hour = ts.hour
            heatmap_data[str(hour)] += 1
            
    return heatmap_data

@app.get("/analytics/daily")
def get_daily_analytics(date: str = None, db: Session = Depends(get_db)):
    target_date = datetime.now(timezone.utc).date()
    if date:
        try:
            target_date = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            pass
            
    start_of_day = datetime.combine(target_date, datetime.min.time()).replace(tzinfo=timezone.utc)
    end_of_day = datetime.combine(target_date, datetime.max.time()).replace(tzinfo=timezone.utc)
    
    events = db.query(MotionEvent).filter(
        MotionEvent.timestamp >= start_of_day,
        MotionEvent.timestamp <= end_of_day
    ).order_by(MotionEvent.timestamp.asc()).all()
    
    if not events:
        return {
            "date": target_date.isoformat(),
            "total_desk_time_min": 0,
            "focus_blocks": [],
            "interruptions": 0,
            "avg_break_min": 0,
            "ai_summary": "No activity detected today."
        }
        
    focus_blocks = []
    interruptions = 0
    breaks = []
    
    current_block_start = events[0].timestamp
    last_event_time = events[0].timestamp
    
    GAP_THRESHOLD_MIN = 10 
    
    for event in events[1:]:
        gap = (event.timestamp - last_event_time).total_seconds() / 60.0
        
        if gap > GAP_THRESHOLD_MIN:
            block_length = (last_event_time - current_block_start).total_seconds() / 60.0
            focus_blocks.append(int(block_length))
            
            breaks.append(gap)
            interruptions += 1
            
            current_block_start = event.timestamp
            
        last_event_time = event.timestamp
        
    final_block_length = (last_event_time - current_block_start).total_seconds() / 60.0
    focus_blocks.append(int(final_block_length))
        
    total_desk_time = sum(focus_blocks)
    avg_break = sum(breaks) / len(breaks) if breaks else 0
    
    summary = ""
    if total_desk_time > 240:
        summary += f"You spent approximately {total_desk_time//60}h {total_desk_time%60}m at your desk today across {len(focus_blocks)} sessions. "
    else:
        summary += f"Light desk day with {total_desk_time}m total time. "
        
    if focus_blocks:
        longest_block = max(focus_blocks)
        if longest_block > 60:
            summary += f"Your longest uninterrupted presence block was {longest_block//60}h {longest_block%60}m. "
        else:
            summary += f"Your longest continuous block was only {longest_block}m. "
            
    if interruptions > 5:
        summary += f"Presence was fragmented with {interruptions} desk departures averaging {int(avg_break)} minutes."
    elif interruptions > 0:
        summary += f"Consistent presence with {interruptions} breaks."
        
    return {
        "date": target_date.isoformat(),
        "total_desk_time_min": total_desk_time,
        "focus_blocks": focus_blocks,
        "interruptions": interruptions,
        "avg_break_min": int(avg_break),
        "ai_summary": summary.strip()
    }

@app.post("/analytics/evaluate")
async def evaluate_analytics(payload: AnalyticsPayload):
    if not GEMINI_API_KEY:
        return {"ai_summary": "Error: GEMINI_API_KEY environment variable is missing. The backend requires your API key to generate real AI insights."}
        
    prompt = f"""
    Analyze these daily desk productivity metrics. Identify focus quality, fragmentation, and unusual trends.
    Be realistic, grounded, and cautious. Do not claim to know the user's cognitive state (e.g., do not say "You were deeply focused"). 
    Instead, talk about "continuous presence" or "uninterrupted blocks". Focus purely on behavioral patterns.
    
    Metrics:
    - Total desk time: {payload.total_desk_time_min} minutes
    - Focus blocks (lengths in min): {payload.focus_blocks}
    - Interruptions: {payload.interruptions}
    - Average break length: {payload.avg_break_min} minutes
    
    Provide a concise, insightful 2-3 sentence summary.
    """
    
    try:
        model = genai.GenerativeModel('gemini-2.5-flash-lite')
        response = model.generate_content(prompt)
        return {"ai_summary": response.text.strip()}
    except Exception as e:
        return {"ai_summary": f"Failed to generate AI summary: {str(e)}"}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
