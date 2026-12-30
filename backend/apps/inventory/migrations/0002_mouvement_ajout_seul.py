"""Mouvements de stock en ajout seul au niveau de la base (RG13).

TRUNCATE n'est pas couvert (voir la migration 0002 de l'audit).
"""

from django.db import migrations

SQL_CREATION = """
CREATE OR REPLACE FUNCTION inventory_mouvement_ajout_seul() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'inventory_mouvementstock est en ajout seul (% interdit)', TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER inventory_mouvement_ajout_seul
    BEFORE UPDATE OR DELETE ON inventory_mouvementstock
    FOR EACH ROW EXECUTE FUNCTION inventory_mouvement_ajout_seul();
"""

SQL_SUPPRESSION = """
DROP TRIGGER IF EXISTS inventory_mouvement_ajout_seul ON inventory_mouvementstock;
DROP FUNCTION IF EXISTS inventory_mouvement_ajout_seul();
"""


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]

    operations = [migrations.RunSQL(SQL_CREATION, SQL_SUPPRESSION)]
