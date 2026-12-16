# Agrimart — API Documentation & Endpoint Contracts

**Base URL:** `/api/v1`  
**Protocol:** REST over HTTPS (JSON)  
**Authentication:** Bearer JWT (`Authorization: Bearer <access_token>`)  
**Version:** 1.1 *(Product renamed to Agrimart; API prefixes & internal JWT issuer/audience `mandimitra-*` preserved)*

---

## 1. API Conventions

### 1.1 Standard Paginated Response
```json
{
  "items": [],
  "total": 42,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```

### 1.2 Standard Error Response
```json
{
  "detail": "Only farmers can create crop listings.",
  "code": "FORBIDDEN_ROLE",
  "errors": null
}
```
Validation errors (`422 Unprocessable Entity`) return field-level details in `errors`.

### 1.3 Role Legend
- `Public`: No JWT required.
- `Any Auth`: Authenticated `farmer`, `buyer`, or `admin`.
- `Farmer`: `role == 'farmer'`.
- `Buyer`: `role == 'buyer'`.
- `Admin`: `role == 'admin'`.

---

## 2. Endpoint Contracts by Module

### 2.1 System Health
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Returns API & PostgreSQL connectivity status (`{ "status": "ok", "database": "connected" }`). |

---

### 2.2 Authentication (`/auth`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Public | Register as `farmer` or `buyer` (rejects `admin` self-registration). Returns user + access/refresh tokens. |
| `POST` | `/auth/login` | Public | Authenticate via `identifier` (phone or email) + `password`. Returns JWT tokens + user profile. |
| `POST` | `/auth/refresh` | Public | Exchange valid refresh token for a new access token. |
| `GET` | `/auth/me` | Any Auth | Return current authenticated user and role-specific profile. |

**`POST /auth/register` Request:**
```json
{
  "full_name": "Ramesh Patil",
  "phone": "9876543210",
  "email": "ramesh@example.com",
  "password": "StrongPassword@123",
  "role": "farmer",
  "preferred_language": "mr",
  "state": "Maharashtra",
  "district": "Nashik",
  "village_or_city": "Niphad"
}
```
**`201 Created` Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": "b62d...",
    "full_name": "Ramesh Patil",
    "phone": "9876543210",
    "role": "farmer",
    "preferred_language": "mr",
    "verification_status": "pending"
  }
}
```

---

### 2.3 User Profile (`/profile`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/profile` | Any Auth | Get full profile + `farmer_profile` or `buyer_profile`. |
| `PUT` | `/profile` | Any Auth | Update name, language (`en`/`hi`/`mr`), state, district, village, coordinates. |
| `PUT` | `/profile/farmer` | Farmer | Update farm size, primary crops, FPO name, UPI ID, KYC ref. |
| `PUT` | `/profile/buyer` | Buyer | Update business name, type, GST number, mandi license, preferred categories. |
| `PUT` | `/profile/password` | Any Auth | Change password after verifying `current_password`. |

---

### 2.4 Crop Management (`/crops`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/crops/dashboard/summary` | Farmer | Real-time PostgreSQL KPIs (`total_listings`, `active_listings`, `draft_listings`, `archived_or_sold_listings`, `estimated_active_value`, open bids, pool memberships, orders) and active-only `category_breakdown`. |
| `GET` | `/crops/my` | Farmer | List authenticated farmer's own crop listings with search & status filters. |
| `POST` | `/crops` | Farmer | Create a new crop listing (`draft` or `active`). |
| `GET` | `/crops/{crop_id}` | Any Auth | Get single crop listing details (owner or public active view). |
| `PUT` | `/crops/{crop_id}` | Farmer (Owner) | Update crop listing details (locked with `409 CROP_LOCKED` if `in_pool`, `reserved`, `sold`, or `archived`). |
| `PATCH` | `/crops/{crop_id}/status` | Farmer (Owner) | Transition status (`draft` <-> `active`, `archived`, manual `archived` -> `draft` only when unreferenced and `quantity > 0`). |
| `DELETE` | `/crops/{crop_id}` | Farmer (Owner) | Soft-archive (`archive_reason = 'historical_records'`) or hard-delete unreferenced listing (rejected with `409` if active bids/orders/pool commitments exist). |

**`POST /crops` Request:**
```json
{
  "crop_name": "Onion",
  "category": "Vegetables",
  "variety": "Red Nashik",
  "quantity": 25.0,
  "unit": "quintal",
  "min_price_per_unit": 2150.00,
  "quality_grade": "A",
  "harvest_date": "2026-12-01",
  "available_until": "2026-12-20",
  "description": "Well-cured Rabi onion packed in 50kg mesh bags.",
  "state": "Maharashtra",
  "district": "Nashik",
  "latitude": 20.0975,
  "longitude": 74.1065,
  "status": "active"
}
```

