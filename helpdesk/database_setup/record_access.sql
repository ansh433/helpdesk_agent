-- A second lock on employee records. The MCP server checks access first (mcp_server/access.py);
-- if that check ever has a bug, the database still hides the rows the caller may not see.
--
-- The MCP server says who is calling with mcp_server/database.py. If it doesn't, no row is visible.
-- The user that owns the tables is not limited: login, setup and the consistency check use it.

ALTER TABLE employees ENABLE ROW LEVEL SECURITY;
ALTER TABLE leave_balances ENABLE ROW LEVEL SECURITY;
ALTER TABLE assets ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS own_or_staff_reads ON employees;
CREATE POLICY own_or_staff_reads ON employees FOR SELECT USING (
    employee_id = current_setting('helpdesk.caller_id', true)
    OR current_setting('helpdesk.caller_role', true) IN ('hr', 'it')
);

DROP POLICY IF EXISTS own_or_hr_reads ON leave_balances;
CREATE POLICY own_or_hr_reads ON leave_balances FOR SELECT USING (
    employee_id = current_setting('helpdesk.caller_id', true)
    OR current_setting('helpdesk.caller_role', true) = 'hr'
);

-- Equipment in stock belongs to nobody, so no one sees it here.
DROP POLICY IF EXISTS own_or_it_reads ON assets;
CREATE POLICY own_or_it_reads ON assets FOR SELECT USING (
    assigned_to = current_setting('helpdesk.caller_id', true)
    OR (current_setting('helpdesk.caller_role', true) = 'it' AND assigned_to IS NOT NULL)
);

-- Only the app reads reported answers, as the tables' owner. No rule lets any other user see a row.
ALTER TABLE wrong_answer_reports ENABLE ROW LEVEL SECURITY;
