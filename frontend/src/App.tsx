import { useEffect, useState, useRef } from 'react';
import { Activity, Clock, Server, BarChart3, Brain } from 'lucide-react';
import { formatDistanceToNow, format } from 'date-fns';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import './App.css';

interface MotionEvent {
  id: number;
  timestamp: string;
  device_ip: string;
}

interface Device {
  id: number;
  device_ip: string;
  last_seen: string;
  status: string;
}

interface DailyAnalytics {
  date: string;
  total_desk_time_min: number;
  focus_blocks: number[];
  interruptions: number;
  avg_break_min: number;
  ai_summary: string;
}

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const WS_BASE = import.meta.env.VITE_WS_URL || API_BASE.replace(/^http/, 'ws') + '/ws';

function App() {
  const [events, setEvents] = useState<MotionEvent[]>([]);
  const [devices, setDevices] = useState<Device[]>([]);
  const [heatmap, setHeatmap] = useState<Record<string, number>>({});
  const [lastMotionTime, setLastMotionTime] = useState<Date | null>(null);
  const [analytics, setAnalytics] = useState<DailyAnalytics | null>(null);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [timeAgoStr, setTimeAgoStr] = useState<string>('No recent motion');
  
  const wsRef = useRef<WebSocket | null>(null);

  const fetchInitialData = async () => {
    try {
      const [eventsRes, devicesRes, heatmapRes, analyticsRes] = await Promise.all([
        fetch(`${API_BASE}/events`),
        fetch(`${API_BASE}/devices`),
        fetch(`${API_BASE}/heatmap`),
        fetch(`${API_BASE}/analytics/daily`)
      ]);
      
      const eventsData = await eventsRes.json();
      setEvents(eventsData);
      if (eventsData.length > 0) {
        setLastMotionTime(new Date(eventsData[0].timestamp));
      }
      
      setDevices(await devicesRes.json());
      setHeatmap(await heatmapRes.json());
      setAnalytics(await analyticsRes.json());
    } catch (e) {
      console.error('Error fetching initial data', e);
    }
  };

  useEffect(() => {
    fetchInitialData();

    // WebSocket connection
    const connectWs = () => {
      const ws = new WebSocket(WS_BASE);
      wsRef.current = ws;

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === 'motion') {
          const newEvent: MotionEvent = {
            id: data.id,
            timestamp: data.timestamp,
            device_ip: data.device_ip
          };
          setEvents(prev => [newEvent, ...prev].slice(0, 100)); // Keep last 100
          setLastMotionTime(new Date(data.timestamp));
          
          // Update heatmap locally for immediate feedback
          const hour = new Date(data.timestamp).getHours().toString();
          setHeatmap(prev => ({
            ...prev,
            [hour]: (prev[hour] || 0) + 1
          }));
        } else if (data.type === 'heartbeat') {
          setDevices(prev => {
            const exists = prev.find(d => d.device_ip === data.device_ip);
            if (exists) {
              return prev.map(d => d.device_ip === data.device_ip ? { ...d, last_seen: data.last_seen, status: data.status } : d);
            } else {
              // Add new device
              return [...prev, { id: Math.random(), device_ip: data.device_ip, last_seen: data.last_seen, status: data.status }];
            }
          });
        }
      };

      ws.onclose = () => {
        console.log('WS disconnected, retrying...');
        setTimeout(connectWs, 3000);
      };
    };

    connectWs();

    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  // Timer for "Motion detected X sec ago"
  useEffect(() => {
    const timer = setInterval(() => {
      if (lastMotionTime) {
        const distance = formatDistanceToNow(lastMotionTime, { addSuffix: true });
        // Make it sound more active if very recent
        const diffMs = new Date().getTime() - lastMotionTime.getTime();
        if (diffMs < 5000) {
          setTimeAgoStr('Motion detected just now!');
        } else {
          setTimeAgoStr(`Motion detected ${distance}`);
        }
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [lastMotionTime]);

  const isRecentMotion = lastMotionTime && (new Date().getTime() - lastMotionTime.getTime() < 10000);

  // Format heatmap for Recharts
  const chartData = Object.keys(heatmap).sort((a,b) => parseInt(a)-parseInt(b)).map(hour => ({
    hour: `${hour.padStart(2, '0')}:00`,
    count: heatmap[hour],
  }));

  const evaluateAnalytics = async () => {
    if (!analytics) return;
    setIsEvaluating(true);
    try {
      const res = await fetch(`${API_BASE}/analytics/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          total_desk_time_min: analytics.total_desk_time_min,
          focus_blocks: analytics.focus_blocks,
          interruptions: analytics.interruptions,
          avg_break_min: analytics.avg_break_min
        })
      });
      const data = await res.json();
      setAnalytics(prev => prev ? { ...prev, ai_summary: data.ai_summary } : null);
    } catch (e) {
      console.error('AI evaluation failed', e);
    } finally {
      setIsEvaluating(false);
    }
  };

  return (
    <div className="app-container">
      <header className="header">
        <h1><span className="text-gradient">Desk</span>Sense</h1>
        
        <div className={`live-status ${isRecentMotion ? 'active' : 'inactive'}`}>
          <div className="live-indicator"></div>
          {timeAgoStr}
        </div>
      </header>

      {analytics && (
        <div className="glass-panel panel insights-panel" style={{ marginBottom: '2rem', animationDelay: '0s' }}>
          <div className="panel-header" style={{ display: 'flex', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <Brain size={24} style={{ color: '#00ffaa' }} />
              Behavioral Insights
            </div>
            <button 
              onClick={evaluateAnalytics} 
              disabled={isEvaluating}
              style={{
                background: 'rgba(0, 255, 170, 0.1)',
                color: '#00ffaa',
                border: '1px solid rgba(0, 255, 170, 0.2)',
                padding: '0.5rem 1rem',
                borderRadius: '8px',
                cursor: isEvaluating ? 'wait' : 'pointer',
                fontWeight: 600,
                opacity: isEvaluating ? 0.7 : 1,
                display: 'flex',
                alignItems: 'center',
                gap: '0.5rem'
              }}
            >
              {isEvaluating ? 'Evaluating...' : 'Ask Gemini AI'}
            </button>
          </div>
          <div className="insights-content" style={{ fontSize: '1.1rem', lineHeight: '1.6', color: '#e6edf3' }}>
            <p style={{ fontStyle: 'italic', borderLeft: '3px solid #00ffaa', paddingLeft: '1rem', margin: '0.5rem 0' }}>
              "{analytics.ai_summary}"
            </p>
            <div className="metrics-row" style={{ display: 'flex', gap: '3rem', marginTop: '1.5rem', flexWrap: 'wrap', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '1.5rem' }}>
              <div className="metric">
                <div style={{ color: '#8b949e', fontSize: '0.9rem', textTransform: 'uppercase', letterSpacing: '1px' }}>Total Desk Time</div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{analytics.total_desk_time_min} <span style={{fontSize: '1rem', color: '#8b949e'}}>min</span></div>
              </div>
              <div className="metric">
                <div style={{ color: '#8b949e', fontSize: '0.9rem', textTransform: 'uppercase', letterSpacing: '1px' }}>Interruptions</div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{analytics.interruptions}</div>
              </div>
              <div className="metric">
                <div style={{ color: '#8b949e', fontSize: '0.9rem', textTransform: 'uppercase', letterSpacing: '1px' }}>Avg Break Length</div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{analytics.avg_break_min} <span style={{fontSize: '1rem', color: '#8b949e'}}>min</span></div>
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="dashboard-grid">
        {/* Timeline Panel */}
        <div className="glass-panel panel">
          <div className="panel-header">
            <Clock size={24} />
            Recent Activity
          </div>
          
          {events.length === 0 ? (
            <div className="empty-state">No recent activity detected</div>
          ) : (
            <div className="timeline">
              {events.map(ev => (
                <div key={ev.id} className="timeline-item">
                  <span className="timeline-time">
                    {format(new Date(ev.timestamp), 'HH:mm:ss')}
                  </span>
                  <span className="timeline-text">Motion detected from {ev.device_ip}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Devices Panel */}
        <div className="glass-panel panel">
          <div className="panel-header">
            <Server size={24} />
            Sensor Network
          </div>
          
          <div className="device-list">
            {devices.length === 0 ? (
              <div className="empty-state">No sensors discovered yet</div>
            ) : (
              devices.map(device => (
                <div key={device.device_ip} className="device-card">
                  <div className="device-info">
                    <span className="device-ip">{device.device_ip}</span>
                    <span className="device-seen">
                      Last heartbeat: {device.last_seen ? formatDistanceToNow(new Date(device.last_seen), { addSuffix: true }) : 'Never'}
                    </span>
                  </div>
                  <div className={`device-status status-${device.status}`}>
                    <div className="status-dot"></div>
                    {device.status}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Heatmap Panel */}
        <div className="glass-panel panel">
          <div className="panel-header">
            <BarChart3 size={24} />
            Activity Heatmap
          </div>
          
          <div className="heatmap-container">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis 
                  dataKey="hour" 
                  stroke="#8b949e" 
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                  dy={10}
                />
                <YAxis 
                  stroke="#8b949e" 
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                  dx={-10}
                />
                <Tooltip 
                  cursor={{fill: 'rgba(255,255,255,0.05)'}}
                  contentStyle={{ backgroundColor: '#161b22', border: '1px solid #30363d', borderRadius: '8px' }}
                />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {chartData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.count > 0 ? '#00ffaa' : '#21262d'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