---

### 2.5 Agricultural Marketplace (`/marketplace`) & Buyer Dashboard (`/buyer`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/buyer/dashboard/summary` | Buyer | Personalized buyer welcome data, SQL-aggregated market KPIs (`available_crop_listings`, `available_crop_categories`, `active_farmers`, `available_crop_quantity`), category breakdown, and recent eligible crops. |
| `GET` | `/buyer/dashboard/recent-crops` | Buyer | Latest eligible active crop listings (`limit` 1..20). |
| `GET` | `/marketplace/crops` | Any Auth | Search, filter (`search`, `category`, `min_price`, `max_price`, `min_quantity`, `max_quantity`, `location`, `harvest_from`, `harvest_to`), sort (`newest`, `oldest`, `price_asc`, `price_desc`, `quantity_desc`, `quantity_asc`), and paginate active listings (`quantity > 0`). |
| `GET` | `/marketplace/categories` | Any Auth | SQL-aggregated category counts, total quantities, and price ranges across eligible active listings. |
| `GET` | `/marketplace/crops/{crop_id}` | Any Auth | Detailed active crop view with strictly non-PII public farmer summary and optional nearest mandi price benchmark (`403` on private `draft`/`archived`, `409` on `sold`/`expired`/`reserved`/`in_pool` or depleted, `404` if not found). |

> **Phase 6 Concurrency Note:** Any future service creating `bids`, `orders`, or `group_pool_members` linked to a `CropListing` MUST invoke `crop_service.lock_crop_for_transaction(db, crop_id)` (`SELECT ... FOR UPDATE` on `crop_listings`) first inside the database transaction before checking status/quantity or inserting child rows.

---

### 2.6 Group Selling (`/pools`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/pools` | Any Auth | List group pools (filter by `status`, `crop_name`, `state`, `district`, `mine=true`). |
| `POST` | `/pools` | Farmer | Create a new collective selling pool (creator auto-joins or commits initial share). |
| `GET` | `/pools/{pool_id}` | Any Auth | View pool details, progress %, member share breakdown, and active bids. |
| `POST` | `/pools/{pool_id}/join` | Farmer | Join an `open` pool with `contributed_quantity` (and optional `crop_listing_id`). Recalculates `current_quantity` and `share_percentage`. |
| `POST` | `/pools/{pool_id}/leave` | Farmer (Member) | Withdraw from an `open` pool before locking. |
| `POST` | `/pools/{pool_id}/lock` | Farmer (Creator) | Lock an `open` pool to transition it to `bidding` for bulk buyer offers. |

---

### 2.7 Bidding & Negotiation (`/bids`, `/farmer/bids`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/bids` | Buyer | Place a bid on an active non-depleted `CropListing` (`listing_id`, `offered_price_per_unit`, `quantity_requested`, `message`). Creates initial `offer` `BidNegotiation` and notifies farmer. Acquires `lock_crop_for_transaction` first. |
| `GET` | `/bids/my` | Buyer | List buyer's own bids (`status`, `search`, `page`, `page_size`) with public crop, farmer, and buyer summaries. |
| `GET` | `/bids/{bid_id}` | Buyer (Owner) | Full bid detail + chronological immutable `negotiation_history`. |
| `GET` | `/bids/{bid_id}/history` | Participant / Admin | Immutable chronological negotiation events (`offer`, `counter`, `accept`, `reject`, `withdraw`). |
| `POST` | `/bids/{bid_id}/withdraw` | Buyer (Owner) | Withdraw active `pending`/`countered` bid under `crop_listings -> bids` lock order. |
| `POST` | `/bids/{bid_id}/counteroffers` | Buyer (Owner) | Submit revised buyer offer in response to active farmer counteroffer. |
| `POST` | `/bids/{bid_id}/counteroffers/{negotiation_id}/accept` | Buyer (Owner) | Accept active farmer counteroffer (verifies `negotiation_id` matches latest turn; records accepted agreement convertible via `POST /orders/from-bid/{bid_id}`). |
| `POST` | `/bids/{bid_id}/counteroffers/{negotiation_id}/reject` | Buyer (Owner) | Reject active farmer counteroffer and terminate negotiation. |
| `GET` | `/farmer/bids` | Farmer | List incoming bids across farmer's own crop listings (`status`, `search`, `page`, `page_size`). |
| `GET` | `/farmer/bids/{bid_id}` | Farmer (Owner) | Inspect incoming bid detail, public non-PII buyer profile, and chronological negotiation history. |
| `POST` | `/farmer/bids/{bid_id}/accept` | Farmer (Owner) | Atomically accept buyer's offer/revised offer (`crop_listings -> bids` lock order; records accepted agreement convertible via `POST /orders/from-bid/{bid_id}` without deducting stock). |
| `POST` | `/farmer/bids/{bid_id}/reject` | Farmer (Owner) | Reject active bid and notify buyer. |
| `POST` | `/farmer/bids/{bid_id}/counteroffers` | Farmer (Owner) | Counter active buyer offer and append immutable negotiation event. |

