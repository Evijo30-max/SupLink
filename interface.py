"""Panneau de contrôle : lance les scripts du projet en arrière-plan.

Lancement :  double-clic sur « lancer_interface.bat »  (ou  python interface.py)

Depuis cette fenêtre on peut :
  * démarrer / arrêter le serveur (serveur.py) et voir son journal en direct ;
  * ouvrir des clients graphiques (client_graphique.py) ou terminal (client.py) ;
  * lancer les tests réseau (test_clients.py) et charger les données de démo ;
  * ouvrir le guide et la documentation pas à pas.

Chaque script tourne dans son propre processus (module subprocess) : ce sont
bien des programmes séparés qui communiquent par le réseau.
"""
import os
import queue
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox

import config
import reseau
from theme import (C, Bouton, Carte, Champ, appliquer_style, degrade, dessiner_logo, etiquette, police, px,
                   taille_fenetre)

DOSSIER = config.DOSSIER
WINDOWS = os.name == "nt"
SANS_FENETRE = subprocess.CREATE_NO_WINDOW if WINDOWS else 0
NOUVELLE_CONSOLE = subprocess.CREATE_NEW_CONSOLE if WINDOWS else 0


def python_console():
    """python.exe (et non pythonw.exe) : nécessaire pour les scripts qui écrivent dans un terminal."""
    dossier, nom = os.path.split(sys.executable)
    if nom.lower() == "pythonw.exe":
        candidat = os.path.join(dossier, "python.exe")
        if os.path.exists(candidat):
            return candidat
    return sys.executable


def python_fenetre():
    """pythonw.exe : lance un programme graphique sans ouvrir de terminal noir."""
    candidat = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return candidat if WINDOWS and os.path.exists(candidat) else sys.executable


# Version .exe : plus de Python sur le poste, chaque script correspond à un exécutable.
# SupLink_Serveur.exe sait aussi jouer le rôle de client.py, test_clients.py et donnees_demo.py.
SERVEUR_EXE = os.path.join(DOSSIER, "SupLink_Serveur.exe")
CLIENT_EXE = os.path.join(DOSSIER, "SupLink_Client.exe")
EQUIVALENTS_EXE = {
    "serveur.py": [SERVEUR_EXE],
    "client_graphique.py": [CLIENT_EXE],
    "client.py": [SERVEUR_EXE, "--client"],
    "test_clients.py": [SERVEUR_EXE, "--tests"],
    "donnees_demo.py": [SERVEUR_EXE, "--demo"],
}


def commande(script, *arguments, fenetre=False):
    """La ligne de commande qui lance un script : « python script.py … » ou l'exécutable équivalent."""
    if config.EXECUTABLE:
        return [*EQUIVALENTS_EXE[script], *arguments]
    return [python_fenetre() if fenetre else python_console(), script, *arguments]


def texte_commande(ligne):
    """Version lisible pour le journal : « python serveur.py » ou « SupLink_Serveur.exe »."""
    noms = [os.path.splitext(os.path.basename(ligne[0]))[0].replace("pythonw", "python")] + list(ligne[1:])
    if config.EXECUTABLE:
        noms[0] += ".exe"
    return " ".join(noms)


def port_occupe(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def processus_sur_port(port):
    """Numéro (PID) du programme qui écoute sur ce port TCP, lu avec « netstat -ano »."""
    try:
        sortie = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                                errors="ignore", creationflags=SANS_FENETRE).stdout
    except OSError:
        return None
    for ligne in sortie.splitlines():
        champs = ligne.split()
        # ex. :  TCP    0.0.0.0:5000    0.0.0.0:0    LISTENING    28976
        if len(champs) >= 5 and champs[1].endswith(f":{port}") and champs[3] in ("LISTENING", "ECOUTE"):
            return int(champs[4])
    return None


def arreter_processus(pid):
    """Arrête un programme ET les programmes qu'il a lancés (option /T de taskkill).

    Important pour les .exe « un seul fichier » : SupLink_Serveur.exe démarre en fait
    deux processus (un qui décompresse, un qui exécute le serveur). Arrêter seulement
    le premier laisserait le second tourner, caché, en bloquant le port 5000.
    """
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=SANS_FENETRE)
    else:
        os.kill(pid, 15)


