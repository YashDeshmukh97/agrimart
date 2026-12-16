# Agrimart — Database Schema Specification

**Database Engine:** PostgreSQL 15+  
**ORM / Migrations:** SQLAlchemy 2.0 + Alembic  
**Version:** 1.1 *(Legacy `mandimitra` database/role/table identifiers preserved)*

---

## 1. Design Conventions

- **Primary Keys:** `UUID` (`uuid.uuid4`) across all domain tables to avoid sequential ID enumeration.
- **Timestamps:** `TIMESTAMPTZ` stored in UTC (`created_at`, `updated_at` with server defaults).
- **Monetary & Quantity Precision:** `NUMERIC(12, 2)` for prices/totals and `NUMERIC(12, 3)` for crop quantities—floating-point types are never used for currency or weights.
- **Demo Data Flagging:** Seeded showcase records (`crop_listings`, `group_pools`, `mandi_prices`, `orders`) include `is_demo BOOLEAN NOT NULL DEFAULT FALSE` so the UI and AI chatbot always distinguish real records from `DEMO DATA`.
- **Enum Integrity:** Managed via PostgreSQL `ENUM` types (or explicitly check-constrained `VARCHAR` columns) aligned with Pydantic schemas.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o| farmer_profiles : "has (farmer)"
    users ||--o| buyer_profiles : "has (buyer)"
    users ||--o{ crop_listings : "lists"
    users ||--o{ group_pools : "creates"
    users ||--o{ group_pool_members : "joins"
    users ||--o{ bids : "places (buyer)"
    users ||--o{ bid_negotiations : "sends"
    users ||--o{ orders : "buys / sells"
    users ||--o{ price_alerts : "configures"
    users ||--o{ chat_sessions : "owns"
    users ||--o{ notifications : "receives"
    users ||--o{ admin_audit_logs : "performs (admin)"

    mandis ||--o{ mandi_prices : "records"
    mandis ||--o{ group_pools : "targets"
    mandis ||--o{ price_alerts : "monitors"

    crop_listings ||--o{ group_pool_members : "contributes_to"
    crop_listings ||--o{ bids : "receives"
    crop_listings ||--o{ orders : "fulfills"

    group_pools ||--o{ group_pool_members : "contains"
    group_pools ||--o{ bids : "receives"
    group_pools ||--o{ orders : "fulfills"

    bids ||--o{ bid_negotiations : "tracks"
    bids ||--o| orders : "converts_to"

    users ||--o| transporter_profiles : "operates_as"
    users ||--o{ buyer_addresses : "saves"
    users ||--o{ deliveries : "dispatches / receives / carries"
    orders ||--o{ deliveries : "fulfills_via"
    deliveries ||--o{ delivery_history : "logs"
    deliveries ||--o{ delivery_proofs : "verifies"
    chat_sessions ||--o{ chat_messages : "contains"
```

---

## 3. Core Tables & Column Specifications

### 3.1 `users`
Stores authentication credentials, role, contact info, preferred language, and location.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Unique user identifier |
| `full_name` | `VARCHAR(120)` | `NOT NULL` | Display name |
| `phone` | `VARCHAR(15)` | `UNIQUE, NOT NULL` | 10-digit Indian phone (normalized `+91...` or 10 digits) |
| `email` | `VARCHAR(255)` | `UNIQUE, NULLABLE` | Optional email address |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | Bcrypt/Argon2 password digest |
| `role` | `VARCHAR(20)` | `NOT NULL, CHECK (role IN ('farmer','buyer','transporter','admin'))` | RBAC role (`ck_users_role`; public registration limited to `farmer`/`buyer`, `transporter` onboarded by Admin, `admin` via CLI) |
| `preferred_language` | `VARCHAR(5)` | `NOT NULL, DEFAULT 'en', CHECK IN ('en','hi','mr')` | UI & AI chatbot language |
| `state` | `VARCHAR(80)` | `NOT NULL` | State (e.g., Maharashtra) |
| `district` | `VARCHAR(80)` | `NOT NULL` | District (e.g., Pune, Nashik) |
| `village_or_city` | `VARCHAR(120)` | `NULLABLE` | Village, taluka, or city |
| `address` | `TEXT` | `NULLABLE` | Detailed address |
| `latitude` | `NUMERIC(9,6)` | `NULLABLE` | Map latitude |
| `longitude` | `NUMERIC(9,6)` | `NULLABLE` | Map longitude |
| `verification_status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'pending', CHECK IN ('pending','verified','rejected')` | Admin KYC verification state |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Account active/suspended flag |
| `profile_image_url` | `TEXT` | `NULLABLE` | Avatar URL |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Last updated timestamp |

---

### 3.2 `farmer_profiles`
Extension table (1:1) for users with `role = 'farmer'`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PK, FK -> users.id ON DELETE CASCADE` | Farmer user ID |
| `farm_size_acres` | `NUMERIC(8,2)` | `NULLABLE, CHECK >= 0` | Total cultivable land |
| `primary_crops` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Array of primary crop names |
| `fpo_name` | `VARCHAR(150)` | `NULLABLE` | Farmer Producer Organization name |
| `upi_id` | `VARCHAR(100)` | `NULLABLE` | Payout UPI ID |
| `bank_account_last4` | `VARCHAR(4)` | `NULLABLE` | Masked bank account indicator |
| `kyc_doc_ref` | `VARCHAR(100)` | `NULLABLE` | Non-sensitive KYC reference ID |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

---

### 3.3 `buyer_profiles`
Extension table (1:1) for users with `role = 'buyer'`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PK, FK -> users.id ON DELETE CASCADE` | Buyer user ID |
| `business_name` | `VARCHAR(150)` | `NOT NULL` | Registered business / firm name |
| `business_type` | `VARCHAR(40)` | `NOT NULL, CHECK IN ('wholesaler','retailer','processor','exporter','mandi_trader','fpo_buyer')` | Buyer classification |
| `gst_number` | `VARCHAR(20)` | `NULLABLE` | GSTIN identifier |
| `mandi_license_no` | `VARCHAR(60)` | `NULLABLE` | APMC/Mandi trader license |
| `preferred_categories` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Array of crop categories |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

---

### 3.4 `mandis`
Master registry of agricultural markets (APMCs / mandis).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Mandi ID |
| `name` | `VARCHAR(150)` | `NOT NULL` | Mandi name (e.g., Lasalgaon APMC) |
| `market_code` | `VARCHAR(40)` | `UNIQUE, NULLABLE` | Official/internal mandi code |
| `state` | `VARCHAR(80)` | `NOT NULL` | State |
| `district` | `VARCHAR(80)` | `NOT NULL` | District |
| `latitude` | `NUMERIC(9,6)` | `NOT NULL` | Map latitude |
| `longitude` | `NUMERIC(9,6)` | `NOT NULL` | Map longitude |
| `operating_days` | `VARCHAR(80)` | `NOT NULL, DEFAULT 'Mon-Sat'` | Operating schedule |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Active market flag |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |

---

### 3.5 `crop_listings`
Individual produce listings created by farmers.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Listing ID |
| `farmer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Owner farmer |
| `crop_name` | `VARCHAR(100)` | `NOT NULL` | Normalized crop name (e.g., Onion, Wheat) |
| `category` | `VARCHAR(60)` | `NOT NULL` | Grains, Pulses, Vegetables, Fruits, Oilseeds, Spices, Cash Crops |
| `variety` | `VARCHAR(100)` | `NULLABLE` | Variety (e.g., Red Nashik, Lokwan) |
| `quantity` | `NUMERIC(12,3)` | `NOT NULL, CHECK (quantity >= 0)` | Remaining available quantity |
| `initial_quantity` | `NUMERIC(12,3)` | `NOT NULL, CHECK (initial_quantity > 0)` | Original listed quantity |
| `unit` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('kg','quintal','ton')` | Unit of measure |
| `min_price_per_unit` | `NUMERIC(12,2)` | `NOT NULL, CHECK (min_price_per_unit > 0)` | Minimum acceptable INR price per unit |
| `quality_grade` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('A','B','C','organic')` | Quality grade |
| `harvest_date` | `DATE` | `NOT NULL` | Date harvested |
| `available_until` | `DATE` | `NULLABLE` | Listing expiry date |
| `description` | `TEXT` | `NULLABLE` | Moisture, packaging, storage details |
| `state` | `VARCHAR(80)` | `NOT NULL` | Farm/pickup state |
| `district` | `VARCHAR(80)` | `NOT NULL` | Farm/pickup district |
| `latitude` | `NUMERIC(9,6)` | `NULLABLE` | Farm/pickup latitude |
| `longitude` | `NUMERIC(9,6)` | `NULLABLE` | Farm/pickup longitude |
| `image_urls` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Validated photo URLs |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'active', CHECK IN ('draft','active','in_pool','reserved','sold','expired','archived')` | Lifecycle status |
| `archive_reason` | `VARCHAR(40)` | `NULLABLE, CHECK IN ('manual','historical_records','admin_moderation')` | Distinguishes manual archive vs historical soft-archive vs moderation |
| `archived_at` | `TIMESTAMPTZ` | `NULLABLE` | Timestamp when listing entered `archived` state |
| `moderation_note` | `TEXT` | `NULLABLE` | Admin moderation note if archived |
| `is_demo` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Demo data marker |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

---

### 3.6 `group_pools`
Collective selling pools aggregating supply from multiple farmers.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Group pool ID |
| `creator_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Lead farmer / organizer |
| `mandi_id` | `UUID` | `NULLABLE, FK -> mandis.id ON DELETE SET NULL` | Target nearby mandi |
| `title` | `VARCHAR(160)` | `NOT NULL` | Pool title |
| `crop_name` | `VARCHAR(100)` | `NOT NULL` | Target crop |
| `category` | `VARCHAR(60)` | `NOT NULL` | Crop category |
| `variety` | `VARCHAR(100)` | `NULLABLE` | Target variety |
| `quality_grade` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('A','B','C','organic')` | Minimum grade requirement |
| `target_quantity` | `NUMERIC(12,3)` | `NOT NULL, CHECK (target_quantity > 0)` | Goal pool volume |
| `current_quantity` | `NUMERIC(12,3)` | `NOT NULL, DEFAULT 0, CHECK (current_quantity >= 0)` | Sum of member contributions |
| `unit` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('kg','quintal','ton')` | Standardized unit |
| `target_price_per_unit` | `NUMERIC(12,2)` | `NOT NULL, CHECK (target_price_per_unit > 0)` | Target collective INR/unit price |
| `state` | `VARCHAR(80)` | `NOT NULL` | Aggregation state |
| `district` | `VARCHAR(80)` | `NOT NULL` | Aggregation district |
| `deadline_at` | `TIMESTAMPTZ` | `NOT NULL` | Pool contribution deadline |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'open', CHECK IN ('open','locked','bidding','sold','cancelled')` | Pool lifecycle state |
| `is_demo` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Demo data marker |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

---

### 3.7 `group_pool_members`
Maps participating farmers and their contributed quantities to a `group_pools` record.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Membership ID |
| `pool_id` | `UUID` | `NOT NULL, FK -> group_pools.id ON DELETE CASCADE` | Pool reference |
| `farmer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Participating farmer |
| `crop_listing_id` | `UUID` | `NULLABLE, FK -> crop_listings.id ON DELETE SET NULL` | Optional linked listing |
| `contributed_quantity` | `NUMERIC(12,3)` | `NOT NULL, CHECK (contributed_quantity > 0)` | Farmer's committed quantity |
| `share_percentage` | `NUMERIC(5,2)` | `NOT NULL, DEFAULT 0` | Computed proportional share |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'joined', CHECK IN ('joined','confirmed','withdrawn')` | Member state |
| `joined_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Join timestamp |

**Unique Constraint:** `uq_pool_farmer (pool_id, farmer_id)` (active membership per farmer per pool).

---

### 3.8 `bids`
Buyer price offers targeting either a `crop_listing` or a `group_pool`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Bid ID |
| `listing_id` | `UUID` | `NULLABLE, FK -> crop_listings.id ON DELETE CASCADE` | Target listing (mutually exclusive with `pool_id`) |
| `pool_id` | `UUID` | `NULLABLE, FK -> group_pools.id ON DELETE CASCADE` | Target group pool |
| `buyer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Bidding buyer |
| `quantity_requested` | `NUMERIC(12,3)` | `NOT NULL, CHECK (quantity_requested > 0)` | Quantity requested |
| `offered_price_per_unit` | `NUMERIC(12,2)` | `NOT NULL, CHECK (offered_price_per_unit > 0)` | Current active price offer |
| `total_amount` | `NUMERIC(14,2)` | `NOT NULL` | `quantity_requested * offered_price_per_unit` |
| `message` | `TEXT` | `NULLABLE` | Latest note / logistics terms |
| `status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'pending', CHECK IN ('pending','countered','accepted','rejected','withdrawn','expired')` | Bid status |
| `last_actor_role` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'buyer'` | Role whose turn last updated the offer |
| `expires_at` | `TIMESTAMPTZ` | `NULLABLE` | Optional offer expiry |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Check Constraint:** `ck_bid_target_xor CHECK ((listing_id IS NOT NULL AND pool_id IS NULL) OR (listing_id IS NULL AND pool_id IS NOT NULL))`

---

### 3.9 `bid_negotiations`
Immutable negotiation history log for each bid (initial offer, counter-offers, final decision).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Event ID |
| `bid_id` | `UUID` | `NOT NULL, FK -> bids.id ON DELETE CASCADE` | Parent bid |
| `sender_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Actor user |
| `sender_role` | `VARCHAR(20)` | `NOT NULL` | `buyer` or `farmer` |
| `action` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('offer','counter','accept','reject','withdraw')` | Negotiation action |
| `proposed_price_per_unit` | `NUMERIC(12,2)` | `NOT NULL` | Price proposed at this step |
| `proposed_quantity` | `NUMERIC(12,3)` | `NOT NULL` | Quantity proposed at this step |
| `note` | `TEXT` | `NULLABLE` | Counter/decision explanation |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Event timestamp |

---

### 3.10 `orders`
Confirmed commercial orders converted from accepted bids (or direct/pool orders in future phases). Uses PostgreSQL sequence `order_number_seq` to generate collision-free `MM-YYYY-NNNNNN` references.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Order ID |
| `order_number` | `VARCHAR(30)` | `UNIQUE, NOT NULL` | Human-readable sequential code (`MM-YYYY-NNNNNN`) |
| `buyer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Buyer |
| `farmer_id` | `UUID` | `NULLABLE, FK -> users.id ON DELETE RESTRICT` | Seller farmer |
| `listing_id` | `UUID` | `NULLABLE, FK -> crop_listings.id ON DELETE SET NULL` | Source listing |
| `pool_id` | `UUID` | `NULLABLE, FK -> group_pools.id ON DELETE SET NULL` | Source group pool |
| `bid_id` | `UUID` | `UNIQUE, NULLABLE, FK -> bids.id ON DELETE SET NULL` | Originating bid (enforces 1-to-1 conversion) |
| `crop_name` | `VARCHAR(100)` | `NOT NULL` | Snapshot of crop name at conversion |
| `crop_category` | `VARCHAR(60)` | `NULLABLE` | Snapshot of crop category at conversion |
| `crop_variety` | `VARCHAR(100)` | `NULLABLE` | Snapshot of crop variety at conversion |
| `crop_quality_grade` | `VARCHAR(20)` | `NULLABLE` | Snapshot of quality grade at conversion |
| `quantity` | `NUMERIC(12,3)` | `NOT NULL, CHECK (quantity > 0)` | Ordered quantity |
| `unit` | `VARCHAR(20)` | `NOT NULL` | Unit |
| `agreed_price_per_unit` | `NUMERIC(12,2)` | `NOT NULL, CHECK (agreed_price_per_unit > 0)` | Final agreed INR/unit price |
| `total_amount` | `NUMERIC(14,2)` | `NOT NULL` | `quantity * agreed_price_per_unit` |
| `delivery_address` | `TEXT` | `NOT NULL` | Delivery / pickup destination |
| `delivery_district` | `VARCHAR(80)` | `NOT NULL` | Delivery district |
| `delivery_state` | `VARCHAR(80)` | `NOT NULL` | Delivery state |
| `logistics_notes` | `TEXT` | `NULLABLE` | Transport/loading instructions |
| `status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'placed', CHECK IN ('placed','confirmed','processing','ready_for_pickup','dispatched','delivered','completed','cancelled','pending_confirmation','packed','in_transit','disputed')` | Order fulfillment state |
| `payment_status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'pending', CHECK IN ('pending','paid','failed','refund_pending','partially_refunded','refunded','reconciliation_required','pending_not_integrated')` | Synchronized order financial settlement state |
| `inventory_deducted` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Marks atomic stock deduction on creation |
| `inventory_restored` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Single-use guard preventing double restoration on cancel |
| `cancellation_reason` | `TEXT` | `NULLABLE` | Optional cancellation reason |
| `cancelled_by_id` | `UUID` | `NULLABLE, FK -> users.id ON DELETE SET NULL` | User who cancelled the order |
| `cancelled_at` | `TIMESTAMPTZ` | `NULLABLE` | Cancellation timestamp |
| `confirmed_at` | `TIMESTAMPTZ` | `NULLABLE` | Farmer confirmation timestamp |
| `completed_at` | `TIMESTAMPTZ` | `NULLABLE` | Buyer delivery-receipt completion timestamp |
| `dispute_reason` | `TEXT` | `NULLABLE` | Reason if disputed |
| `is_demo` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Demo data marker |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Indexes:** `ix_orders_buyer_status (buyer_id, status)`, `ix_orders_farmer_status (farmer_id, status)`, `ix_orders_created_at (created_at)`.

---

### 3.10b `order_history`
Append-only audit trail recording order creation, fulfilment state transitions, cancellations, and completion.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | History entry ID |
| `order_id` | `UUID` | `NOT NULL, FK -> orders.id ON DELETE CASCADE` | Parent order |
| `actor_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Acting user |
| `actor_role` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('buyer','farmer','admin')` | Actor role (`ck_order_history_actor_role`) |
| `previous_status` | `VARCHAR(30)` | `NULLABLE` | Prior status (`NULL` on initial creation) |
| `new_status` | `VARCHAR(30)` | `NOT NULL` | Resulting status |
| `action` | `VARCHAR(40)` | `NOT NULL` | Transition action (e.g., `created_from_bid`, `confirmed`, `status_updated`, `cancelled`, `receipt_confirmed`) |
| `note` | `TEXT` | `NULLABLE` | Optional participant/operator note |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Event timestamp |

**Index:** `ix_order_history_order_created (order_id, created_at)`.

---

### 3.10c `payments`
Gateway payment attempts, signature-verified captures, failure retries, and reconciliation tracking (`PAY-YYYY-NNNNNN` via `payment_reference_seq`). Partial unique index guarantees at most one primary captured payment obligation per order while preserving failed/duplicate history.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Payment UUID |
| `payment_reference` | `VARCHAR(40)` | `UNIQUE, NOT NULL` | Human-readable sequential code (`PAY-YYYY-NNNNNN`) |
| `order_id` | `UUID` | `NOT NULL, FK -> orders.id ON DELETE RESTRICT` | Linked commercial order |
| `buyer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Payer buyer |
| `provider` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'razorpay', CHECK IN ('razorpay')` | Gateway provider |
| `gateway_order_id` | `VARCHAR(100)` | `UNIQUE, NULLABLE` | Provider order ID (e.g. `order_...`) |
| `gateway_payment_id` | `VARCHAR(100)` | `UNIQUE, NULLABLE` | Provider payment ID (e.g. `pay_...`) |
| `amount` | `NUMERIC(14,2)` | `NOT NULL, CHECK (amount > 0)` | Exact INR payable amount from `Order.total_amount` |
| `amount_paise` | `BIGINT` | `NOT NULL, CHECK (amount_paise > 0)` | Exact smallest-unit integer paise |
| `currency` | `VARCHAR(10)` | `NOT NULL, DEFAULT 'INR', CHECK IN ('INR')` | Currency code |
| `status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'created', CHECK IN ('created','pending','authorized','captured','failed','cancelled','refund_pending','partially_refunded','refunded')` | Attempt/settlement lifecycle |
| `is_primary_capture` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Enforced unique true per `order_id` via partial index |
| `needs_reconciliation` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | True on duplicate capture or late capture after cancel |
| `reconciliation_reason` | `TEXT` | `NULLABLE` | Reconciliation context |
| `payment_method` | `VARCHAR(50)` | `NULLABLE` | Non-sensitive summary (`upi`, `card`, `netbanking`, etc.) |
| `gateway_signature_verified` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Cryptographic HMAC-SHA256 verification status |
| `gateway_response_ref` | `JSONB` | `NULLABLE` | Sanitized gateway metadata (zero PAN/CVV/VPA secrets) |
| `failure_code` | `VARCHAR(80)` | `NULLABLE` | Safe gateway or verification error code |
| `failure_reason` | `TEXT` | `NULLABLE` | Failure explanation |
| `idempotency_key` | `VARCHAR(100)` | `UNIQUE, NULLABLE` | Optional initiation idempotency key |
| `verified_at` | `TIMESTAMPTZ` | `NULLABLE` | Server verification timestamp |
| `captured_at` | `TIMESTAMPTZ` | `NULLABLE` | Capture timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Indexes:** `uq_payments_single_primary_capture_per_order` (`UNIQUE (order_id) WHERE is_primary_capture = true`), `ix_payments_order_status (order_id, status)`, `ix_payments_buyer_created (buyer_id, created_at)`, `ix_payments_gateway_order (gateway_order_id)`.

---

### 3.10d `payment_refunds`
Full and partial refunds against captured payments (`RFD-YYYY-NNNNNN` via `refund_reference_seq`).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Refund UUID |
| `refund_reference` | `VARCHAR(40)` | `UNIQUE, NOT NULL` | Sequential reference (`RFD-YYYY-NNNNNN`) |
| `payment_id` | `UUID` | `NOT NULL, FK -> payments.id ON DELETE RESTRICT` | Source payment |
| `order_id` | `UUID` | `NOT NULL, FK -> orders.id ON DELETE RESTRICT` | Source order |
| `initiated_by_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Initiating actor |
| `provider` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'razorpay', CHECK IN ('razorpay')` | Gateway provider |
| `gateway_refund_id` | `VARCHAR(100)` | `UNIQUE, NULLABLE` | Gateway refund ID (`rfnd_...`) |
| `amount` | `NUMERIC(14,2)` | `NOT NULL, CHECK (amount > 0)` | Refund amount (INR) |
| `amount_paise` | `BIGINT` | `NOT NULL, CHECK (amount_paise > 0)` | Refund amount in paise |
| `currency` | `VARCHAR(10)` | `NOT NULL, DEFAULT 'INR', CHECK IN ('INR')` | Currency code |
| `status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'pending', CHECK IN ('pending','processed','failed')` | Refund state |
| `reason` | `TEXT` | `NULLABLE` | Refund reason |
| `idempotency_key` | `VARCHAR(100)` | `UNIQUE, NULLABLE` | Optional client refund idempotency key |
| `failure_reason` | `TEXT` | `NULLABLE` | Failure detail if retryable |
| `gateway_response_ref` | `JSONB` | `NULLABLE` | Sanitized refund metadata |
| `processed_at` | `TIMESTAMPTZ` | `NULLABLE` | Confirmation timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Indexes:** `ix_payment_refunds_payment_status (payment_id, status)`, `ix_payment_refunds_order_created (order_id, created_at)`.

---

### 3.10e `payment_webhook_events`
Durable idempotency log preventing duplicate/replayed gateway webhook processing.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Log ID |
| `provider` | `VARCHAR(30)` | `NOT NULL, CHECK IN ('razorpay')` | Gateway provider |
| `event_id` | `VARCHAR(120)` | `NOT NULL` | Provider delivery/event ID (`X-Razorpay-Event-Id`) |
| `event_type` | `VARCHAR(80)` | `NOT NULL` | Gateway event (`payment.authorized`, `payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`) |
| `gateway_order_id` | `VARCHAR(100)` | `NULLABLE` | Linked gateway order |
| `gateway_payment_id` | `VARCHAR(100)` | `NULLABLE` | Linked gateway payment |
| `gateway_refund_id` | `VARCHAR(100)` | `NULLABLE` | Linked gateway refund |
| `signature_verified` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Raw-body HMAC verification status |
| `processing_status` | `VARCHAR(30)` | `NOT NULL, CHECK IN ('received','processed','ignored','failed','duplicate')` | Final disposition |
| `outcome_note` | `TEXT` | `NULLABLE` | Safe audit summary |
| `sanitized_payload` | `JSONB` | `NULLABLE` | Scrubbed event summary |
| `processed_at` | `TIMESTAMPTZ` | `NULLABLE` | Completion timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Received timestamp |

**Constraints & Indexes:** `uq_webhook_provider_event_id (provider, event_id)`, `ix_webhook_gateway_payment (gateway_payment_id)`, `ix_webhook_gateway_order (gateway_order_id)`.

---

### 3.10f `transporter_profiles`
Admin-onboarded fleet and availability profiles (1:1 extension for `users` where `role = 'transporter'`).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PK, FK -> users.id ON DELETE CASCADE` | Transporter user |
| `display_name` | `VARCHAR(120)` | `NOT NULL` | Transporter display name |
| `phone_number` | `VARCHAR(15)` | `NOT NULL` | Normalized 10-digit Indian phone |
| `transport_business_name` | `VARCHAR(150)` | `NOT NULL` | Logistics/fleet business name |
| `vehicle_type` | `VARCHAR(40)` | `NOT NULL, CHECK IN ('mini_truck','pickup_van','tractor_trolley','heavy_truck','tempo','other')` | Registered vehicle category (`ck_transporter_profiles_vehicle_type`) |
| `vehicle_registration_ref` | `VARCHAR(40)` | `NOT NULL` | Vehicle registration / RC plate reference |
| `service_regions` | `JSONB` | `NOT NULL` | List of covered districts/mandi zones |
| `availability_status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'available', CHECK IN ('available','busy','offline')` | Current dispatch availability (`ck_transporter_profiles_availability`) |
| `account_status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'pending_verification', CHECK IN ('pending_verification','active','inactive','suspended')` | Admin verification/activation state (`ck_transporter_profiles_account_status`) |
| `verified_at` | `TIMESTAMPTZ` | `NULLABLE` | Admin activation timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Index:** `ix_transporter_account_avail (account_status, availability_status)`.

---

### 3.10g `buyer_addresses`
Reusable buyer delivery destinations (validated 6-digit Indian PIN code and 10-digit phone).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Address ID |
| `buyer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE CASCADE` | Owning buyer |
| `label` | `VARCHAR(60)` | `NOT NULL` | Address label (e.g. `Pune APMC Godown`) |
| `recipient_name` | `VARCHAR(120)` | `NOT NULL` | Recipient contact name |
| `recipient_phone` | `VARCHAR(15)` | `NOT NULL` | Normalized recipient phone |
| `address_line` | `VARCHAR(250)` | `NOT NULL` | Street / godown / gate line |
| `locality` | `VARCHAR(120)` | `NULLABLE` | Locality / landmark |
| `city` | `VARCHAR(100)` | `NOT NULL` | City / taluka |
| `district` | `VARCHAR(80)` | `NOT NULL` | District |
| `state` | `VARCHAR(80)` | `NOT NULL` | State |
| `postal_code` | `VARCHAR(6)` | `NOT NULL` | 6-digit Indian PIN code |
| `delivery_instructions` | `TEXT` | `NULLABLE` | Gate hours / unloading note |
| `is_default` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Default address flag |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Index:** `ix_buyer_addresses_buyer_default (buyer_id, is_default)`.

---

### 3.10h `deliveries`
Order-linked pickup and transporter-assisted delivery workflows (`DEL-YYYY-NNNNNN` via `delivery_reference_seq`). Preserves immutable address snapshots and limits at most one active attempt per order via partial unique index.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Delivery ID |
| `delivery_reference` | `VARCHAR(40)` | `UNIQUE, NOT NULL` | Human-readable code (`DEL-YYYY-NNNNNN`) |
| `order_id` | `UUID` | `NOT NULL, FK -> orders.id ON DELETE RESTRICT` | Linked commercial order |
| `buyer_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Order buyer |
| `farmer_id` | `UUID` | `NULLABLE, FK -> users.id ON DELETE RESTRICT` | Order farmer |
| `transporter_id` | `UUID` | `NULLABLE, FK -> users.id ON DELETE RESTRICT` | Assigned active transporter (`NULL` for `buyer_pickup`) |
| `delivery_method` | `VARCHAR(30)` | `NOT NULL, CHECK IN ('buyer_pickup','transporter_delivery')` | Logistics mode (`ck_deliveries_method`) |
| `status` | `VARCHAR(30)` | `NOT NULL, DEFAULT 'requested', CHECK IN ('requested','awaiting_transporter','assigned','pickup_scheduled','ready_for_pickup','picked_up','in_transit','delivery_attempted','delivered','completed','cancelled','failed')` | Delivery state (`ck_deliveries_status`) |
| `is_active_attempt` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Enforced unique true per `order_id` via partial index |
| `pickup_address_snapshot` | `JSONB` | `NOT NULL` | Immutable pickup origin snapshot (`contact_name`, `address_line`, `locality`, `district`, `state`) |
| `delivery_address_snapshot` | `JSONB` | `NULLABLE` | Immutable buyer destination snapshot for `transporter_delivery` |
| `delivery_instructions` | `TEXT` | `NULLABLE` | Dispatch / gate instructions |
| `scheduled_pickup_at` | `TIMESTAMPTZ` | `NULLABLE` | Scheduled pickup slot |
| `scheduled_delivery_at` | `TIMESTAMPTZ` | `NULLABLE` | Expected delivery slot |
| `transporter_acknowledged_at` | `TIMESTAMPTZ` | `NULLABLE` | Transporter acceptance timestamp |
| `farmer_ready_at` | `TIMESTAMPTZ` | `NULLABLE` | Farmer ready-for-pickup timestamp |
| `pickup_confirmed_at` | `TIMESTAMPTZ` | `NULLABLE` | Farm pickup / handover timestamp |
| `dispatched_at` | `TIMESTAMPTZ` | `NULLABLE` | In-transit dispatch timestamp |
| `last_attempt_at` | `TIMESTAMPTZ` | `NULLABLE` | Last delivery attempt timestamp |
| `delivered_at` | `TIMESTAMPTZ` | `NULLABLE` | Delivered at destination timestamp |
| `completed_at` | `TIMESTAMPTZ` | `NULLABLE` | Buyer receipt completion timestamp |
| `cancelled_at` | `TIMESTAMPTZ` | `NULLABLE` | Cancellation timestamp |
| `failed_at` | `TIMESTAMPTZ` | `NULLABLE` | Permanent failure timestamp |
| `failure_reason` | `TEXT` | `NULLABLE` | Failure note if `failed` |
| `cancellation_reason` | `TEXT` | `NULLABLE` | Cancellation note if `cancelled` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**Indexes:** `uq_deliveries_single_active_per_order` (`UNIQUE (order_id) WHERE is_active_attempt = true`), `ix_deliveries_order_created (order_id, created_at)`, `ix_deliveries_buyer_status (buyer_id, status)`, `ix_deliveries_farmer_status (farmer_id, status)`, `ix_deliveries_transporter_status (transporter_id, status)`.

---

### 3.10i `delivery_history`
Append-only audit trail for every delivery creation, transporter assignment/reassignment, schedule adjustment, and state transition.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Event ID |
| `delivery_id` | `UUID` | `NOT NULL, FK -> deliveries.id ON DELETE CASCADE` | Parent delivery |
| `actor_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Acting user |
| `actor_role` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('buyer','farmer','transporter','admin')` | Actor role (`ck_delivery_history_actor_role`) |
| `previous_status` | `VARCHAR(30)` | `NULLABLE` | Prior delivery state |
| `new_status` | `VARCHAR(30)` | `NOT NULL` | Resulting delivery state |
| `event_type` | `VARCHAR(40)` | `NOT NULL` | Transition/event code |
| `note` | `TEXT` | `NULLABLE` | Optional note |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Event timestamp |

**Index:** `ix_delivery_history_delivery_created (delivery_id, created_at)`.

---

### 3.10j `delivery_proofs`
Structured handover and delivery confirmation proofs (idempotent per actor role + stage via unique constraint).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Proof ID |
| `delivery_id` | `UUID` | `NOT NULL, FK -> deliveries.id ON DELETE CASCADE` | Parent delivery |
| `uploaded_by_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Submitting actor |
| `actor_role` | `VARCHAR(20)` | `NOT NULL, CHECK IN ('buyer','farmer','transporter')` | Submitter role (`ck_delivery_proofs_actor_role`) |
| `proof_type` | `VARCHAR(40)` | `NOT NULL, CHECK IN ('pickup_handover','farmer_handover','transporter_pickup','delivery_proof','buyer_receipt')` | Proof category (`ck_delivery_proofs_type`) |
| `reference_code` | `VARCHAR(120)` | `NOT NULL` | Gate pass / slip / acknowledgement code |
| `storage_reference` | `TEXT` | `NULLABLE` | Validated external/reference pointer (no raw local uploads) |
| `note` | `TEXT` | `NULLABLE` | Proof note |
| `verification_status` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'recorded', CHECK IN ('recorded','verified')` | Proof verification flag (`ck_delivery_proofs_verification`) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Timestamp |

**Constraint & Index:** `uq_delivery_proof_actor_stage (delivery_id, proof_type, actor_role)`, `ix_delivery_proofs_delivery_created (delivery_id, created_at)`.

---

### 3.11 `mandi_prices`
Daily commodity price records per mandi used for Market Intelligence charts and Kisan Sahayak grounding.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Price record ID |
| `mandi_id` | `UUID` | `NOT NULL, FK -> mandis.id ON DELETE CASCADE` | Mandi reference |
| `crop_name` | `VARCHAR(100)` | `NOT NULL` | Commodity name |
| `category` | `VARCHAR(60)` | `NOT NULL` | Commodity category |
| `variety` | `VARCHAR(100)` | `NOT NULL, DEFAULT 'Standard'` | Commodity variety |
| `min_price` | `NUMERIC(12,2)` | `NOT NULL, CHECK (min_price >= 0)` | Minimum price (INR/quintal) |
| `modal_price` | `NUMERIC(12,2)` | `NOT NULL, CHECK (modal_price >= min_price)` | Modal price (INR/quintal) |
| `max_price` | `NUMERIC(12,2)` | `NOT NULL, CHECK (max_price >= modal_price)` | Maximum price (INR/quintal) |
| `unit` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'quintal'` | Standardized price unit |
| `arrival_quantity_tonnes` | `NUMERIC(10,2)` | `NULLABLE` | Daily arrival volume |
| `recorded_date` | `DATE` | `NOT NULL` | Price reporting date |
| `source` | `VARCHAR(80)` | `NOT NULL, DEFAULT 'admin_entry'` | `admin_entry`, `demo_seed`, `agmarknet` |
| `is_demo` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Demo data marker |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Inserted timestamp |

**Unique Constraint:** `uq_mandi_crop_variety_date (mandi_id, crop_name, variety, recorded_date)`

---

### 3.12 `price_alerts`
User-configured price threshold alerts.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Alert ID |
| `user_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE CASCADE` | Owner user |
| `mandi_id` | `UUID` | `NULLABLE, FK -> mandis.id ON DELETE CASCADE` | Optional specific mandi |
| `crop_name` | `VARCHAR(100)` | `NOT NULL` | Watched crop |
| `target_price` | `NUMERIC(12,2)` | `NOT NULL, CHECK (target_price > 0)` | Threshold modal price |
| `condition` | `VARCHAR(10)` | `NOT NULL, CHECK IN ('above','below')` | Trigger direction |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Active toggle |
| `last_triggered_at` | `TIMESTAMPTZ` | `NULLABLE` | Last notification timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |

---

### 3.13 `chat_sessions` & `chat_messages`
Persisted Kisan Sahayak conversations and tool-grounding provenance.

**`chat_sessions`:**
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Session ID |
| `user_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE CASCADE` | User |
| `language` | `VARCHAR(5)` | `NOT NULL, DEFAULT 'en', CHECK IN ('en','hi','mr')` | Session language |
| `title` | `VARCHAR(140)` | `NOT NULL, DEFAULT 'Kisan Sahayak Chat'` | Auto-summarized title |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Created timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Updated timestamp |

**`chat_messages`:**
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Message ID |
| `session_id` | `UUID` | `NOT NULL, FK -> chat_sessions.id ON DELETE CASCADE` | Parent session |
| `sender` | `VARCHAR(15)` | `NOT NULL, CHECK IN ('user','assistant')` | Message author |
| `content` | `TEXT` | `NOT NULL` | Message body |
| `language` | `VARCHAR(5)` | `NOT NULL` | `en`, `hi`, or `mr` |
| `tool_calls_used` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Names & params of backend queries executed |
| `data_sources` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Grounded source summaries returned to UI |
| `contains_demo_data` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | True if any grounded row had `is_demo=true` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Timestamp |

---

### 3.14 `notifications`
In-app user notification feed.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Notification ID |
| `user_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE CASCADE` | Recipient |
| `type` | `VARCHAR(40)` | `NOT NULL` | `bid_new`, `bid_counter`, `bid_accepted`, `pool_joined`, `order_status`, `price_alert`, `verification` |
| `title` | `VARCHAR(140)` | `NOT NULL` | Short title |
| `message` | `TEXT` | `NOT NULL` | Notification message |
| `reference_type` | `VARCHAR(40)` | `NULLABLE` | `crop_listing`, `group_pool`, `bid`, `order`, `price_alert` |
| `reference_id` | `UUID` | `NULLABLE` | Target entity ID for deep-linking |
| `is_read` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Read status |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Timestamp |

---

### 3.15 `admin_audit_logs` (Updated Phase 10, `20261204_0007`)
Append-only immutable audit trail of administrative actions.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, DEFAULT gen_random_uuid()` | Log ID |
| `admin_id` | `UUID` | `NOT NULL, FK -> users.id ON DELETE RESTRICT` | Acting admin |
| `action` | `VARCHAR(60)` | `NOT NULL` | e.g., `farmer_verify`, `crop_flag`, `user_suspend`, `admin_refund_initiated`, `report_export` |
| `target_type` | `VARCHAR(40)` | `NOT NULL` | Target entity type (`user`, `farmer`, `crop`, `payment`, `delivery`, `transporter`, `report`) |
| `target_id` | `UUID` | `NOT NULL` | Target entity ID |
| `request_id` | `VARCHAR(64)` | `NULLABLE` | `X-Request-ID` correlation identifier captured from request context |
| `outcome` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'success', CHECK (outcome IN ('success','failure'))` | Audited action outcome |
| `details` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Secret-redacted action metadata / reason |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Timestamp |

### 3.16 Phase 10 `crop_listings` Moderation Columns (`20261204_0007`)
Added to `crop_listings` without altering existing commercial `status` semantics:
- `moderation_status`: `VARCHAR(30) NOT NULL DEFAULT 'clear'`, `CHECK (moderation_status IN ('clear', 'flagged', 'under_review', 'archived_by_admin'))`
- `moderated_at`: `TIMESTAMPTZ NULLABLE`
- `moderated_by_id`: `UUID NULLABLE, FK -> users.id ON DELETE SET NULL`

### 3.17 Phase D3 Group Selling Extensions & `group_order_allocations` (`20261210_0009`)
Extended collective selling without breaking backward compatibility:
- **`group_pools` additions:** `description` (`TEXT NULLABLE`), `allocated_quantity` (`NUMERIC(12,3) NOT NULL DEFAULT 0`, `CHECK (allocated_quantity >= 0 AND allocated_quantity <= current_quantity)`), `moderation_status` (`VARCHAR(30) NOT NULL DEFAULT 'clear'`), `moderation_reason` (`TEXT NULLABLE`), `moderated_at` (`TIMESTAMPTZ NULLABLE`), `moderated_by_id` (`UUID NULLABLE FK -> users.id`), and expanded `ck_group_pools_status` covering `draft`, `open`, `target_reached`, `locked`, `bidding`, `bid_accepted`, `order_created`, `completed`, `sold`, `cancelled`, `expired`.
- **`group_pool_members` extensions:** `allocated_quantity` (`NUMERIC(12,3) NOT NULL DEFAULT 0`), `withdrawn_at` (`TIMESTAMPTZ NULLABLE`), `withdrawal_reason` (`TEXT NULLABLE`), `updated_at` (`TIMESTAMPTZ`), plus partial unique index `uq_pool_farmer_active` on `(pool_id, farmer_id) WHERE status IN ('joined', 'confirmed')` preserving withdrawn history and safe re-joins.
- **`group_order_allocations` (new table):** Deterministic per-farmer quantity & INR entitlements linked to `orders.id`, `group_pools.id`, `group_pool_members.id`, `users.id`, and `crop_listings.id`, tracking `payout_status IN ('pending_settlement', 'ready_for_manual_payout', 'settled_manually', 'cancelled')`, `settlement_reference`, `settled_at`, `pickup_state`, `pickup_district`, `pickup_location_note`, and unique `(order_id, member_id)` (`uq_group_alloc_order_member`).

---

## 4. Indexing Strategy

- `users`: `(role, is_active)`, `(state, district)`
- `crop_listings`: `(status, category, state, district)`, `(crop_name)`, `(farmer_id, status)`, `(moderation_status)`, `(created_at)`
- `group_pools`: `(status, crop_name, state, district)`, `(deadline_at)`, `(moderation_status)`
- `group_pool_members`: `(pool_id, farmer_id) WHERE status IN ('joined', 'confirmed')` (`uq_pool_farmer_active`), `(crop_listing_id, status)`
- `group_order_allocations`: `(order_id, member_id)` (`uq_group_alloc_order_member`), `(order_id)`, `(farmer_id, payout_status)`, `(pool_id)`
- `bids`: `(listing_id, status)`, `(pool_id, status)`, `(buyer_id, status)`, `(created_at)`
- `orders`: `(buyer_id, status)`, `(farmer_id, status)`, `(created_at DESC)`
- `payments`: `(order_id)`, `(created_at)`
- `deliveries`: `(order_id) WHERE is_active_attempt = true` (`uq_deliveries_single_active_per_order`), `(order_id, created_at)`, `(buyer_id, status)`, `(farmer_id, status)`, `(transporter_id, status)`
- `transporter_profiles`: `(account_status, availability_status)`
- `buyer_addresses`: `(buyer_id, is_default)`
- `delivery_proofs`: `(delivery_id, proof_type, actor_role)` (`uq_delivery_proof_actor_stage`)
- `mandi_prices`: `(crop_name, recorded_date DESC)`, `(mandi_id, recorded_date DESC)`
- `notifications`: `(user_id, is_read, created_at DESC)`
- `admin_audit_logs`: `(created_at)`, `(admin_id, created_at)`, `(target_type, target_id)`
