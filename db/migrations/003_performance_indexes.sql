
CREATE INDEX IF NOT EXISTS idx_classes_starts_at ON classes (starts_at);

CREATE INDEX IF NOT EXISTS idx_memberships_end_date ON memberships (end_date);

CREATE INDEX IF NOT EXISTS idx_payments_paid_at ON payments (paid_at) INCLUDE (method, amount);