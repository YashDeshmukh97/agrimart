# Agrimart Frontend

Responsive React 18 + TypeScript + Vite web application for **Agrimart** (AI-powered Agricultural Market Access Platform).

## Tech Stack

- **React 18** + **TypeScript**
- **Vite 6**
- **Tailwind CSS** (Forest Green `#174D35`, Leaf Green `#4F9D69`, Off White `#F8F9F4`, Harvest Gold `#E5B94B`)
- **React Router** (`react-router-dom`)
- **Lucide React**
- **Recharts**

## Prerequisites

- **Node.js** 18+ (tested with `v24.21.0`)
- **npm** 9+ (tested with `11.19.0`)

## Setup & Development

1. Navigate to the frontend directory:
   ```powershell
   cd frontend
   ```
2. Copy the environment template (PowerShell):
   ```powershell
   Copy-Item .env.example .env
   ```
   *(Local `npm run dev` defaults `VITE_API_BASE_URL` to `http://localhost:8000/api/v1`. In Docker Compose, the frontend is built with `VITE_API_BASE_URL=/api/v1` and served by Nginx on port `8080`.)*
3. Install dependencies:
   ```powershell
   npm install
   ```
4. Start the development server:
   ```powershell
   npm run dev
   ```
5. Typecheck and build for production:
   ```powershell
   npm run typecheck
   npm run build
   ```

## Current Status

- **Implemented:** Full multi-role UI (`Farmer`, `Buyer`, `Transporter`, `Admin`), multilingual localization (`English`, `हिन्दी`, `मराठी`), crop management with local illustrative SVG previews (`Illustrative Demo Image` attribution), Marketplace, Bidding & Order conversion, Razorpay test-mode checkout, Logistics & Delivery tracking, Mandi Intelligence, Buyer Demand Discovery, Group Selling, and Kisan Sahayak (deterministic database-grounded fallback + optional Gemini integration).
- **Not Yet Implemented:** Capacitor Android APK packaging (planned future phase).