---

### 2.8 Order Management (`/orders`, `/farmer/orders`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/orders/from-bid/{bid_id}` | Buyer (Owner) | Convert an `accepted` bid into a persisted `Order` (`MM-YYYY-NNNNNN`) under canonical `crop_listings -> bids -> orders` row locking. Atomically deducts stock (marking `crop_listings.status = 'sold'` when remaining hits 0), writes initial `OrderHistory`, notifies farmer, and returns `200 OK` idempotently if already converted. |
| `GET` | `/orders/my` | Buyer | List buyer's own orders (`status`, `search`, `page`, `page_size`) with immutable commercial snapshots and public non-PII farmer summaries. |
| `GET` | `/orders/{order_id}` | Buyer (Owner) | Full buyer order detail, public farmer summary, and chronological `history` (`OrderHistory`). |
| `GET` | `/orders/{order_id}/history` | Participant / Admin | Append-only chronological audit trail (`placed -> confirmed -> processing -> ready_for_pickup -> dispatched -> delivered -> completed` or `cancelled`). |
| `POST` | `/orders/{order_id}/cancel` | Buyer / Farmer (Owner) | Cancel an order only while in `placed`, `confirmed`, or `processing` (`409` from `ready_for_pickup` onward). Atomically restores crop stock once (`inventory_restored = true`) without bypassing `archive_reason` locks. |
| `POST` | `/orders/{order_id}/confirm-receipt` | Buyer (Owner) | Buyer confirms physical receipt (`delivered -> completed`), setting `completed_at`, writing `OrderHistory`, and notifying farmer. |
| `GET` | `/farmer/orders` | Farmer | List incoming orders on the farmer's crop listings (`status`, `search`, `page`, `page_size`) with public non-PII buyer summaries. |
| `GET` | `/farmer/orders/{order_id}` | Farmer (Owner) | Full incoming order detail and audit timeline for farmer. |
| `POST` | `/farmer/orders/{order_id}/confirm` | Farmer (Owner) | Confirm placed order (`placed -> confirmed`), setting `confirmed_at`, writing `OrderHistory`, and notifying buyer. |
| `POST` | `/farmer/orders/{order_id}/status` | Farmer (Owner) | Advance fulfilment strictly one sequential step at a time (`confirmed -> processing -> ready_for_pickup -> dispatched -> delivered`), writing `OrderHistory` and notifying buyer. |

---

### 2.8b Payment Gateway & Settlement (`/payments`, `/farmer/payments`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/payments/config` | Public / Any Auth | Return non-secret gateway mode (`test`/`live`), currency (`INR`), and credential readiness flags. |
| `POST` | `/payments/orders/{order_id}/initiate` | Buyer (Owner) | Create Razorpay order using server-calculated `Order.total_amount` (`amount_paise`). Rejects unconfigured keys (`503`), cancelled/completed/paid orders (`409`), and reuses active unpaid attempts safely. |
| `POST` | `/payments/verify` | Buyer (Owner) | Verify HMAC-SHA256 Checkout signature and fetch authoritative gateway status (`captured` required; `authorized` stays unpaid). Flags duplicate/post-cancel captures for reconciliation without re-activating orders. |
| `POST` | `/payments/failure` | Buyer (Owner) | Record checkout failure or dismissal safely on active unpaid attempt for retry visibility. |
| `GET` | `/payments/my` | Buyer | List buyer's paginated payment attempts and captured receipts (`order_id`, `status`). |
| `GET` | `/payments/{payment_id}` | Buyer / Farmer / Admin | Sanitized payment detail and refund list (zero raw card/UPI credentials). |
| `POST` | `/payments/{payment_id}/refunds` | Buyer / Farmer / Admin | Initiate full or partial refund through Razorpay API under row locks (`REFUND_EXCEEDS_CAPTURED_AMOUNT` enforced). |
| `GET` | `/payments/{payment_id}/refunds` | Buyer / Farmer / Admin | List refund attempts and gateway statuses for a payment. |
| `GET` | `/farmer/payments` | Farmer | Read-only visibility of buyer payments and refunds for the farmer's orders (`order_id`, `status`). |
| `POST` | `/payments/webhooks/{provider}` | Razorpay (Signed) | Verify `X-Razorpay-Signature` over exact raw request body, deduplicate via `payment_webhook_events (provider, event_id)`, and process `payment.authorized`, `payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`. |

