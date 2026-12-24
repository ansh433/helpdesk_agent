"""Check what the page is shown next to an answer: the records that the tools really returned."""

from helpdesk.chat.assistant import ToolRecord

LEAVE = {
    "employee_id": "E102",
    "name": "Priya Nair",
    "balances": [
        {"leave_type": "annual", "entitled_days": 18, "used_days": 6.5, "days_left": 11.5}
    ],
}
EQUIPMENT = {
    "employee_id": "E102",
    "name": "Priya Nair",
    "assets": [
        {
            "asset_id": "A001",
            "asset_type": "laptop",
            "model": "ThinkPad T14",
            "serial_number": "SN-TEST-001",
        }
    ],
}


def test_leave_and_equipment_are_kept_as_the_tools_returned_them():
    tool_record = ToolRecord()
    tool_record.remember_employee_record("leave_get_balance", LEAVE)
    tool_record.remember_employee_record("assets_get_assigned", EQUIPMENT)

    assert [record.model_dump() for record in tool_record.leave] == [LEAVE]
    assert [record.model_dump() for record in tool_record.equipment] == [EQUIPMENT]


def test_the_same_record_is_kept_once():
    tool_record = ToolRecord()
    tool_record.remember_employee_record("leave_get_balance", LEAVE)
    tool_record.remember_employee_record("leave_get_balance", LEAVE)

    assert len(tool_record.leave) == 1


def test_a_record_from_an_unknown_tool_does_not_break_the_reply():
    tool_record = ToolRecord()
    tool_record.remember_employee_record("payslips_get_latest", {"employee_id": "E102"})

    assert tool_record == ToolRecord()
