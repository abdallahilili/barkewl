from django.db import migrations, models

TOUT = {
    "tableau_de_bord": "gerer", "ventes": "gerer", "stock_etat": "gerer", "stock_gestion": "gerer",
    "transferts": "gerer", "medicaments": "gerer", "lots": "gerer", "achats": "gerer", "caisse": "gerer",
    "versements": "gerer", "depenses": "gerer", "facturation": "gerer", "rapports": "gerer",
    "administration": "gerer", "prix_achat": True, "approbation": True, "voir_tout": True,
}

# Droits d'origine des quatre rôles (copie figée : une migration ne doit pas dépendre du code qui évolue).
ROLES_SYSTEME = [
    ("ADMIN", "Propriétaire", "Voit et fait tout : argent, prix, personnel.", TOUT),
    ("PHARMACIEN", "Pharmacien",
     "Vend, gère le stock et approuve les annulations. Ne voit pas vos marges et ne change pas les prix.", {
         "tableau_de_bord": "voir", "ventes": "gerer", "stock_etat": "voir", "stock_gestion": "gerer",
         "transferts": "gerer", "medicaments": "voir", "lots": "gerer", "caisse": "gerer", "facturation": "gerer",
         "approbation": True, "voir_tout": True}),
    ("CAISSIER", "Vendeur", "Vend et encaisse, rien d'autre.", {
        "tableau_de_bord": "voir", "ventes": "gerer", "stock_etat": "voir", "caisse": "gerer", "facturation": "gerer"}),
    ("MAGASINIER", "Magasinier", "Reçoit les marchandises, fait les inventaires, retire les produits périmés.", {
        "tableau_de_bord": "voir", "stock_etat": "voir", "stock_gestion": "gerer", "transferts": "gerer",
        "medicaments": "voir", "lots": "gerer", "facturation": "gerer", "prix_achat": True, "voir_tout": True}),
]


def creer_roles_systeme(apps, schema_editor):
    Role = apps.get_model("utilisateurs", "Role")
    for code, nom, description, permissions in ROLES_SYSTEME:
        Role.objects.get_or_create(code=code, defaults={
            "nom": nom, "description": description, "permissions": permissions, "systeme": True})


class Migration(migrations.Migration):

    dependencies = [
        ('utilisateurs', '0002_roles_approbation'),
    ]

    operations = [
        migrations.CreateModel(
            name='Role',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=20, unique=True)),
                ('nom', models.CharField(max_length=60, unique=True)),
                ('description', models.CharField(blank=True, max_length=255)),
                ('permissions', models.JSONField(blank=True, default=dict)),
                ('systeme', models.BooleanField(default=False)),
                ('date_creation', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'db_table': 'roles',
                'ordering': ['-systeme', 'nom'],
            },
        ),
        migrations.AlterField(
            model_name='utilisateur',
            name='role',
            field=models.CharField(default='CAISSIER', max_length=20),
        ),
        migrations.RunPython(creer_roles_systeme, migrations.RunPython.noop),
    ]