---

### 2.8c Logistics & Delivery Management (`/buyer/addresses`, `/deliveries`, `/farmer/deliveries`, `/transporter/*`, `/admin/deliveries`, `/admin/transporters`)

**Buyer Saved Addresses & Order Delivery Requests (`/buyer/addresses`, `/orders/{id}/delivery`, `/deliveries`):**
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/buyer/addresses` | Buyer | List saved delivery destinations for the authenticated buyer. |
| `POST` | `/buyer/addresses` | Buyer | Create a saved delivery address (6-digit PIN code + 10-digit Indian phone validation). |
| `PATCH` | `/buyer/addresses/{address_id}` | Buyer (Owner) | Update address fields or toggle default destination. |
| `DELETE` | `/buyer/addresses/{address_id}` | Buyer (Owner) | Delete a saved address without affecting existing immutable delivery snapshots. |
| `POST` | `/orders/{order_id}/delivery` | Buyer (Owner) | Create `buyer_pickup` (`requested`) or `transporter_delivery` (`awaiting_transporter`) with immutable pickup & delivery snapshots; enforces one active attempt per order (`409`). |
| `GET` | `/deliveries/my` | Buyer | List authenticated buyer's deliveries (`status`, `delivery_method`, `search`, paginated). |
| `GET` | `/deliveries/{delivery_id}` | Buyer / Farmer / Assigned Transporter / Admin | Role-scoped delivery detail, snapshots, timeline, and proofs (strict non-exposure of commercial/bid/payment amounts to transporters). |
| `GET` | `/deliveries/{delivery_id}/history` | Buyer / Farmer / Assigned Transporter / Admin | Append-only chronological event trail. |
| `PATCH` | `/deliveries/{delivery_id}/schedule` | Buyer / Farmer / Transporter / Admin | Adjust pickup or expected delivery windows on active deliveries (validates non-past window & `delivery >= pickup`). |
| `POST` | `/deliveries/{delivery_id}/confirm-receipt` | Buyer (Owner) | Confirm physical receipt (`delivered` / `picked_up -> completed`), record proof, and advance linked `Order.status` to `completed`. |
| `POST` | `/deliveries/{delivery_id}/cancel` | Buyer (Owner) / Admin | Cancel pre-pickup delivery cleanly without mutating crop inventory. |

**Farmer Logistics Fulfillment (`/farmer/deliveries`):**
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/farmer/deliveries` | Farmer | List deliveries on the farmer's crop orders. |
| `GET` | `/farmer/deliveries/{delivery_id}` | Farmer (Owner) | Farmer delivery detail view. |
| `POST` | `/farmer/deliveries/{delivery_id}/ready` | Farmer (Owner) | Mark produce graded & ready for pickup (`ready_for_pickup`). |
| `POST` | `/farmer/deliveries/{delivery_id}/handover` | Farmer (Owner) | Record farmer handover confirmation (`pickup_handover` / `farmer_handover`) with idempotent `DeliveryProof`. |

**Transporter Workspace (`/transporter`):**
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `PATCH` | `/transporter/availability` | Transporter | Update availability (`available`, `busy`, `offline`). |
| `GET` | `/transporter/deliveries` | Transporter | List strictly deliveries assigned to the authenticated transporter (`status`, `search`, paginated). |
| `GET` | `/transporter/deliveries/{delivery_id}` | Transporter (Assigned Only) | Inspect assigned delivery (unrelated deliveries return `403`, commercial payment/bid fields withheld). |
| `POST` | `/transporter/deliveries/{delivery_id}/acknowledge` | Transporter (Assigned) | Acknowledge assignment (`assigned -> pickup_scheduled`). |
| `POST` | `/transporter/deliveries/{delivery_id}/pickup` | Transporter (Assigned) | Confirm farm pickup (`picked_up`) with `transporter_pickup` proof. |
| `POST` | `/transporter/deliveries/{delivery_id}/in-transit` | Transporter (Assigned) | Mark shipment in transit (`in_transit`) and sync linked order (`dispatched`). |
| `POST` | `/transporter/deliveries/{delivery_id}/attempt` | Transporter (Assigned) | Record a failed attempt (`delivery_attempted`) or permanent failure (`failed`, releasing active attempt slot for retry). |
| `POST` | `/transporter/deliveries/{delivery_id}/proof` | Transporter (Assigned) | Submit `delivery_proof` and transition delivery to `delivered`. |

