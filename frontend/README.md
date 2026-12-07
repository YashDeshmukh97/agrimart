# MandiMitra Frontend

Responsive React + TypeScript + Vite web application for **MandiMitra** (AI-powered Agricultural Market Access Platform), designed for browser/PWA use and future Android APK packaging via Capacitor.

## Tech Stack

- **React 18** + **TypeScript**
- **Vite**
- **Tailwind CSS** (Forest Green `#174D35`, Leaf Green `#4F9D69`, Off White `#F8F9F4`, Harvest Gold `#E5B94B`)
- **React Router** (`react-router-dom`)
- **Lucide React**
- **Recharts**

## Prerequisites

- **Node.js** 18+ (tested with `v24.21.0`)
- **npm** 9+ (tested with `11.19.0`)

## Setup & Development

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Copy environment template (used for API integration starting Phase 2):
   ```bash
   cp .env.example .env
   ```
3. Install dependencies:
   ```bash
   npm install
   ```
4. Start the development server:
   ```bash
   npm run dev
   ```
5. Typecheck and build for production:
   ```bash
   npm run typecheck
   npm run build
   ```

## Phase 1 Status

- **Implemented:** Design system, multilingual UI (`English`, `हिन्दी`, `मराठी`), Landing Page, reusable UI & layout components, all Public / Farmer / Buyer / Admin route shells, and Recharts visualizations with clearly marked `DEMO DATA`.
- **Pending Future Phases:** Backend FastAPI + PostgreSQL integration (Phases 2–8), Gemini Kisan Sahayak integration (Phase 9), Leaflet map views & Capacitor Android APK packaging (Phase 11).
