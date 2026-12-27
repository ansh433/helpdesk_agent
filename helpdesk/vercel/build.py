"""Prepare the database before each deployment, like the one-time services in docker-compose.yml."""

from helpdesk.consistency_check.__main__ import main as check_consistency
from helpdesk.database_setup.__main__ import main as set_up_database
from helpdesk.policy_search.index import main as index_policies
from helpdesk.vercel.settings import apply_shared_settings

if __name__ == "__main__":
    apply_shared_settings()
    set_up_database()
    check_consistency()
    index_policies()