**Admin Dispatch & Transporter Management (`/admin/logistics/summary`, `/admin/deliveries`, `/admin/transporters`):**
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/admin/logistics/summary` | Admin | Real SQL KPI counts (`total_deliveries`, `awaiting_transporter`, `in_progress`, `delivered_today`, `completed_deliveries`, `active_transporters`, etc.). |
| `GET` | `/admin/deliveries` | Admin | List platform deliveries (`status`, `delivery_method`, `search`, paginated). |
| `GET` | `/admin/deliveries/{delivery_id}` | Admin | Full oversight detail view. |
| `POST` | `/admin/deliveries/{delivery_id}/assign` | Admin | Assign verified active transporter with pickup schedule overlap checks (`409` on conflict/suspended/inactive). |
| `POST` | `/admin/deliveries/{delivery_id}/reassign` | Admin | Reassign pre-pickup delivery to another active transporter with audit event. |
| `GET` | `/admin/transporters` | Admin | List transporters (`account_status`, `region` filters). |
| `POST` | `/admin/transporters` | Admin | Onboard transporter account + fleet profile (`pending_verification` or `active`, creating `AdminAuditLog`). |
| `PATCH` | `/admin/transporters/{transporter_id}/status` | Admin | Activate, deactivate, or suspend transporter with `AdminAuditLog`. |

---

### 2.9 Mandi Price Intelligence (`/mandis`, `/mandi-prices`, `/price-alerts`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/mandis` | Public / Any Auth | List mandis with coordinates (`state`, `district` filters) for Leaflet map markers. |
| `GET` | `/mandi-prices` | Public / Any Auth | Query mandi prices by `crop_name`, `mandi_id`, `state`, `district`, `from_date`, `to_date`. Includes `is_demo` flag. |
| `GET` | `/mandi-prices/trends` | Public / Any Auth | Aggregated time-series (`date`, `min_price`, `modal_price`, `max_price`, `is_demo`) formatted for Recharts. |
| `GET` | `/mandi-prices/compare` | Public / Any Auth | Latest modal price comparison across multiple mandis for a given `crop_name`. |
| `GET` | `/price-alerts` | Any Auth | List user's active price alerts. |
| `POST` | `/price-alerts` | Any Auth | Create a price alert (`crop_name`, `mandi_id`, `target_price`, `condition`). |
| `DELETE` | `/price-alerts/{id}` | Owner | Delete a price alert. |

---

### 2.10 Kisan Sahayak AI Chatbot (`/ai`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/ai/sessions` | Any Auth | List user's past Kisan Sahayak chat sessions. |
| `GET` | `/ai/sessions/{session_id}` | Owner | Load messages in a chat session with `data_sources` and `contains_demo_data`. |
| `POST` | `/ai/chat` | Any Auth | Send a message in `en`, `hi`, or `mr`. Executes Gemini 4 Hydrogen + backend DB grounding tools and returns grounded reply. |
| `DELETE` | `/ai/sessions/{session_id}` | Owner | Delete a chat session. |

**`POST /ai/chat` Request:**
```json
{
  "session_id": null,
  "message": "नाशिक मंडी में प्याज का ताज़ा भाव क्या है और क्या खरीदार उपलब्ध हैं?",
  "language": "hi"
}
```
**`200 OK` Response:**
```json
{
  "session_id": "9f1a...",
  "message_id": "3c8e...",
  "reply": "नाशिक (लासलगांव APMC) में 04 दिसंबर 2026 को प्याज (Red Nashik) का मोडल भाव ₹2,250 प्रति क्विंटल है (न्यूनतम ₹1,950 – अधिकतम ₹2,480)। वर्तमान में 3 सक्रिय खरीदार सब्जियों की श्रेणी में खरीदारी कर रहे हैं। नोट: दर्शाए गए मंडी आंकड़े DEMO DATA पर आधारित हैं।",
  "language": "hi",
  "tool_calls_used": ["query_mandi_prices", "query_buyer_demand"],
  "data_sources": [
    { "type": "mandi_price", "label": "Lasalgaon APMC - Onion (2026-12-04)", "is_demo": true },
    { "type": "buyer_demand", "label": "3 active vegetable buyers", "is_demo": true }
  ],
  "contains_demo_data": true
}
```

