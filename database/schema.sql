-- CloudDesk: the complete, current Postgres schema (16 tables).
--
-- New database: run this file, then rls_policies.sql, in the Supabase SQL editor or psql.
-- Existing database: run only the files in migrations/ it does not have yet, in order.
-- Changing a table: update backend/app/models/entities.py and this file, and add a migration.

BEGIN;

CREATE TABLE audit_logs (
    id VARCHAR(36) NOT NULL,
    actor VARCHAR(320),
    method VARCHAR(10) NOT NULL,
    path TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    request_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_audit_logs PRIMARY KEY (id)
);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE customers (
    id VARCHAR(36) NOT NULL,
    name VARCHAR(200) NOT NULL,
    email VARCHAR(320) NOT NULL,
    company VARCHAR(200) NOT NULL,
    plan VARCHAR(32) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_customers PRIMARY KEY (id),
    CONSTRAINT uq_customers_email UNIQUE (email),
    CONSTRAINT ck_customers_plan CHECK (plan IN ('free', 'pro', 'business', 'enterprise'))
);

CREATE TABLE incidents (
    id VARCHAR(36) NOT NULL,
    service VARCHAR(100) NOT NULL,
    title VARCHAR(300) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(32) NOT NULL,
    severity VARCHAR(32) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    resolved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_incidents PRIMARY KEY (id),
    CONSTRAINT ck_incidents_incidentstatus CHECK (status IN ('investigating', 'identified', 'monitoring', 'resolved')),
    CONSTRAINT ck_incidents_severity CHECK (severity IN ('low', 'medium', 'high', 'critical'))
);

CREATE INDEX ix_incidents_service ON incidents (service);

CREATE TABLE products (
    id VARCHAR(36) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_products PRIMARY KEY (id),
    CONSTRAINT uq_products_slug UNIQUE (slug)
);

CREATE TABLE profiles (
    id VARCHAR(36) NOT NULL,
    email VARCHAR(320) NOT NULL,
    full_name VARCHAR(200) NOT NULL,
    role VARCHAR(32) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_profiles PRIMARY KEY (id),
    CONSTRAINT uq_profiles_email UNIQUE (email),
    CONSTRAINT ck_profiles_role CHECK (role IN ('viewer', 'agent', 'admin'))
);

CREATE TABLE support_articles (
    id VARCHAR(36) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    title VARCHAR(300) NOT NULL,
    category VARCHAR(32) NOT NULL,
    tags JSON NOT NULL,
    summary TEXT NOT NULL,
    body_markdown TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_support_articles PRIMARY KEY (id),
    CONSTRAINT uq_support_articles_slug UNIQUE (slug),
    CONSTRAINT ck_support_articles_category CHECK (category IN ('login_issue', 'billing', 'api_failure', 'workspace_permissions', 'storage_quota', 'integration', 'feature_request', 'account', 'security', 'other'))
);

CREATE INDEX ix_support_articles_category ON support_articles (category);

CREATE TABLE customer_memory (
    id VARCHAR(36) NOT NULL,
    customer_id VARCHAR(36) NOT NULL,
    note_type VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_customer_memory PRIMARY KEY (id),
    CONSTRAINT fk_customer_memory_customer_id FOREIGN KEY(customer_id) REFERENCES customers (id),
    CONSTRAINT ck_customer_memory_notetype CHECK (note_type IN ('preference', 'past_issue', 'troubleshooting', 'note'))
);

CREATE INDEX ix_customer_memory_customer_id ON customer_memory (customer_id);

CREATE TABLE subscriptions (
    id VARCHAR(36) NOT NULL,
    customer_id VARCHAR(36) NOT NULL,
    status VARCHAR(32) NOT NULL,
    seats_purchased INTEGER NOT NULL,
    seats_used INTEGER NOT NULL,
    price_per_seat_cents INTEGER NOT NULL,
    storage_limit_gb INTEGER NOT NULL,
    renews_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_subscriptions PRIMARY KEY (id),
    CONSTRAINT ck_subscriptions_not_negative CHECK (seats_purchased >= 0 AND seats_used >= 0 AND price_per_seat_cents >= 0 AND storage_limit_gb >= 0),
    CONSTRAINT fk_subscriptions_customer_id FOREIGN KEY(customer_id) REFERENCES customers (id),
    CONSTRAINT ck_subscriptions_subscriptionstatus CHECK (status IN ('trialing', 'active', 'past_due', 'canceled'))
);

