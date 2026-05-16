# DeskSense

An end-to-end activity tracking dashboard using an ESP32, FastAPI, PostgreSQL, and React.

![DeskSense AI Overview](assets/ai-overview.png)
*The DeskSense dashboard providing real-time AI-driven behavioral insights based on desk presence.*

![Activity Heatmap](assets/activity-heatmap.png)
*Activity heatmap showing the distribution of desk activity across the day.*

## Project Structure

- `backend/`: FastAPI Python application and Database definitions.
- `frontend/`: React + Vite single page application with modern dark mode dashboard and WebSockets.
- `embedded/`: ESP32 Arduino sketches (C++) to send HTTP POST motion events to the backend.
- `docker-compose.yml`: For spinning up the PostgreSQL database.

## Prerequisites

- Python 3.10+
- Node.js 18+
- Docker and Docker Compose (if running Postgres locally)

## Hardware Setup

![Physical Connection](assets/connection-physical.png)

*Physical wiring of the ESP32 and PIR motion sensor.*

### Connection Diagram
![Connection diagram](assets/connection-diagram.png)


## Running the Project Locally

The entire stack (Database, API, and Frontend Dashboard) is containerized and can be started with a single command.

### Start the Stack
Navigate to the root directory (`scratch/Activity tracker`) and run:
```bash
docker-compose up -d --build
```

This will:
1. Start the PostgreSQL instance.
2. Build and start the FastAPI backend (on port 8000).
3. Build and start the React+Vite frontend (on port 5173).

You can access the dashboard at `http://localhost:5173`.
The backend API is accessible at `http://localhost:8000`.

To view logs:
```bash
docker-compose logs -f
```

To stop the stack:
```bash
docker-compose down
```

## Simulating Data

If you don't have the ESP32 setup yet, you can simulate motion and heartbeat events:

**Simulate Motion:**
```bash
curl -X POST http://localhost:8000/motion
```

**Simulate Heartbeat:**
```bash
curl -X POST http://localhost:8000/heartbeat
```

You'll see the dashboard instantly react to these events using WebSockets, and update the heatmap accordingly.
