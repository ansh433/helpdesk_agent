"""Facts that appear in both the policy documents and the database tables.

To change one, change it here first. The check then lists every document and
table that still has the old value.
"""

YEARLY_LEAVE_DAYS = {"annual": 18, "sick": 10, "casual": 6}

LEAVE_YEAR = "1 January to 31 December"
LEAVE_YEAR_END = "31 December"

EQUIPMENT_LIMIT_PER_EMPLOYEE = {"laptop": 1, "monitor": 1}
EQUIPMENT_EVERY_EMPLOYEE_HAS = "laptop"

URGENT_IT_CONTACT_ID = "E301"