CREATE INDEX ix_subscriptions_customer_id ON subscriptions (customer_id);

CREATE TABLE tickets (
    id VARCHAR(36) NOT NULL,
    ticket_number VARCHAR(20) NOT NULL,
    customer_id VARCHAR(36) NOT NULL,
    subject VARCHAR(300) NOT NULL,
    channel VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
    category VARCHAR(32),
    severity VARCHAR(32),
    summary TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_tickets PRIMARY KEY (id),
    CONSTRAINT uq_tickets_ticket_number UNIQUE (ticket_number),
    CONSTRAINT fk_tickets_customer_id FOREIGN KEY(customer_id) REFERENCES customers (id),
    CONSTRAINT ck_tickets_channel CHECK (channel IN ('email', 'chat', 'web', 'api')),
    CONSTRAINT ck_tickets_ticketstatus CHECK (status IN ('new', 'in_progress', 'waiting_on_customer', 'waiting_on_approval', 'escalated', 'resolved', 'closed')),
    CONSTRAINT ck_tickets_category CHECK (category IN ('login_issue', 'billing', 'api_failure', 'workspace_permissions', 'storage_quota', 'integration', 'feature_request', 'account', 'security', 'other')),
    CONSTRAINT ck_tickets_severity CHECK (severity IN ('low', 'medium', 'high', 'critical'))
);

CREATE INDEX ix_tickets_customer_id ON tickets (customer_id);
CREATE INDEX ix_tickets_status ON tickets (status);

CREATE TABLE workspaces (
    id VARCHAR(36) NOT NULL,
    customer_id VARCHAR(36) NOT NULL,
    name VARCHAR(200) NOT NULL,
    storage_used_gb DOUBLE PRECISION NOT NULL,
    member_count INTEGER NOT NULL,
    settings JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_workspaces PRIMARY KEY (id),
    CONSTRAINT fk_workspaces_customer_id FOREIGN KEY(customer_id) REFERENCES customers (id)
);

CREATE INDEX ix_workspaces_customer_id ON workspaces (customer_id);

CREATE TABLE ticket_messages (
    id VARCHAR(36) NOT NULL,
    ticket_id VARCHAR(36) NOT NULL,
    author_type VARCHAR(32) NOT NULL,
    author_name VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ticket_messages PRIMARY KEY (id),
    CONSTRAINT fk_ticket_messages_ticket_id FOREIGN KEY(ticket_id) REFERENCES tickets (id),
    CONSTRAINT ck_ticket_messages_authortype CHECK (author_type IN ('customer', 'agent', 'system'))
);

CREATE INDEX ix_ticket_messages_ticket_id ON ticket_messages (ticket_id);

CREATE TABLE workflow_runs (
    id VARCHAR(36) NOT NULL,
    ticket_id VARCHAR(36) NOT NULL,
    status VARCHAR(32) NOT NULL,
    state JSON NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_workflow_runs PRIMARY KEY (id),
    CONSTRAINT fk_workflow_runs_ticket_id FOREIGN KEY(ticket_id) REFERENCES tickets (id),
    CONSTRAINT ck_workflow_runs_runstatus CHECK (status IN ('running', 'waiting_on_approval', 'completed', 'failed'))
);

CREATE INDEX ix_workflow_runs_ticket_id ON workflow_runs (ticket_id);
CREATE UNIQUE INDEX uq_workflow_runs_active_ticket ON workflow_runs (ticket_id) WHERE status IN ('running', 'waiting_on_approval');

