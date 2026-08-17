CREATE TABLE IF NOT EXISTS properties (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    city VARCHAR(120),
    configuration VARCHAR(120),
    starting_price VARCHAR(120),
    summary TEXT NOT NULL,
    amenities TEXT,
    possession VARCHAR(255),
    address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO properties
    (
        name,
        city,
        configuration,
        starting_price,
        summary,
        amenities,
        possession,
        address
    )
VALUES
(
    'Urban Heights',
    'Mumbai',
    '2 & 3 BHK',
    '₹65 Lakh',
    'Modern residences designed for practical city living.',
    'Clubhouse, landscaped gardens, secure parking',
    'Ready / Near Possession',
    'Mumbai'
),
(
    'Lakeview Enclave',
    'Pune',
    '2 & 3 BHK',
    '₹72 Lakh',
    'Spacious family apartments with balconies and community amenities.',
    'Balconies, clubhouse, landscaped areas, parking',
    'New Launch',
    'Pune'
),
(
    'Skyline Residences',
    'Thane',
    '3 BHK',
    '₹95 Lakh',
    'Premium city residences with convenient access to work, schools and retail.',
    'Premium lobby, parking, fitness area, security',
    'Limited Inventory',
    'Thane'
)
ON CONFLICT (name) DO UPDATE SET
    city = EXCLUDED.city,
    configuration = EXCLUDED.configuration,
    starting_price = EXCLUDED.starting_price,
    summary = EXCLUDED.summary,
    amenities = EXCLUDED.amenities,
    possession = EXCLUDED.possession,
    address = EXCLUDED.address,
    updated_at = NOW();


CREATE TABLE IF NOT EXISTS leads (
    id BIGSERIAL PRIMARY KEY,

    name VARCHAR(150) NOT NULL,
    phone VARCHAR(30) NOT NULL,
    email VARCHAR(255),

    property_name VARCHAR(255) NOT NULL,

    city VARCHAR(120),
    budget VARCHAR(120),

    preferred_visit_date DATE,
    preferred_visit_time VARCHAR(50),

    notes TEXT,

    call_status VARCHAR(40) NOT NULL DEFAULT 'pending',

    call_attempts INTEGER NOT NULL DEFAULT 0,

    last_call_at TIMESTAMPTZ,

    room_name VARCHAR(255),

    call_error TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE INDEX IF NOT EXISTS idx_leads_pending_created
    ON leads (call_status, created_at);


CREATE TABLE IF NOT EXISTS appointments (
    id BIGSERIAL PRIMARY KEY,

    lead_id BIGINT NOT NULL
        REFERENCES leads(id)
        ON DELETE CASCADE,

    visit_at TIMESTAMPTZ,

    visit_date_text VARCHAR(100) NOT NULL,

    visit_time_text VARCHAR(100) NOT NULL,

    status VARCHAR(40) NOT NULL DEFAULT 'scheduled',

    notes TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE INDEX IF NOT EXISTS idx_appointments_lead
    ON appointments (lead_id);