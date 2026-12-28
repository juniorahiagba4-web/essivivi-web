"""Journal d'audit en ajout seul au niveau de la base (UPDATE et DELETE refusés).

TRUNCATE n'est pas couvert par un trigger (utilisé par les tests transactionnels) :
en production, le rôle applicatif n'est pas propriétaire des tables
(voir docs/deploiement.md).
"""

from django.db import migrations

SQL_CREATION = """
CREATE OR REPLACE FUNCTION audit_journal_ajout_seul() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_journalaudit est en ajout seul (% interdit)', TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_journal_ajout_seul
    BEFORE UPDATE OR DELETE ON audit_journalaudit
    FOR EACH ROW EXECUTE FUNCTION audit_journal_ajout_seul();
"""

SQL_SUPPRESSION = """
DROP TRIGGER IF EXISTS audit_journal_ajout_seul ON audit_journalaudit;
DROP FUNCTION IF EXISTS audit_journal_ajout_seul();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [migrations.RunSQL(SQL_CREATION, SQL_SUPPRESSION)]
