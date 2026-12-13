"""Remplit la base avec des données d'exemple pour la démonstration.

    python donnees_demo.py

Peut être lancé plusieurs fois : ce qui existe déjà n'est pas recréé.
Les mots de passe des comptes de démonstration (config.COMPTES_DEMO) sont remis
à leur valeur, ce qui met aussi à jour une ancienne base aux mots de passe faibles.
"""
import config
import database as bd
import protocole

SERVICES = [
    ("Scolarité", "Bâtiment A"),
    ("Service informatique", "Bâtiment B"),
    ("Comptabilité", "Bâtiment A"),
    ("Bibliothèque", "Bâtiment C"),
]

# nom affiché et service de chaque compte de démonstration (mots de passe : config.COMPTES_DEMO)
PROFILS = {
    "admin": ("Administrateur", None),
    "chef_scol": ("Chef Scolarité", "Scolarité"),
    "chef_info": ("Chef Informatique", "Service informatique"),
    "maint": ("Équipe Maintenance", None),
}

# type, marque, numéro de série, service, date, ip, mac
EQUIPEMENTS = [
    ("Ordinateur", "Dell OptiPlex 7090", "DL-0001", "Scolarité", "2023-09-01", None, None),
    ("Ordinateur", "Dell OptiPlex 7090", "DL-0002", "Scolarité", "2023-09-01", None, None),
    ("Imprimante", "HP LaserJet Pro M404", "HP-0101", "Scolarité", "2022-03-15", None, None),
    ("Serveur", "Serveur central (cette machine)", "SRV-0001", "Service informatique", "2024-01-10", "127.0.0.1", None),
    ("Switch", "Cisco Catalyst 2960", "CS-0201", "Service informatique", "2021-06-20", None, None),
    ("Ordinateur", "Lenovo ThinkCentre", "LN-0301", "Comptabilité", "2024-02-05", None, None),
    ("Imprimante", "Canon i-SENSYS", "CN-0302", "Comptabilité", "2023-11-12", None, None),
    ("Ordinateur", "HP ProDesk 400", "HP-0401", "Bibliothèque", "2022-10-03", None, None),
]


def id_service(nom):
    return bd.lire_un("SELECT id FROM service WHERE nom = ?", (nom,))["id"]


def main():
    bd.init_bd()
    for nom, localisation in SERVICES:
        bd.executer("INSERT OR IGNORE INTO service (nom, localisation) VALUES (?, ?)", (nom, localisation))

    for login, mdp, role in config.COMPTES_DEMO:
        assert protocole.probleme_mot_de_passe(mdp) is None, f"mot de passe de démo trop faible : {login}"
        nom, service = PROFILS[login]
        if bd.lire_un("SELECT 1 FROM utilisateur WHERE login = ?", (login,)) is None:
            bd.executer(
                "INSERT INTO utilisateur (nom, login, mot_de_passe, role, service_id) VALUES (?, ?, ?, ?, ?)",
                (nom, login, bd.hacher_mdp(mdp), role, id_service(service) if service else None))
        else:
            bd.executer("UPDATE utilisateur SET mot_de_passe = ? WHERE login = ?", (bd.hacher_mdp(mdp), login))

    for type_, marque, serie, service, date, ip, mac in EQUIPEMENTS:
        if bd.lire_un("SELECT 1 FROM equipement WHERE numero_serie = ?", (serie,)) is None:
            bd.executer(
                "INSERT INTO equipement (type, marque, numero_serie, service_id, date_acquisition, "
                "adresse_ip, adresse_mac, supervise) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (type_, marque, serie, id_service(service), date, ip, mac, 1 if ip else 0))

    total = bd.lire_un("SELECT COUNT(*) AS n FROM equipement")["n"]
    print(f"Données de démonstration prêtes : {len(SERVICES)} services, {total} équipements.")
    print("Comptes : " + ", ".join(f"{login} / {mdp}" for login, mdp, _ in config.COMPTES_DEMO))


if __name__ == "__main__":
    main()
