"""Construit les 3 exécutables Windows dans le dossier « executables ».

    python construire_executables.py

Il faut PyInstaller (installé automatiquement s'il manque) :
    python -m pip install pyinstaller

Résultat (dossier executables/) :
  SupLink_Panneau.exe   le panneau de contrôle (lance les deux autres)
  SupLink_Serveur.exe   le serveur (+ client terminal, tests, démo)
  SupLink_Client.exe    le client graphique : ce seul fichier suffit sur un poste client
  manuf                 la liste des fabricants, lue par le serveur
  allocation.db         copie de la base (si elle existe)
  Documentation_application.pdf
"""
import os
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "executables")
TRAVAIL = os.path.join(ICI, "build")

EXECUTABLES = [
    # nom, script de départ, fenêtre (True) ou console (False), modules lancés indirectement
    ("SupLink_Client", "client_graphique.py", True, []),
    ("SupLink_Serveur", "lanceur_serveur.py", False, ["serveur", "client", "test_clients", "donnees_demo"]),
    ("SupLink_Panneau", "interface.py", True, []),
]


def verifier_pyinstaller():
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Installation de PyInstaller…")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])


def creer_icone():
    """Le logo SupLink en .ico (icône des .exe) et en .png (icône des fenêtres)."""
    try:
        import creer_logo
        creer_logo.main()
    except ImportError:   # Pillow absent : on garde les fichiers déjà présents
        pass
    icone = os.path.join(ICI, "logo_suplink.ico")
    return icone if os.path.exists(icone) else None


def construire(nom, script, fenetre, modules, icone):
    print(f"\n=== {nom}.exe  ←  {script} ===")
    commande = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
                "--name", nom, "--distpath", SORTIE, "--workpath", TRAVAIL, "--specpath", TRAVAIL,
                "--paths", ICI, "--log-level", "WARN",
                "--windowed" if fenetre else "--console"]
    for m in modules:
        commande += ["--hidden-import", m]
    if icone:
        commande += ["--icon", icone]
    png = os.path.join(ICI, "logo_suplink.png")
    if os.path.exists(png):   # livré dans l'exe, retrouvé par config.ressource()
        commande += ["--add-data", f"{png}{os.pathsep}."]
    subprocess.check_call(commande + [os.path.join(ICI, script)], cwd=ICI)


def main():
    verifier_pyinstaller()
    os.makedirs(SORTIE, exist_ok=True)
    os.makedirs(TRAVAIL, exist_ok=True)
    icone = creer_icone()
    for ancien in ("Client_SupPTIC.exe", "Serveur_SupPTIC.exe", "Panneau_SupPTIC.exe"):   # anciens noms
        if os.path.exists(os.path.join(SORTIE, ancien)):
            os.remove(os.path.join(SORTIE, ancien))
    for nom, script, fenetre, modules in EXECUTABLES:
        construire(nom, script, fenetre, modules, icone)
    for fichier in ("manuf", "Documentation_application.pdf"):
        if os.path.exists(os.path.join(ICI, fichier)):
            shutil.copy2(os.path.join(ICI, fichier), SORTIE)
    # La base n'est copiée que la première fois : on ne remplace pas les données du dossier executables.
    if os.path.exists(os.path.join(ICI, "allocation.db")) and not os.path.exists(os.path.join(SORTIE, "allocation.db")):
        shutil.copy2(os.path.join(ICI, "allocation.db"), SORTIE)
    shutil.rmtree(TRAVAIL, ignore_errors=True)
    print("\nTerminé. Exécutables dans :", SORTIE)
    for f in sorted(os.listdir(SORTIE)):
        print(f"  {f:34} {os.path.getsize(os.path.join(SORTIE, f)) / 1e6:6.1f} Mo")


if __name__ == "__main__":
    main()