---

### 2.11 Notifications (`/notifications`)
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/notifications` | Any Auth | List user notifications + `unread_count`. |
| `PATCH` | `/notifications/{id}/read` | Owner | Mark single notification as read. |
| `POST` | `/notifications/read-all` | Any Auth | Mark all notifications for current user as read. |

---

### 2.12 Admin Control Center (`/admin`, Implemented in Phase 10)
All endpoints below enforce `require_roles("admin")`, append sanitized events to `admin_audit_logs` on mutations/exports, and return `Cache-Control: no-store`.

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/admin` | Admin | Control center module readiness metadata. |
| `GET` | `/admin/dashboard` | Admin | SQL-aggregated KPIs across users, crops, bids, orders, payments, refunds, and deliveries (includes explicit `financial_scope_note`). |
| `GET` | `/admin/analytics` | Admin | Time-series and breakdown analytics (`days` 1–365). |
| `GET` | `/admin/users` | Admin | Search & filter platform accounts (`search`, `role`, `is_active`, `from_date`, `to_date`). |
| `GET` | `/admin/users/{user_id}` | Admin | User summary, role profile metadata, activity counts, and recent audit logs (no secrets/hashes). |
| `PATCH` | `/admin/users/{user_id}/status` | Admin | Audited account `activate` / `deactivate` / `suspend` / `reactivate` with self-lockout and last-admin protection + session revocation. |
| `GET` | `/admin/farmers` | Admin | Paginated farmer queue with farm size/FPO/crops and listing/order counts. |
| `POST` | `/admin/farmers/{farmer_id}/verify` | Admin | Verify farmer profile (audited + farmer notification). |
| `POST` | `/admin/farmers/{farmer_id}/reject` | Admin | Reject farmer verification with required reason (audited + notification). |
| `POST` | `/admin/farmers/{farmer_id}/suspend` | Admin | Suspend farmer account + revoke refresh tokens (audited + notification). |
| `POST` | `/admin/farmers/{farmer_id}/reactivate` | Admin | Reactivate suspended farmer account (audited). |
| `GET` | `/admin/buyers` | Admin | List buyers with business profile metadata and bid/order counts. |
| `GET` | `/admin/buyers/{buyer_id}` | Admin | Inspect buyer org details and recent non-secret bids/orders. |
| `GET` | `/admin/crops` | Admin | Search & filter crop listings by category, location, status, and `moderation_status`. |
| `GET` | `/admin/crops/{crop_id}` | Admin | Detailed crop moderation state and history. |
| `POST` | `/admin/crops/{crop_id}/moderate` | Admin | Audited moderation (`flag`, `under_review`, `clear`, `archive`, `restore`) honoring active bid/pool locks and depleted quantity protections. |
| `GET` | `/admin/orders` | Admin | Platform orders overview with payment & delivery cross-references. |
| `GET` | `/admin/orders/{order_id}` | Admin | Read-only order detail + chronological history. |
| `GET` | `/admin/bids` | Admin | Platform bid monitoring list. |
| `GET` | `/admin/bids/{bid_id}` | Admin | Bid summary and immutable negotiation timeline. |
| `GET` | `/admin/payments` | Admin | Monitor payments, refund counts, and reconciliation status. |
| `GET` | `/admin/payments/reconciliation` | Admin | Dedicated reconciliation-required payments queue. |
| `GET` | `/admin/payments/{payment_id}` | Admin | Sanitized payment detail, refunds, and webhook event metadata (secret-free). |
| `POST` | `/admin/payments/{payment_id}/refund` | Admin | Audited refund initiation delegating to Phase 8 `payment_service`. |
| `GET` | `/admin/audit-logs` | Admin | View chronological append-only `admin_audit_logs` (`action`, `target_type`, `outcome`, `search`, dates). |
| `GET` | `/admin/reports/{report_type}` | Admin | Paginated SQL operational reports (`users`, `farmers`, `crops`, `orders`, `bids`, `payments`, `refunds`, `deliveries`). |
| `GET` | `/admin/reports/{report_type}/export` | Admin | Audited, rate-limited, formula-safe CSV export (`text/csv`). |

---