CREATE TABLE approval_requests (
    id VARCHAR(36) NOT NULL,
    workflow_run_id VARCHAR(36) NOT NULL,
    status VARCHAR(32) NOT NULL,
    reason TEXT NOT NULL,
    decided_by_id VARCHAR(36),
    decision_note TEXT,
    decided_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_approval_requests PRIMARY KEY (id),
    CONSTRAINT ck_approval_requests_decision_recorded CHECK ((status = 'pending' AND decided_by_id IS NULL AND decided_at IS NULL) OR (status <> 'pending' AND decided_by_id IS NOT NULL AND decided_at IS NOT NULL)),
    CONSTRAINT fk_approval_requests_workflow_run_id FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id),
    CONSTRAINT ck_approval_requests_approvalstatus CHECK (status IN ('pending', 'approved', 'rejected')),
    CONSTRAINT fk_approval_requests_decided_by_id FOREIGN KEY(decided_by_id) REFERENCES profiles (id)
);

CREATE INDEX ix_approval_requests_status ON approval_requests (status);
CREATE INDEX ix_approval_requests_workflow_run_id ON approval_requests (workflow_run_id);
CREATE UNIQUE INDEX uq_approval_requests_pending_run ON approval_requests (workflow_run_id) WHERE status = 'pending';

CREATE TABLE escalations (
    id VARCHAR(36) NOT NULL,
    ticket_id VARCHAR(36) NOT NULL,
    workflow_run_id VARCHAR(36),
    team VARCHAR(100) NOT NULL,
    reason TEXT NOT NULL,
    severity VARCHAR(32),
    decided_by VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_escalations PRIMARY KEY (id),
    CONSTRAINT fk_escalations_ticket_id FOREIGN KEY(ticket_id) REFERENCES tickets (id),
    CONSTRAINT fk_escalations_workflow_run_id FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id),
    CONSTRAINT ck_escalations_severity CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    CONSTRAINT ck_escalations_decidedby CHECK (decided_by IN ('rule', 'model', 'human')),
    CONSTRAINT ck_escalations_escalationstatus CHECK (status IN ('open', 'closed'))
);

CREATE INDEX ix_escalations_ticket_id ON escalations (ticket_id);
CREATE INDEX ix_escalations_workflow_run_id ON escalations (workflow_run_id);

CREATE TABLE resolution_actions (
    id VARCHAR(36) NOT NULL,
    workflow_run_id VARCHAR(36) NOT NULL,
    position INTEGER NOT NULL,
    tool VARCHAR(100) NOT NULL,
    args JSON NOT NULL,
    requires_approval BOOLEAN NOT NULL,
    status VARCHAR(32) NOT NULL,
    result TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_resolution_actions PRIMARY KEY (id),
    CONSTRAINT uq_resolution_actions_workflow_run_id_position UNIQUE (workflow_run_id, position),
    CONSTRAINT fk_resolution_actions_workflow_run_id FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id),
    CONSTRAINT ck_resolution_actions_actionstatus CHECK (status IN ('planned', 'executed', 'failed', 'rejected'))
);

CREATE TABLE workflow_events (
    id VARCHAR(36) NOT NULL,
    workflow_run_id VARCHAR(36) NOT NULL,
    sequence INTEGER NOT NULL,
    event_type VARCHAR(32) NOT NULL,
    node VARCHAR(100),
    duration_ms INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    estimated_cost_usd DOUBLE PRECISION,
    payload JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_workflow_events PRIMARY KEY (id),
    CONSTRAINT fk_workflow_events_workflow_run_id FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id),
    CONSTRAINT ck_workflow_events_eventtype CHECK (event_type IN ('node_started', 'node_completed', 'tool_called', 'llm_called', 'approval_requested', 'approval_resolved', 'error', 'workflow_completed'))
);

CREATE INDEX ix_workflow_events_workflow_run_id_sequence ON workflow_events (workflow_run_id, sequence);

-- Keeps updated_at correct for changes made outside the application too.
CREATE FUNCTION set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path = ''
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER set_updated_at BEFORE UPDATE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON customers
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON incidents
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON products
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON profiles
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON support_articles
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON customer_memory
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON subscriptions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON tickets
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON workspaces
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON ticket_messages
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON workflow_runs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON approval_requests
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON escalations
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON resolution_actions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER set_updated_at BEFORE UPDATE ON workflow_events
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

COMMIT;
