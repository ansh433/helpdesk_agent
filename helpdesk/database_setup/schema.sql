CREATE TABLE IF NOT EXISTS employees (
    employee_id   text PRIMARY KEY,
    full_name     text NOT NULL,
    email         text NOT NULL UNIQUE,
    phone         text NOT NULL,
    government_id text NOT NULL UNIQUE,
    role          text NOT NULL CHECK (role IN ('employee', 'hr', 'it'))
);

-- Totals for the current leave year. Days left is calculated, never stored.
CREATE TABLE IF NOT EXISTS leave_balances (
    employee_id   text NOT NULL REFERENCES employees,
    leave_type    text NOT NULL,
    entitled_days integer NOT NULL CHECK (entitled_days >= 0),
    used_days     numeric(4, 1) NOT NULL CHECK (used_days >= 0),
    PRIMARY KEY (employee_id, leave_type)
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id      text PRIMARY KEY,
    asset_type    text NOT NULL,
    model         text NOT NULL,
    serial_number text NOT NULL UNIQUE,
    assigned_to   text REFERENCES employees -- empty means in stock
);

-- Kept apart from employees so the agent's data tools can be denied access to it.
CREATE TABLE IF NOT EXISTS logins (
    employee_id   text PRIMARY KEY REFERENCES employees,
    password_hash text NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS ticket_numbers START 1001;

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id   text PRIMARY KEY DEFAULT 'T' || nextval('ticket_numbers'),
    title       text NOT NULL,
    description text NOT NULL,
    department  text NOT NULL CHECK (department IN ('hr', 'it')),
    raised_by   text NOT NULL REFERENCES employees,
    status      text NOT NULL DEFAULT 'open',
    created_at  timestamptz NOT NULL DEFAULT now()
);