### 2.13 Buyer Demand & Market Discovery (`/demand`, Implemented in Phase D2)
All endpoints below enforce `require_roles("farmer", "admin")` (`401` unauthenticated, `403` for `buyer`/`transporter`), compute aggregations/filtering/pagination strictly in SQL, reuse `marketplace_service._eligible_conditions()` to exclude `flagged`/`under_review`/`archived`/depleted/inactive-farmer listings, and return strictly anonymized buyer signals without PII.

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/demand/insights` | Farmer, Admin | SQL-aggregated demand overview, paginated `crop_demands`, `popular_categories`, `location_distribution`, `trend`, `buyer_preferences`, `recent_activity`, `farmer_matches`, and `available_filters`. |
| `GET` | `/demand/summary` | Farmer, Admin | Concise 30-day PostgreSQL demand snapshot (`overview`, `top_categories`, `farmer_matches`, `has_sufficient_data`) for the Farmer Dashboard. |

**Supported Query Filters on `GET /demand/insights`:**
- `crop_name` (search crop name or variety)
- `category`, `variety`
- `state`, `district` (matches buyer region on open bids / registered profiles and `delivery_state` / `delivery_district` on orders)
- `period_days` (`1..365`, default `30`), `date_from`, `date_to` (`422 INVALID_FILTER_RANGE` if `date_from > date_to` or span `> 366` days)
- `sort_by`: `demand_score` (default), `bids_desc`, `orders_desc`, `price_desc`, `recent`
- `page` (`>= 1`), `page_size` (`1..50`, default `10`)

**Demand Definitions & Lifecycle Rules:**
1. **Actual Demand vs Declared Preferences (Never Conflated):**
   - *Open Bid Intent:* Active unconverted `bids` (`pending`, `countered` with `expires_at IS NULL OR expires_at > now`, or `accepted` without an associated `Order`) on `clear`, `active`, non-depleted listings by active buyers/farmers. `rejected`, `withdrawn`, expired, and order-converted bids (`Order.bid_id IS NOT NULL`) are excluded to prevent double-counting.
   - *Confirmed Order Demand:* Qualifying non-cancelled, non-disputed `orders` (`placed`, `confirmed`, `processing`, `ready_for_pickup`, `dispatched`, `delivered`, `completed`, `pending_confirmation`, `packed`, `in_transit`) by active buyers, excluding orders linked to `flagged`/`under_review`/`archived` listings or inactive sellers.
   - *Registered Buyer Preferences:* Aggregated separately in SQL (`jsonb_array_elements_text` on PostgreSQL / `json_each` on SQLite) from active `buyer_profiles.preferred_categories` without any `LIMIT 50` truncation.
2. **Unit Integrity:** Open bid quantities (`bid_volume_by_unit`) and confirmed order quantities (`order_volume_by_unit`) are kept distinct per measurement unit (`kg`, `quintal`, `ton`) and never merged into one aggregate sum.
3. **Privacy Restrictions:** Responses never expose buyer `full_name`, `phone`, `email`, `business_name`, `gst_number`, `mandi_license_no`, `buyer_id`, or `delivery_address` (`recent_activity` shows only `signal_type`, crop details, district/state, quantity/price, `buyer_business_type`, and timestamp).
4. **Known Limitations:** Demand signals reflect existing platform transactions and buyer profile preferences rather than a standalone buyer RFQ/tender table; `pool_id`-scoped group pool demand was deferred prior to Phase D3.
5. **Verification Baseline (Phase D2):** Verified with `82 passed, 0 failed, 0 skipped` inside Linux Docker (`agrimart-backend:latest` on Python 3.12) against PostgreSQL 16 and Redis 7.4, plus Vite production build and browser E2E verification. *(Note: host Windows `.venv` `psycopg_binary` DLL import was blocked by local Windows Application Control policy, so live PG16/Redis 7.4 execution ran in the sanctioned WSL2 Docker backend environment.)*

---

### 2.14 Group Selling & Collective Procurement (`/pools`, `/admin/pools`, Implemented in Phase D3)

Enables multiple farmers to combine eligible active produce into collective selling pools, attract bulk buyer bids, convert an accepted bid atomically into a collective `Order` + deterministic pro-rata `GroupOrderAllocation` records, capture Test-Mode payments, coordinate multi-origin logistics, and perform audited manual settlement verification.

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/pools` | Public / Auth | Discover `moderation_status='clear'` non-draft pools with SQL filters (`search`, `crop_name`, `category`, `state`, `district`, `status`, `open_for_bids`, `sort_by`, `page`, `page_size`). |
| `POST` | `/pools` | Farmer | Create a selling pool (`draft` or `open`, optionally contributing an owned active listing atomically). |
| `GET` | `/pools/my` | Farmer | Paginated pools created by or joined (`joined`/`confirmed`) by the authenticated farmer. |
| `GET` | `/pools/allocations/my` | Farmer | Paginated pro-rata `GroupOrderAllocation` rows & payout statuses owned by the authenticated farmer. |
| `GET` | `/pools/{pool_id}` | Public / Auth | Role-aware pool detail (draft/moderated restricted to creator/member/admin; hides other farmers' allocations and hides competing buyers' bids from other buyers and non-participants). |
| `POST` | `/pools/{pool_id}/join` | Farmer | Atomically reserve quantity from an owned `active`, `clear` listing matching crop/unit/grade/variety and recompute pool fill & member share %. |
| `POST` | `/pools/{pool_id}/withdraw` | Farmer | Withdraw before lock (`open`/`target_reached`, no active bids), restoring reserved stock back to `CropListing` while retaining immutable `withdrawn` history. |
| `POST` | `/pools/{pool_id}/open` | Creator, Admin | Publish a `draft` pool to `open`. |
| `POST` | `/pools/{pool_id}/lock` | Creator, Admin | Lock pool contributions (`open`/`target_reached` -> `locked`) and confirm active members. |
| `POST` | `/pools/{pool_id}/open-bidding` | Creator, Admin | Confirm contributions and open the pool for collective buyer bids (`bidding`). |
| `POST` | `/pools/{pool_id}/cancel` | Creator, Admin | Cancel an unallocated pool, reject pending buyer bids, and restore member crop stock. |
| `POST` | `/pools/{pool_id}/complete` | Creator, Admin | Mark pool `completed` once all linked non-cancelled orders reach `completed`. |
| `POST` | `/pools/{pool_id}/bids` | Buyer | Place a collective bid on `target_reached`/`locked`/`bidding` clear pools with available capacity. |
| `PATCH` | `/pools/{pool_id}/bids/{bid_id}` | Buyer | Update buyer's own `pending`/`countered` bid price/quantity/message. |
| `POST` | `/pools/{pool_id}/bids/{bid_id}/withdraw` | Buyer | Withdraw buyer's own active bid. |
| `POST` | `/pools/{pool_id}/bids/{bid_id}/accept` | Creator, Admin | Atomically accept bid, create collective `Order` (`farmer_id=NULL, pool_id=pool.id`), compute deterministic largest-remainder `GroupOrderAllocation` shares, and reject competing bids once capacity reaches 0 (idempotent on retries). |
| `GET` | `/admin/pools` | Admin | Inspect all pools including draft & moderated pools. |
| `POST` | `/admin/pools/{pool_id}/moderate` | Admin | Moderate pool (`clear`, `flagged`, `under_review`, `archived_by_admin`) with mandatory audit reason and `AdminAuditLog`. |
| `GET` | `/admin/pools/allocations` | Admin | List collective allocations filterable by `payout_status` (`pending_settlement`, `ready_for_manual_payout`, `settled_manually`, `cancelled`) and `pool_id`. |
| `POST` | `/admin/pools/allocations/{allocation_id}/settle` | Admin | Record verified manual settlement reference (`settlement_reference`) ONLY when buyer payment is captured (`ready_for_manual_payout`), appending `AdminAuditLog`. |

