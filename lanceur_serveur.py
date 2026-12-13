"""Point d'entrée de SupLink_Serveur.exe (version exécutable, sans Python installé).

    SupLink_Serveur.exe                  → le serveur            (= python serveur.py)
    SupLink_Serveur.exe --client  [ip]   → le client terminal    (= python client.py [ip])
    SupLink_Serveur.exe --tests   [ip n] → les tests réseau      (= python test_clients.py [ip n])
    SupLink_Serveur.exe --demo           → les données de démo   (= python donnees_demo.py)

Un seul exécutable « console » regroupe ces scripts : ce sont tous des programmes
texte, et le panneau de contrôle n'a ainsi besoin que de deux exécutables à côté de lui.

Pour ARRÊTER le serveur : Ctrl+C dans sa fenêtre, ou fermer la fenêtre, ou le bouton
« Arrêter » du panneau de contrôle.
"""
import runpy
import sys

MODES = {"--client": "client", "--tests": "test_clients", "--demo": "donnees_demo"}


def lance_par_double_clic():
    """Vrai si le programme a sa propre fenêtre de console (double-clic), faux s'il est lancé
    par le panneau de contrôle (qui lit sa sortie et ne lui donne pas de clavier)."""
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except (OSError, ValueError):
        return False


def main():
    # Affichage immédiat, ligne par ligne, en UTF-8 (le panneau lit cette sortie en direct).
    for flux in (sys.stdout, sys.stderr):
        if flux is not None:
            flux.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    module = "serveur"
    if len(sys.argv) > 1 and sys.argv[1] in MODES:
        module = MODES[sys.argv.pop(1)]
    if module == "serveur" and lance_par_double_clic():
        print("SupLink — serveur. Pour l'arrêter : Ctrl+C, ou fermez cette fenêtre.\n")
    code = 0
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except KeyboardInterrupt:
        pass
    except Exception:
        import traceback
        traceback.print_exc()
        code = 1
    # Sans cette pause, la fenêtre se fermerait aussitôt et on ne pourrait pas lire le message d'erreur.
    if code != 0 and lance_par_double_clic():
        try:
            input("\nAppuyez sur Entrée pour fermer cette fenêtre…")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(code)


if __name__ == "__main__":
    main()
