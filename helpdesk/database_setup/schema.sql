CREATE EXTENSION IF NOT EXISTS vector;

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

-- Stops password guessing. Added separately, so that a database from before gets them too.
ALTER TABLE logins
    ADD COLUMN IF NOT EXISTS failed_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS locked_until timestamptz; -- empty means never locked since the last login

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

-- One row per numbered section of a policy document. Filled by helpdesk.policy_search.index.
CREATE TABLE IF NOT EXISTS policy_sections (
    document        text NOT NULL,
    section         text NOT NULL,
    section_text    text NOT NULL,
    embedding_model text NOT NULL,
    embedded_text   text NOT NULL, -- exactly what the model was given, to notice changes
    embedding       vector NOT NULL, -- no fixed size, because it depends on the model
    PRIMARY KEY (document, section)
);

-- Who and what the document applies to, the same for all its sections. Empty when it doesn't say.
ALTER TABLE policy_sections ADD COLUMN IF NOT EXISTS scope text NOT NULL DEFAULT '';

-- How each answer was made. Grievances are never saved. The MCP server's user can't read it.
CREATE TABLE IF NOT EXISTS answer_trails (
    trail_id    uuid PRIMARY KEY,
    asked_by    text NOT NULL REFERENCES employees,
    answered_at timestamptz NOT NULL,
    trail       jsonb NOT NULL -- private details are hidden before it is saved
);

-- Answers that employees say are wrong. The reporter agreed to share the question and answer.
CREATE TABLE IF NOT EXISTS wrong_answer_reports (
    trail_id    uuid PRIMARY KEY REFERENCES answer_trails, -- one report for each answer
    team        text NOT NULL CHECK (team IN ('hr', 'it')), -- the only team that may review it
    reason      text NOT NULL, -- may be empty; private details are hidden before it is saved
    reported_at timestamptz NOT NULL DEFAULT now(),
    status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed', 'dismissed')),
    reviewed_by text REFERENCES employees,
    reviewed_at timestamptz,
    saved_test  jsonb, -- the question to ask again and what a right answer says
    CHECK ((status = 'confirmed') = (saved_test IS NOT NULL))
);
