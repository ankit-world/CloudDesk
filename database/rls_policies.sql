-- CloudDesk: row level security. Run after schema.sql.
--
-- There are no policies on purpose: with RLS on and no policy, the browser's roles (anon and
-- authenticated) can read and write nothing. All access goes through the backend, which checks
-- roles and writes the audit log. It connects as the table owner or service_role; neither is
-- restricted by RLS. Never use FORCE ROW LEVEL SECURITY here: it would lock the owner out.

BEGIN;

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE support_articles ENABLE ROW LEVEL SECURITY;
ALTER TABLE customer_memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE escalations ENABLE ROW LEVEL SECURITY;
ALTER TABLE resolution_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow_events ENABLE ROW LEVEL SECURITY;

-- Supabase can grant table access to its API roles by default, so remove it as well.
-- Plain Postgres does not have these roles, and skips them.
DO $$
DECLARE
    table_name text;
    role_name text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'audit_logs',
        'customers',
        'incidents',
        'products',
        'profiles',
        'support_articles',
        'customer_memory',
        'subscriptions',
        'tickets',
        'workspaces',
        'ticket_messages',
        'workflow_runs',
        'approval_requests',
        'escalations',
        'resolution_actions',
        'workflow_events'
    ] LOOP
        FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = role_name) THEN
                EXECUTE format('REVOKE ALL ON TABLE %I FROM %I', table_name, role_name);
            END IF;
        END LOOP;
        IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'service_role') THEN
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE %I TO service_role', table_name
            );
        END IF;
    END LOOP;
END;
$$;

COMMIT;