class PanneauControle(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{config.NOM_APP} · Panneau de contrôle")
        appliquer_style(self)
        taille_fenetre(self, 1200, 800)
        self.minsize(px(1000), px(640))
        self.ip = reseau.ip_locale()
        self.serveur = None          # processus serveur.py lancé par ce panneau
        self.taches = []             # tests / données de démo en cours
        self.file = queue.Queue()    # lignes de texte venant des processus
        self.nb_clients = 0
        self.construire()
        self.after(100, self.lire_file)
        self.after(300, self.verifier_etat)
        self.protocol("WM_DELETE_WINDOW", self.quitter)

    # ---- Construction ----------------------------------------------------

    def construire(self):
        bandeau = tk.Canvas(self, height=px(150), highlightthickness=0, bg=C["accent"])
        bandeau.pack(fill="x")
        bandeau.bind("<Configure>", lambda e: self.dessiner_bandeau(bandeau, e.width, e.height))

        corps = tk.Frame(self, bg=C["fond"], padx=px(26), pady=px(20))
        corps.pack(fill="both", expand=True)
        cartes = tk.Frame(corps, bg=C["fond"])
        cartes.pack(fill="x")
        for i in range(3):
            cartes.columnconfigure(i, weight=1, uniform="cartes")

        # --- Serveur
        carte = self.carte(cartes, 0, "🗄", "Serveur", "serveur.py · TCP 5000 + UDP", C["accent"])
        ligne = tk.Frame(carte, bg=C["carte"])
        ligne.pack(fill="x", pady=(px(14), px(14)))
        self.voyant = tk.Canvas(ligne, width=px(18), height=px(18), bg=C["carte"], highlightthickness=0)
        self.voyant.pack(side="left")
        self.texte_etat = etiquette(ligne, "Arrêté", 13, "bold")
        self.texte_etat.pack(side="left", padx=px(8))
        self.detail_etat = etiquette(carte, "Cliquez sur Démarrer pour lancer le serveur.", 9, couleur=C["doux"])
        self.detail_etat.pack(anchor="w", pady=(0, px(12)))
        boutons = tk.Frame(carte, bg=C["carte"])
        boutons.pack(fill="x")
        self.b_demarrer = Bouton(boutons, "Démarrer", self.demarrer_serveur, "succes", "▶")
        self.b_demarrer.pack(side="left", fill="x", expand=True)
        self.b_arreter = Bouton(boutons, "Arrêter", self.arreter_serveur, "secondaire", "■")
        self.b_arreter.pack(side="left", fill="x", expand=True, padx=(px(8), 0))

        # --- Clients
        carte = self.carte(cartes, 1, "💻", "Clients", "client_graphique.py · client.py", C["violet"])
        etiquette(carte, "ADRESSE DU SERVEUR À JOINDRE", 8, "bold", C["doux"]).pack(anchor="w", pady=(px(14), px(4)))
        self.hote = tk.StringVar(value="127.0.0.1")
        Champ(carte, self.hote, largeur=20).pack(fill="x", ipady=px(6))
        Bouton(carte, "Ouvrir un client graphique", self.ouvrir_client_graphique, "primaire", "✦").pack(
            fill="x", pady=(px(12), px(6)))
        Bouton(carte, "Ouvrir un client terminal", self.ouvrir_client_terminal, "secondaire", ">_").pack(fill="x")

        # --- Outils
        carte = self.carte(cartes, 2, "🧰", "Outils", "tests, démo, documentation", C["rose"])
        tk.Frame(carte, bg=C["carte"], height=px(10)).pack()
        for texte, action, variante, icone in (
                ("Lancer les tests réseau", self.lancer_tests, "primaire", "🧪"),
                ("Charger les données de démo", self.donnees_demo, "secondaire", "📦"),
                ("Documentation pas à pas (PDF)", lambda: self.ouvrir("Documentation_application.pdf"),
                 "secondaire", "📘"),
                ("Ouvrir le dossier du projet", lambda: self.ouvrir("."), "secondaire", "📁")):
            Bouton(carte, texte, action, variante, icone).pack(fill="x", pady=px(3))

        # --- Journal
        console = Carte(corps, padding=0)
        console.pack(fill="both", expand=True, pady=(px(18), 0))
        entete = tk.Frame(console, bg="#111827", padx=px(14), pady=px(8))
        entete.pack(fill="x")
        for couleur in ("#ef4444", "#f59e0b", "#10b981"):
            d = px(12)
            pastille = tk.Canvas(entete, width=d, height=d, bg="#111827", highlightthickness=0)
            pastille.create_oval(1, 1, d - 1, d - 1, fill=couleur, outline="")
            pastille.pack(side="left", padx=(0, px(6)))
        etiquette(entete, "  Journal en direct — sortie des scripts", 9, "bold", "#9ca3af").pack(side="left")
        effacer = etiquette(entete, "Effacer", 9, couleur="#9ca3af", cursor="hand2")
        effacer.pack(side="right")
        effacer.bind("<Button-1>", lambda e: self.journal.delete("1.0", "end"))
        zone = tk.Frame(console, bg="#0b1120")
        zone.pack(fill="both", expand=True)
        self.journal = tk.Text(zone, wrap="word", font=("Cascadia Mono", 9), bg="#0b1120", fg="#cbd5e1",
                               insertbackground="white", relief="flat", padx=px(14), pady=px(10), borderwidth=0)
        defil = tk.Scrollbar(zone, command=self.journal.yview, width=px(10))
        self.journal.configure(yscrollcommand=defil.set)
        defil.pack(side="right", fill="y")
        self.journal.pack(fill="both", expand=True)
        for tag, couleur in (("alerte", "#f87171"), ("ok", "#4ade80"), ("info", "#60a5fa"),
                             ("titre", "#fbbf24"), ("doux", "#64748b")):
            self.journal.tag_configure(tag, foreground=couleur)
        self.ecrire("Bienvenue ! 1) Démarrez le serveur  2) Ouvrez un ou plusieurs clients.\n", "titre")

    def carte(self, parent, colonne, icone, titre, sous_titre, couleur):
        carte = Carte(parent, padding=18)
        carte.grid(row=0, column=colonne, sticky="nsew", padx=(0 if colonne == 0 else px(16), 0))
        tk.Frame(carte, bg=couleur, height=px(4)).place(relx=0, rely=0, relwidth=1)
        haut = tk.Frame(carte, bg=C["carte"])
        haut.pack(fill="x")
        d = px(44)
        pastille = tk.Canvas(haut, width=d, height=d, bg=C["carte"], highlightthickness=0)
        pastille.create_oval(0, 0, d, d, fill=couleur, outline="")
        pastille.create_text(d / 2, d / 2, text=icone, font=police(16), fill="white")
        pastille.pack(side="left")
        textes = tk.Frame(haut, bg=C["carte"])
        textes.pack(side="left", padx=px(12))
        etiquette(textes, titre, 14, "bold").pack(anchor="w")
        etiquette(textes, sous_titre, 9, couleur=C["doux"]).pack(anchor="w")
        return carte

    def dessiner_bandeau(self, t, l, h):
        degrade(t, l, h, [C["marque_sombre"], C["accent"], C["violet"], C["rose"]])
        t.delete("deco")
        pas, d = px(55), px(10)
        for i in range(int(l * 0.4 // pas)):   # petits « paquets réseau » décoratifs
            x = l * 0.58 + i * pas
            y = px(30) + (i % 3) * px(38)
            t.create_oval(x, y, x + d, y + d, fill="#fde68a", outline="", tags="deco")
            if i:
                t.create_line(x - pas + d / 2, px(30) + ((i - 1) % 3) * px(38) + d / 2, x + d / 2, y + d / 2,
                              fill="#fcd34d", dash=(4, 4), tags="deco")
        dessiner_logo(t, px(30), px(26), px(72), texte=True, tags="deco", contour="#fde68a")
        g = px(122)
        t.create_text(g, px(46), text=f"{config.NOM_APP}  ·  Panneau de contrôle", anchor="w", fill="white",
                      font=police(22, "bold"), tags="deco")
        t.create_text(g, px(84), text="Lancez le serveur et les clients d'un clic : chaque bouton exécute un "
                                   "script Python dans son propre processus.", anchor="w", fill="#fef3c7",
                      font=police(10), tags="deco")
        t.create_text(g, px(116), text=f"{config.ECOLE}    ·    IP de ce poste : {self.ip}    ·    Port TCP {config.PORT_TCP}    ·    "
                                    + ("Version exécutable (.exe)" if config.EXECUTABLE
                                       else f"Python {sys.version.split()[0]}"), anchor="w", fill="#fde68a",
                      font=police(9, "bold"), tags="deco")

    # ---- Journal ---------------------------------------------------------

    def ecrire(self, texte, tag=None):
        if tag is None:
            haut = texte.upper()
            if any(m in haut for m in ("ALERTE", "[ECHEC]", "ERREUR", "TRACEBACK", "ÉCHEC")):
                tag = "alerte"
            elif "[OK]" in texte or "connecté" in texte or "prêtes" in texte:
                tag = "ok"
            elif any(m in texte for m in ("Nouvel appareil", "Scan", "Connexion TCP", "Déconnexion")):
                tag = "info"
        visible = self.journal.yview()[1] > 0.98
        self.journal.insert("end", texte, tag)
        if visible:
            self.journal.see("end")

    def lire_sortie(self, processus, prefixe):
        """Thread : lit la sortie d'un processus ligne par ligne et la passe à la fenêtre."""
        for ligne in processus.stdout:
            self.file.put(prefixe + ligne)
        processus.wait()

    def lire_file(self):
        try:
            while True:
                self.ecrire(self.file.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self.lire_file)

    def lancer(self, script, *arguments, prefixe=""):
        """Lance un script Python en arrière-plan en récupérant sa sortie."""
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        processus = subprocess.Popen(
            commande(script, *arguments), cwd=DOSSIER, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", creationflags=SANS_FENETRE)
        threading.Thread(target=self.lire_sortie, args=(processus, prefixe), daemon=True).start()
        return processus

    # ---- Serveur ---------------------------------------------------------

    def serveur_actif(self):
        return self.serveur is not None and self.serveur.poll() is None

    def demarrer_serveur(self):
        if self.serveur_actif():
            return
        if port_occupe(config.PORT_TCP):
            messagebox.showwarning("Serveur", f"Un serveur tourne déjà sur le port {config.PORT_TCP} "
                                              "(lancé depuis une autre fenêtre).", parent=self)
            return
        self.ecrire(f"\n━━━ Démarrage du serveur : {texte_commande(commande('serveur.py'))} ━━━\n", "titre")
        self.serveur = self.lancer("serveur.py")
        self.verifier_etat()

    def arreter_serveur(self):
        if self.serveur_actif():
            self.ecrire("━━━ Arrêt du serveur ━━━\n", "titre")
            arreter_processus(self.serveur.pid)
            try:
                self.serveur.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.serveur.kill()
        elif port_occupe(config.PORT_TCP):
            # Serveur lancé ailleurs (autre fenêtre, double-clic sur le .exe…) : on cherche qui tient le port.
            pid = processus_sur_port(config.PORT_TCP)
            if pid is None:
                messagebox.showinfo("Serveur", "Impossible de trouver le programme qui utilise le port "
                                    f"{config.PORT_TCP}. Fermez la fenêtre du serveur.", parent=self)
            elif messagebox.askyesno("Arrêter le serveur", f"Un serveur lancé ailleurs (processus n° {pid}) "
                                     f"utilise le port {config.PORT_TCP}.\nL'arrêter ? Les clients connectés "
                                     "seront déconnectés.", parent=self):
                self.ecrire(f"━━━ Arrêt du serveur lancé ailleurs (processus {pid}) ━━━\n", "titre")
                arreter_processus(pid)
                self.after(800, self.verifier_etat)
        self.verifier_etat()

    def voyant_couleur(self, couleur):
        self.voyant.delete("all")
        d = px(18)
        self.voyant.create_oval(1, 1, d - 1, d - 1, fill=couleur, outline="")
        self.voyant.create_oval(d * .3, d * .3, d * .7, d * .7, fill="white", outline="")

    def verifier_etat(self):
        if self.serveur_actif():
            self.voyant_couleur(C["succes"])
            self.texte_etat.config(text="En marche", fg=C["succes"])
            self.detail_etat.config(text=f"Les clients se connectent à {self.ip} port {config.PORT_TCP}")
            self.b_demarrer.activer(False)
            self.b_arreter.activer(True)
        elif port_occupe(config.PORT_TCP):
            self.voyant_couleur(C["alerte"])
            self.texte_etat.config(text="En marche (lancé ailleurs)", fg=C["alerte"])
            self.detail_etat.config(text="Un serveur tourne dans une autre fenêtre (Arrêter pour le fermer).")
            self.b_demarrer.activer(False)
            self.b_arreter.activer(True)
        else:
            self.voyant_couleur(C["danger"])
            self.texte_etat.config(text="Arrêté", fg=C["danger"])
            self.detail_etat.config(text="Cliquez sur Démarrer pour lancer le serveur.")
            self.b_demarrer.activer(True)
            self.b_arreter.activer(False)
        if not getattr(self, "_suivi", False):
            self._suivi = True
            self.after(2000, self._relancer_suivi)

    def _relancer_suivi(self):
        self._suivi = False
        self.verifier_etat()

    # ---- Clients et outils -------------------------------------------------

    def ouvrir_client_graphique(self):
        hote = self.hote.get().strip() or "127.0.0.1"
        ligne = commande("client_graphique.py", hote, fenetre=True)
        subprocess.Popen(ligne, cwd=DOSSIER)
        self.nb_clients += 1
        self.ecrire(f"✦ Client graphique n°{self.nb_clients} ouvert → {texte_commande(ligne)}\n", "info")

    def ouvrir_client_terminal(self):
        hote = self.hote.get().strip() or "127.0.0.1"
        ligne = commande("client.py", hote)
        subprocess.Popen(ligne, cwd=DOSSIER, creationflags=NOUVELLE_CONSOLE)
        self.ecrire(f">_ Client terminal ouvert → {texte_commande(ligne)}\n", "info")

    def lancer_tests(self):
        if not (self.serveur_actif() or port_occupe(config.PORT_TCP)):
            messagebox.showinfo("Tests", "Démarrez d'abord le serveur.", parent=self)
            return
        self.ecrire(f"\n━━━ Tests réseau : {texte_commande(commande('test_clients.py'))} ━━━\n", "titre")
        self.taches.append(self.lancer("test_clients.py", self.hote.get().strip() or "127.0.0.1", "10",
                                       prefixe="[tests] "))

    def donnees_demo(self):
        self.ecrire(f"\n━━━ Données de démonstration : {texte_commande(commande('donnees_demo.py'))} ━━━\n", "titre")
        self.taches.append(self.lancer("donnees_demo.py", prefixe="[démo] "))

    def ouvrir(self, chemin):
        cible = os.path.join(DOSSIER, chemin)
        if not os.path.exists(cible):
            messagebox.showinfo("Introuvable", f"{chemin} n'existe pas encore.", parent=self)
            return
        if WINDOWS:
            os.startfile(cible)
        else:
            subprocess.Popen(["xdg-open", cible])

    def quitter(self):
        if self.serveur_actif():
            reponse = messagebox.askyesnocancel(
                "Quitter", "Le serveur tourne encore.\n\nOui : arrêter le serveur et quitter\n"
                           "Non : quitter en laissant le serveur tourner (sans fenêtre ; pour l'arrêter "
                           "plus tard, rouvrez le panneau et cliquez sur Arrêter)", parent=self)
            if reponse is None:
                return
            if reponse:
                self.arreter_serveur()
        for tache in self.taches:
            if tache.poll() is None:
                arreter_processus(tache.pid)
        self.destroy()


if __name__ == "__main__":
    PanneauControle().mainloop()
