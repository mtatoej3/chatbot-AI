-- Immutabilità a due livelli (§7): l'API rifiuta i campi con 422 e il database
-- impedisce comunque di alterarli, anche in caso di bug o accesso diretto.
-- Applicato dalla migrazione alembic/versions/0001_initial.py.

CREATE OR REPLACE FUNCTION documents.protect_system_fields() RETURNS trigger AS $$
BEGIN
  IF NEW.uploaded_by IS DISTINCT FROM OLD.uploaded_by
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'uploaded_by e created_at non sono modificabili';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_protect_system_fields ON documents.documents;
CREATE TRIGGER trg_protect_system_fields
BEFORE UPDATE ON documents.documents
FOR EACH ROW EXECUTE FUNCTION documents.protect_system_fields();