**Accounting, Settlement & Logistics Guarantees:**
1. **Deterministic Pro-Rata Allocation:** `pool_service.compute_pro_rata_allocations` distributes quantities (`0.001` precision) and INR amounts (`0.01` precision) via `Decimal` largest-remainder tie-breaking (`joined_at ASC, id ASC`), guaranteeing exact conservation (`SUM(allocated_quantity) == order.quantity` and `SUM(allocated_amount) == order.total_amount`).
2. **Test-Mode Settlement Integrity:** Capturing buyer payment transitions linked allocations from `pending_settlement` to `ready_for_manual_payout`; automated live disbursements are disabled and `settled_manually` requires explicit administrator settlement verification.
3. **Multi-Origin Logistics Honesty:** Collective orders (`farmer_id=NULL, pool_id IS NOT NULL`) record `pickup_address_snapshot.is_multi_origin = true` with distinct participating `origin_districts` so buyers and transporters see explicit multi-origin coordination requirements.
4. **Canonical Lock Ordering:** Pool mutations strictly acquire PostgreSQL `FOR UPDATE` row locks in acyclic order: `GroupPool -> GroupPoolMember(id ASC) -> CropListing(id ASC) -> Bid(id ASC) -> Order(id ASC) -> GroupOrderAllocation(id ASC)`.
