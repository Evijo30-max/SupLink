"""Client graphique moderne (Tkinter) : même protocole TCP/UDP que client.py.

Lancement :  python client_graphique.py [ip_du_serveur]

Point réseau important : chaque échange avec le serveur se fait dans un
thread, pour que la fenêtre ne se fige jamais (un SCAN prend quelques
secondes). Le résultat revient au thread graphique par une file (queue),
car Tkinter ne doit être manipulé que depuis son propre thread.
"""
import queue
import sys
import threading
import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

import config
import protocole
from client import ClientReseau, EcouteurAlertes, chercher_serveurs
from theme import (C, Bouton, Carte, Champ, Notifications, appliquer_style, avatar, centrer,
                   degrade, dessiner_logo, etiquette, police, px, rectangle_arrondi, rendre_cliquable,
                   taille_fenetre)
from theme import logo as dessin_logo

ADMIN, CHEF, MAINT = "administrateur", "chef_service", "maintenance"
LIBELLES_ROLES = {ADMIN: "Administrateur", CHEF: "Chef de service", MAINT: "Maintenance"}
COULEURS_ROLES = {ADMIN: C["accent"], CHEF: C["succes"], MAINT: C["alerte"]}
ETATS = ["fonctionnel", "en panne", "en maintenance", "hors ligne"]
TYPES = ["Ordinateur", "Imprimante", "Serveur", "Switch", "Routeur", "Point d'accès", "Vidéoprojecteur"]

COULEURS_ETAT = {"en_panne": C["danger_clair"], "hors_ligne": C["alerte_clair"],
                 "en_maintenance": C["info_clair"]}
COULEURS_URGENCE = {"urgente": C["danger_clair"], "moyenne": C["alerte_clair"]}
# Tk n'affiche pas les émojis en couleur : on utilise des symboles + la couleur de la ligne.
PASTILLES_ETAT = {"fonctionnel": "✔", "en panne": "✖", "en maintenance": "⚙", "hors ligne": "⚠"}
PASTILLES_URGENCE = {"urgente": "▲▲▲", "moyenne": "▲▲", "faible": "▲"}
FILTRES_ETAT = {"Tous les états": None, "Fonctionnels": {"fonctionnel"},
                "En panne ou en maintenance": {"en panne", "en maintenance"}, "Hors ligne": {"hors ligne"}}


# =======================================================================
#  Composants
# =======================================================================

class Formulaire(tk.Toplevel):
    """Fenêtre de saisie modale.

    champs : liste de (clé, libellé, options) ; options possibles :
      valeurs=[...] (liste déroulante), libre=True (liste modifiable),
      secret=True (mot de passe), defaut="...", aide="petit texte sous le champ"
    verifier : fonction(résultat) -> message d'erreur ou None, appelée avant de fermer.
    """

    def __init__(self, parent, titre, champs, sous_titre="", verifier=None):
        super().__init__(parent)
        self.verifier = verifier
        self.title(titre)
        self.configure(bg=C["carte"])
        self.resizable(False, False)
        self.transient(parent)
        self.resultat = None
        self.variables = {}

        bandeau = tk.Canvas(self, height=px(78), width=px(460), highlightthickness=0, bg=C["accent"])
        bandeau.pack(fill="x")
        bandeau.bind("<Configure>", lambda e: (degrade(bandeau, e.width, e.height, [C["accent"], C["violet"]]),
                                               bandeau.tag_raise("texte")))
        bandeau.create_text(px(24), px(28), text=titre, anchor="w", fill="white", font=police(14, "bold"),
                            tags="texte")
        if sous_titre:
            bandeau.create_text(px(24), px(55), text=sous_titre, anchor="w", fill="#fef3c7", font=police(9),
                                tags="texte", width=px(430))

        corps = tk.Frame(self, bg=C["carte"], padx=px(26), pady=px(18))
        corps.pack(fill="both")
        premier = None
        for cle, libelle, options in champs:
            etiquette(corps, libelle, 9, "bold", C["doux"]).pack(anchor="w", pady=(px(8), px(3)))
            variable = tk.StringVar(value=options.get("defaut", ""))
            if "valeurs" in options:
                widget = ttk.Combobox(corps, textvariable=variable, values=options["valeurs"], width=38,
                                      state="normal" if options.get("libre") else "readonly", font=police(10))
                if not variable.get() and options["valeurs"] and not options.get("libre"):
                    variable.set(options["valeurs"][0])
                widget.pack(fill="x")
            else:
                widget = Champ(corps, variable, secret=options.get("secret", False), largeur=40, taille=10)
                widget.pack(fill="x", ipady=px(6))
            if options.get("aide"):
                etiquette(corps, options["aide"], 8, couleur=C["tres_doux"], wraplength=px(400),
                          justify="left").pack(anchor="w", pady=(px(3), 0))
            premier = premier or widget
            self.variables[cle] = variable

        self.erreur = etiquette(corps, "", 9, couleur=C["danger"], wraplength=px(400), justify="left")
        self.erreur.pack(anchor="w", pady=(px(8), 0))
        boutons = tk.Frame(self, bg=C["carte"], padx=px(26))
        boutons.pack(fill="x", pady=(px(4), px(20)))
        Bouton(boutons, "Valider", self.valider, icone="✓").pack(side="right")
        Bouton(boutons, "Annuler", self.destroy, "secondaire").pack(side="right", padx=8)
        self.bind("<Return>", lambda e: self.valider())
        self.bind("<Escape>", lambda e: self.destroy())
        centrer(self, parent)
        if premier:
            premier.focus_set()
        self.grab_set()
        self.wait_window()

    def valider(self):
        resultat = {cle: v.get().strip() for cle, v in self.variables.items()}
        probleme = self.verifier(resultat) if self.verifier else None
        if probleme:
            self.erreur.config(text="⚠  " + probleme)
            self.bell()
            return
        self.resultat = resultat
        self.destroy()


def formulaire(parent, titre, champs, sous_titre="", verifier=None):
    return Formulaire(parent, titre, champs, sous_titre, verifier).resultat


class Tableau(Carte):
    """Tableau (Treeview) dans une carte blanche, avec message quand il est vide."""

    def __init__(self, parent, entetes, largeurs=None, vide="Aucune donnée pour le moment."):
        super().__init__(parent, padding=0)
        self.ids = [f"c{i}" for i in range(len(entetes))]
        self.poids = largeurs or [110] * len(entetes)
        self.arbre = ttk.Treeview(self, columns=self.ids, show="headings", selectmode="browse")
        for ident, entete, poids in zip(self.ids, entetes, self.poids):
            self.arbre.heading(ident, text=entete.upper(), anchor="w")
            self.arbre.column(ident, width=px(poids), minwidth=px(40), anchor="w", stretch=False)
        # Les colonnes se partagent la largeur disponible, en gardant leurs proportions.
        self.arbre.bind("<Configure>", self.ajuster_colonnes)
        barre = ttk.Scrollbar(self, orient="vertical", command=self.arbre.yview, style="Fin.Vertical.TScrollbar")
        self.arbre.configure(yscrollcommand=barre.set)
        barre.pack(side="right", fill="y")
        self.arbre.pack(side="left", fill="both", expand=True)
        self.message_vide = etiquette(self, f"∅  {vide}", 11, couleur=C["tres_doux"], fond=C["carte"])
        self.arbre.tag_configure("pair", background="#fbfcfe")

    def ajuster_colonnes(self, evenement):
        total = sum(self.poids)
        for ident, poids in zip(self.ids, self.poids):
            self.arbre.column(ident, width=max(px(40), int(evenement.width * poids / total)))

    def couleurs(self, couleurs):
        for tag, couleur in couleurs.items():
            self.arbre.tag_configure(tag, background=couleur)

    def remplir(self, lignes, tag=None, affichage=None):
        """affichage(ligne) peut embellir la ligne affichée (pastilles…) ; la vraie valeur reste dans 'brut'."""
        self.arbre.delete(*self.arbre.get_children())
        self.brut = {}
        for i, ligne in enumerate(lignes):
            self.ajouter(ligne, tag(ligne) if tag else None, affichage=affichage, pair=i % 2)
        if lignes:
            self.message_vide.place_forget()
        else:
            self.message_vide.place(relx=0.5, rely=0.5, anchor="center")

    def ajouter(self, ligne, tag=None, en_haut=False, affichage=None, pair=False):
        if not hasattr(self, "brut"):
            self.brut = {}
        tags = (tag.replace(" ", "_"),) if tag else (("pair",) if pair else ())
        iid = self.arbre.insert("", 0 if en_haut else "end", values=affichage(ligne) if affichage else ligne,
                                tags=tags)
        self.brut[iid] = [str(v) for v in ligne]
        self.message_vide.place_forget()

    def selection(self):
        choix = self.arbre.selection()
        return self.brut.get(choix[0]) if choix else None


# =======================================================================
#  Pages
# =======================================================================

class Page(tk.Frame):
    titre, sous_titre = "", ""

    def __init__(self, app):
        super().__init__(app.zone, bg=C["fond"], padx=px(28), pady=px(22))
        self.app = app
        haut = tk.Frame(self, bg=C["fond"])
        haut.pack(fill="x", pady=(0, px(16)))
        # Les boutons sont placés en premier : ils gardent leur place si la fenêtre rétrécit.
        self.actions = tk.Frame(haut, bg=C["fond"])
        self.actions.pack(side="right", anchor="s")
        textes = tk.Frame(haut, bg=C["fond"])
        textes.pack(side="left", fill="x", expand=True)
        etiquette(textes, self.titre, 20, "bold").pack(anchor="w")
        etiquette(textes, self.sous_titre, 10, couleur=C["doux"], anchor="w").pack(anchor="w", fill="x")

    def bouton(self, texte, commande, variante="primaire", icone=""):
        b = Bouton(self.actions, texte, commande, variante, icone)
        b.pack(side="right", padx=(px(8), 0))
        return b

    def actualiser(self):
        pass

    def preparer(self, **filtres):
        """Appelée juste avant d'afficher la page depuis un autre écran (ex. clic sur le tableau de bord)."""

    def services_changes(self):
        pass

    def exiger_selection(self, tableau, message="Sélectionnez d'abord une ligne dans le tableau."):
        ligne = tableau.selection()
        if ligne is None:
            self.app.notifier("Aucune sélection", message, "alerte")
        return ligne


class PageTableauDeBord(Page):
    titre, sous_titre = "Tableau de bord", "Vue d'ensemble du parc informatique, en temps réel"

    INDICATEURS = [("total", "Équipements", "▣", C["accent"]),
                   ("ok", "Fonctionnels", "✓", C["succes"]),
                   ("panne", "En panne", "✕", C["danger"]),
                   ("hors", "Hors ligne", "⦸", C["alerte"]),
                   ("pannes", "Pannes ouvertes", "⚑", C["violet"])]
    # Où mène un clic sur chaque indicateur : (page, filtres)
    DESTINATIONS = {"total": ("equipements", {"etat": "Tous les états"}),
                    "ok": ("equipements", {"etat": "Fonctionnels"}),
                    "panne": ("equipements", {"etat": "En panne ou en maintenance"}),
                    "hors": ("equipements", {"etat": "Hors ligne"}),
                    "pannes": ("pannes", {})}

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Actualiser", self.actualiser, "secondaire", "⟳")
        ligne = tk.Frame(self, bg=C["fond"])
        ligne.pack(fill="x")
        self.valeurs = {}
        for i, (cle, libelle, icone, couleur) in enumerate(self.INDICATEURS):
            carte = Carte(ligne, padding=0)
            carte.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(12), 0))
            ligne.columnconfigure(i, weight=1, uniform="kpi")
            tk.Frame(carte, bg=couleur, height=px(4)).pack(fill="x")
            interieur = tk.Frame(carte, bg=C["carte"], padx=px(16), pady=px(14))
            interieur.pack(fill="both", expand=True)
            haut = tk.Frame(interieur, bg=C["carte"])
            haut.pack(fill="x")
            etiquette(haut, libelle.upper(), 8, "bold", C["doux"]).pack(side="left")
            d = px(32)
            pastille = tk.Canvas(haut, width=d, height=d, bg=C["carte"], highlightthickness=0)
            pastille.create_oval(0, 0, d, d, fill=couleur, outline="")
            pastille.create_text(d / 2, d / 2, text=icone, fill="white", font=police(12, "bold"))
            pastille.pack(side="right")
            self.valeurs[cle] = etiquette(interieur, "–", 26, "bold")
            self.valeurs[cle].pack(anchor="w")
            etiquette(interieur, "Voir le détail →", 8, couleur=C["tres_doux"]).pack(anchor="w")
            page, filtres = self.DESTINATIONS[cle]
            rendre_cliquable(carte, lambda p=page, f=filtres: self.app.aller(p, **f))

        bas = tk.Frame(self, bg=C["fond"])
        bas.pack(fill="both", expand=True, pady=(px(16), 0))
        bas.columnconfigure(0, weight=3, uniform="bas")
        bas.columnconfigure(1, weight=2, uniform="bas")
        bas.rowconfigure(0, weight=1)

        graphe = Carte(bas, padding=18)
        graphe.grid(row=0, column=0, sticky="nsew", padx=(0, px(12)))
        etiquette(graphe, "Équipements par service", 12, "bold").pack(anchor="w")
        legende = tk.Frame(graphe, bg=C["carte"])
        legende.pack(anchor="w", pady=(px(2), px(10)))
        for texte, couleur in (("en service", C["accent"]), ("hors service", C["danger"])):
            tk.Frame(legende, bg=couleur, width=px(10), height=px(10)).pack(side="left", padx=(0, px(4)))
            etiquette(legende, texte, 9, couleur=C["doux"]).pack(side="left", padx=(0, px(14)))
        etiquette(legende, "·  cliquez sur une barre pour voir ses équipements", 9,
                  couleur=C["tres_doux"]).pack(side="left")
        self.toile = tk.Canvas(graphe, bg=C["carte"], highlightthickness=0, height=px(220))
        self.toile.pack(fill="both", expand=True)
        self.toile.bind("<Configure>", lambda e: self.dessiner())
        self.donnees_services = []

        recentes = Carte(bas, padding=18)
        recentes.grid(row=0, column=1, sticky="nsew")
        etiquette(recentes, "Pannes à traiter", 12, "bold").pack(anchor="w")
        etiquette(recentes, "Les plus urgentes en premier · cliquez pour ouvrir", 9,
                  couleur=C["doux"]).pack(anchor="w", pady=(0, px(8)))
        self.liste_pannes = tk.Frame(recentes, bg=C["carte"])
        self.liste_pannes.pack(fill="both", expand=True)

    def actualiser(self):
        self.app.requete("COUNT", "*", suite=self.recevoir_comptes)
        self.app.requete("LIST_EQUIP", "*", suite=self.recevoir_equipements)
        self.app.requete("LIST_PANNES", suite=self.recevoir_pannes)

    def recevoir_comptes(self, _, lignes):
        self.donnees_services = [(l[0], int(l[1]), int(l[2])) for l in lignes]
        self.dessiner()

    def recevoir_equipements(self, _, lignes):
        etats = [l[5] for l in lignes]
        self.valeurs["total"].config(text=str(len(etats)))
        self.valeurs["ok"].config(text=str(etats.count("fonctionnel")))
        self.valeurs["panne"].config(text=str(etats.count("en panne") + etats.count("en maintenance")))
        self.valeurs["hors"].config(text=str(etats.count("hors ligne")))

    def recevoir_pannes(self, _, lignes):
        self.valeurs["pannes"].config(text=str(len(lignes)))
        self.app.badge("pannes", len(lignes))
        for w in self.liste_pannes.winfo_children():
            w.destroy()
        if not lignes:
            etiquette(self.liste_pannes, "✔  Aucune panne en cours", 12, "bold", C["succes"]).pack(pady=px(40))
            return
        for p in lignes[:6]:
            ligne = tk.Frame(self.liste_pannes, bg=C["carte"])
            ligne.pack(fill="x", pady=px(5))
            couleur = {"urgente": C["danger"], "moyenne": C["alerte"]}.get(p[5], C["succes"])
            tk.Frame(ligne, bg=couleur, width=px(4)).pack(side="left", fill="y", padx=(0, px(10)))
            textes = tk.Frame(ligne, bg=C["carte"])
            textes.pack(side="left", fill="x", expand=True)
            etiquette(textes, p[1], 10, "bold").pack(anchor="w")
            etiquette(textes, f"{p[2]} · {p[4][:40]}", 9, couleur=C["doux"]).pack(anchor="w")
            statut = {"signalee": "SIGNALÉE", "en cours": "EN COURS"}.get(p[6], p[6].upper())
            etiquette(ligne, statut, 8, "bold", couleur, padx=px(8)).pack(side="right")
            ligne.configure(highlightthickness=1, highlightbackground=C["carte"])
            rendre_cliquable(ligne, lambda i=p[0]: self.app.aller("pannes", panne=i))
            ligne.bind("<Leave>", lambda e, l=ligne: l.configure(highlightbackground=C["carte"]), add="+")

    def dessiner(self):
        t = self.toile
        t.delete("all")
        largeur = t.winfo_width()
        if not self.donnees_services:
            t.create_text(largeur / 2, 80, text="Aucun service", fill=C["tres_doux"], font=police(11))
            return
        maximum = max(1, max(total for _, total, _ in self.donnees_services))
        mesure = tkfont.Font(font=police(10))
        marge = max(mesure.measure(nom) for nom, _, _ in self.donnees_services) + px(16)
        hauteur_barre, ecart = px(20), px(16)
        disponible = max(px(50), largeur - marge - px(50))
        for i, (nom, total, hs) in enumerate(self.donnees_services):
            y = px(6) + i * (hauteur_barre + ecart)
            zone = f"service{i}"   # tout ce qui concerne ce service porte ce « tag » : un clic l'ouvre
            t.create_text(0, y + hauteur_barre / 2, text=nom, anchor="w", fill=C["texte"], font=police(10),
                          tags=zone)
            t.create_rectangle(marge, y, marge + disponible, y + hauteur_barre, fill="#f1f5f9", outline="",
                               tags=zone)
            l_total = disponible * total / maximum
            l_hs = disponible * hs / maximum
            if total:
                t.create_rectangle(marge, y, marge + l_total, y + hauteur_barre, fill=C["accent"], outline="",
                                   tags=zone)
            if hs:
                t.create_rectangle(marge + l_total - l_hs, y, marge + l_total, y + hauteur_barre,
                                   fill=C["danger"], outline="", tags=zone)
            t.create_text(marge + disponible + px(10), y + hauteur_barre / 2, text=str(total), anchor="w",
                          fill=C["texte"], font=police(10, "bold"), tags=zone)
            t.tag_bind(zone, "<ButtonRelease-1>",
                       lambda e, n=nom: self.app.aller("equipements", service=n, etat="Tous les états"))
            t.tag_bind(zone, "<Enter>", lambda e: t.configure(cursor="hand2"))
            t.tag_bind(zone, "<Leave>", lambda e: t.configure(cursor=""))


class PageEquipements(Page):
    titre, sous_titre = "Équipements", "Inventaire du matériel de chaque service"

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Déclarer une panne", self.declarer_panne, "danger", "⚠")
        if app.role == ADMIN:
            self.bouton("Supprimer", self.supprimer, "secondaire", "🗑")
            self.bouton("Modifier", self.modifier, "secondaire", "✎")
            self.bouton("Ajouter", self.ajouter, "primaire", "+")
        if app.role in (ADMIN, MAINT):
            self.bouton("Allumer", self.reveiller, "secondaire", "⏻")

        filtres = Carte(self, padding=12)
        filtres.pack(fill="x", pady=(0, px(12)))
        self.service = tk.StringVar(value="Tous les services")
        if app.role != CHEF:
            etiquette(filtres, "Service", 9, "bold", C["doux"]).pack(side="left")
            self.choix_service = ttk.Combobox(filtres, textvariable=self.service, state="readonly", width=26,
                                              font=police(10))
            self.choix_service.pack(side="left", padx=(px(8), px(18)))
            self.choix_service.bind("<<ComboboxSelected>>", lambda e: self.actualiser())
        etiquette(filtres, "🔍", 11).pack(side="left")
        self.recherche = tk.StringVar()
        champ = Champ(filtres, self.recherche, largeur=30, taille=10)
        champ.pack(side="left", padx=px(8), ipady=px(5))
        champ.bind("<Return>", lambda e: self.actualiser())
        Bouton(filtres, "Rechercher", self.actualiser, "secondaire").pack(side="left")
        self.etat = tk.StringVar(value="Tous les états")
        choix_etat = ttk.Combobox(filtres, textvariable=self.etat, state="readonly", width=26, font=police(10),
                                  values=list(FILTRES_ETAT))
        choix_etat.pack(side="right")
        choix_etat.bind("<<ComboboxSelected>>", lambda e: self.actualiser())
        etiquette(filtres, "État", 9, "bold", C["doux"]).pack(side="right", padx=(0, px(8)))
        self.resume = etiquette(self, "", 9, "bold", C["doux"])
        self.resume.pack(side="bottom", anchor="w", pady=(px(8), 0))

        self.tableau = Tableau(self, ["ID", "Type", "Marque", "N° série", "Service", "État", "IP", "MAC",
                                      "Fabricant", "Surveillé", "Dernière réponse"],
                               [50, 100, 180, 90, 150, 140, 105, 140, 170, 80, 140],
                               vide="Aucun équipement. Cliquez sur « Ajouter ».")
        self.tableau.couleurs(COULEURS_ETAT)
        self.tableau.pack(fill="both", expand=True)
        if app.role == ADMIN:
            self.tableau.arbre.bind("<Double-1>", lambda e: self.modifier())

    def services_changes(self):
        if self.app.role != CHEF:
            self.choix_service["values"] = ["Tous les services"] + self.app.choix_services()

    def service_id(self):
        return self.app.id_depuis_choix(self.service.get()) or "*"

    @staticmethod
    def embellir(l):
        l = list(l)
        l[5] = f"{PASTILLES_ETAT.get(l[5], '')} {l[5]}"
        l[9] = "✓ oui" if l[9] == "oui" else "—"
        return l

    def preparer(self, service=None, etat=None):
        self.recherche.set("")
        if service and self.app.role != CHEF:
            self.service.set(self.app.choix_depuis_nom(service) or "Tous les services")
        elif service is None and etat:
            self.service.set("Tous les services")
        if etat:
            self.etat.set(etat)

    def actualiser(self):
        texte = self.recherche.get().strip()
        commande = ("SEARCH", texte) if texte else ("LIST_EQUIP", self.service_id())
        etats = FILTRES_ETAT.get(self.etat.get())   # filtre par état, appliqué ici, dans le client
        self.app.requete(*commande, suite=lambda _, lignes: self.tableau.remplir(
            [l for l in lignes if etats is None or l[5] in etats],
            tag=lambda l: l[5] if l[5] != "fonctionnel" else None, affichage=self.embellir))
        self.app.requete("COUNT", self.service_id(), suite=self.afficher_resume)

    def afficher_resume(self, _, lignes):
        total = sum(int(l[1]) for l in lignes)
        hs = sum(int(l[2]) for l in lignes)
        self.resume.config(text=f"{total} équipement(s)  ·  {hs} hors service")

    def ajouter(self):
        r = formulaire(self.app, "Nouvel équipement", [
            ("type", "TYPE", {"valeurs": TYPES, "libre": True}),
            ("marque", "MARQUE / MODÈLE", {}),
            ("serie", "NUMÉRO DE SÉRIE", {}),
            ("service", "SERVICE", {"valeurs": self.app.choix_services()}),
            ("date", "DATE D'ACQUISITION (AAAA-MM-JJ)", {}),
            ("ip", "ADRESSE IP (facultatif, active la surveillance)", {}),
            ("mac", "ADRESSE MAC (facultatif)", {}),
        ], "Commande envoyée au serveur : ADD_EQUIP (TCP)")
        if r:
            self.app.requete("ADD_EQUIP", r["type"], r["marque"], r["serie"],
                             self.app.id_depuis_choix(r["service"]), r["date"], r["ip"], r["mac"],
                             suite=lambda *_: self.app.charger_services(), message=True)

    def modifier(self):
        e = self.exiger_selection(self.tableau)
        if not e:
            return
        avant = {"type": e[1], "marque": e[2], "numero_serie": e[3],
                 "service_id": self.app.choix_depuis_nom(e[4]), "etat": e[5], "adresse_ip": e[6],
                 "adresse_mac": e[7], "supervise": e[9]}
        r = formulaire(self.app, f"Modifier l'équipement #{e[0]}", [
            ("type", "TYPE", {"valeurs": TYPES, "libre": True, "defaut": avant["type"]}),
            ("marque", "MARQUE / MODÈLE", {"defaut": avant["marque"]}),
            ("numero_serie", "NUMÉRO DE SÉRIE", {"defaut": avant["numero_serie"]}),
            ("service_id", "SERVICE", {"valeurs": self.app.choix_services(), "defaut": avant["service_id"]}),
            ("etat", "ÉTAT", {"valeurs": ETATS, "defaut": avant["etat"]}),
            ("adresse_ip", "ADRESSE IP", {"defaut": avant["adresse_ip"]}),
            ("adresse_mac", "ADRESSE MAC", {"defaut": avant["adresse_mac"]}),
            ("supervise", "SURVEILLÉ PAR PING", {"valeurs": ["oui", "non"], "defaut": avant["supervise"]}),
        ], "Une commande MOD_EQUIP (TCP) est envoyée pour chaque champ modifié")
        if not r:
            return
        changements = [(champ, self.app.id_depuis_choix(v) if champ == "service_id" else v)
                       for champ, v in r.items() if v != avant[champ]]
        if not changements:
            return
        client = self.app.client

        def travail():
            return [client.requete("MOD_EQUIP", e[0], champ, valeur) for champ, valeur in changements]

        def fin(reponses):
            erreurs = [" - ".join(v) for statut, v, _ in reponses if statut != "OK"]
            if erreurs:
                messagebox.showerror("Erreur", "\n".join(erreurs), parent=self.app)
            else:
                self.app.notifier("Équipement modifié", f"#{e[0]} · {len(changements)} champ(s)", "succes")
            self.app.charger_services()

        self.app.en_fond(travail, fin)

    def supprimer(self):
        e = self.exiger_selection(self.tableau)
        if e and messagebox.askyesno("Supprimer", f"Supprimer « {e[1]} {e[2]} » (#{e[0]}) et ses pannes ?",
                                     parent=self.app):
            self.app.requete("DEL_EQUIP", e[0], suite=lambda *_: self.app.charger_services(), message=True)

    def reveiller(self):
        e = self.exiger_selection(self.tableau, "Sélectionnez l'ordinateur à allumer.")
        if not e:
            return
        if not (e[7] or e[6]):
            self.app.notifier("Adresse inconnue", "Il faut l'adresse MAC de l'équipement pour l'allumer à distance.",
                              "alerte")
            return
        reveiller_appareil(self.app, e[7] or e[6], f"{e[1]} {e[2]} (#{e[0]})")

    def declarer_panne(self):
        e = self.exiger_selection(self.tableau, "Sélectionnez l'équipement en panne dans le tableau.")
        if not e:
            return
        r = formulaire(self.app, "Déclarer une panne", [
            ("description", "QUE SE PASSE-T-IL ?", {}),
            ("urgence", "URGENCE", {"valeurs": ["faible", "moyenne", "urgente"], "defaut": "moyenne"}),
        ], f"{e[1]} {e[2]} (#{e[0]}) · la maintenance sera prévenue en UDP")
        if r:
            self.app.requete("DECLARE_PANNE", e[0], r["description"], r["urgence"],
                             suite=lambda *_: self.app.tout_actualiser(), message=True)


class PagePannes(Page):
    titre, sous_titre = "Pannes", "Suivi des pannes : signalée → en cours → résolue"

    def __init__(self, app):
        super().__init__(app)
        if app.role in (ADMIN, MAINT):
            self.bouton("Marquer résolue", lambda: self.changer("resolue"), "succes", "✓")
            self.bouton("Prendre en charge", lambda: self.changer("en cours"), "primaire", "🔧")
        self.bouton("Actualiser", self.actualiser, "secondaire", "⟳")
        filtres = Carte(self, padding=12)
        filtres.pack(fill="x", pady=(0, px(12)))
        self.toutes = tk.BooleanVar()
        ttk.Checkbutton(filtres, text="Afficher aussi les pannes résolues", variable=self.toutes,
                        command=self.actualiser, style="Carte.TCheckbutton").pack(side="left")
        for texte, couleur in (("urgente", C["danger_clair"]), ("moyenne", C["alerte_clair"])):
            etiquette(filtres, texte, 9, couleur=C["doux"]).pack(side="right", padx=(px(4), px(12)))
            tk.Frame(filtres, bg=couleur, width=px(14), height=px(14), highlightthickness=1,
                     highlightbackground=C["bord"]).pack(side="right")
        self.tableau = Tableau(self, ["ID", "Équipement", "Service", "Date", "Description", "Urgence",
                                      "Statut", "Déclarant"], [50, 210, 150, 145, 280, 110, 100, 140],
                               vide="Aucune panne : tout fonctionne ✔")
        self.tableau.couleurs(COULEURS_URGENCE)
        self.tableau.pack(fill="both", expand=True)

    @staticmethod
    def embellir(l):
        l = list(l)
        l[5] = f"{PASTILLES_URGENCE.get(l[5], '')} {l[5]}"
        l[6] = {"signalee": "◷ signalée", "en cours": "⚙ en cours", "resolue": "✔ résolue"}.get(l[6], l[6])
        l[7] = "⚡ système (auto)" if l[7] == "système" else l[7]
        return l

    def preparer(self, panne=None):
        self.a_selectionner = panne

    def actualiser(self):
        def fin(_, lignes):
            self.tableau.remplir(lignes, tag=lambda l: l[5] if l[6] != "resolue" else None,
                                 affichage=self.embellir)
            self.app.badge("pannes", sum(1 for l in lignes if l[6] != "resolue"))
            cible = getattr(self, "a_selectionner", None)
            for iid, valeurs in self.tableau.brut.items():
                if cible is not None and valeurs[0] == str(cible):
                    self.tableau.arbre.selection_set(iid)
                    self.tableau.arbre.see(iid)
            self.a_selectionner = None
        self.app.requete("LIST_PANNES", "tous" if self.toutes.get() else "", suite=fin)

    def changer(self, statut):
        p = self.exiger_selection(self.tableau)
        if p:
            self.app.requete("UPDATE_PANNE", p[0], statut, suite=lambda *_: self.app.tout_actualiser(),
                             message=True)


class PageServices(Page):
    titre, sous_titre = "Services", "Les services de l'établissement et leur matériel"

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Supprimer", self.supprimer, "secondaire", "🗑")
        self.bouton("Ajouter", self.ajouter, "primaire", "+")
        self.tableau = Tableau(self, ["ID", "Nom", "Localisation", "Équipements"], [60, 300, 260, 160])
        self.tableau.pack(fill="both", expand=True)

    def actualiser(self):
        self.app.requete("LIST_SERVICES", suite=lambda _, lignes: self.tableau.remplir(lignes))

    def ajouter(self):
        r = formulaire(self.app, "Nouveau service", [("nom", "NOM", {}), ("loc", "LOCALISATION", {})],
                       "Commande envoyée : ADD_SERVICE (TCP)")
        if r:
            self.app.requete("ADD_SERVICE", r["nom"], r["loc"], suite=lambda *_: self.app.charger_services(),
                             message=True)

    def supprimer(self):
        s = self.exiger_selection(self.tableau)
        if s and messagebox.askyesno("Supprimer", f"Supprimer le service « {s[1]} » ?", parent=self.app):
            self.app.requete("DEL_SERVICE", s[0], suite=lambda *_: self.app.charger_services(), message=True)


PORTS_COURTS = {21: "FTP", 22: "SSH", 23: "Telnet", 53: "DNS", 80: "Web", 135: "RPC", 139: "NetBIOS",
                443: "Web TLS", 445: "SMB", 554: "Caméra", 631: "IPP", 3389: "Bureau à distance",
                8080: "Web 8080", 9100: "Impression"}
ICONES_TYPES = [("imprimante", "🖨"), ("téléphone", "📱"), ("caméra", "📷"), ("routeur", "📶"),
                ("réseau", "📶"), ("ordinateur", "💻"), ("serveur", "🗄"), ("virtuelle", "🗄")]


def icone_type(type_appareil):
    t = (type_appareil or "").lower()
    return next((icone for mot, icone in ICONES_TYPES if mot in t), "❔")


def services_courts(ports):
    return " · ".join(PORTS_COURTS.get(int(p), p) for p in ports.split(",") if p) or "—"


def reveiller_appareil(app, adresse, libelle):
    """Wake on LAN : le serveur envoie le paquet magique en broadcast sur son réseau."""
    if messagebox.askyesno("Allumer à distance", f"Envoyer le « paquet magique » Wake on LAN à {libelle} ?\n\n"
                           "L'ordinateur doit être branché, relié au réseau par câble, et avoir le "
                           "Wake on LAN activé dans son BIOS.", parent=app):
        app.requete("REVEILLER", adresse, message=True)


class PageReseau(Page):
    titre, sous_titre = "Réseau", "Qui est sur le réseau : noms, services ouverts, en ligne ou non"

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Enregistrer", self.valider, "succes", "+")
        self.bouton("Fiche détaillée", self.ouvrir_fiche, "primaire", "ⓘ")
        self.bouton("Allumer", self.reveiller, "secondaire", "⏻")
        self.bouton("Actualiser", self.actualiser, "secondaire", "⟳")
        self.compteur = None   # (en ligne, total, nouveaux)

        bandeau = tk.Canvas(self, height=px(160), highlightthickness=0, bg=C["accent"])
        bandeau.pack(fill="x", pady=(0, px(12)))
        self.bandeau = bandeau
        bandeau.bind("<Configure>", self.dessiner_bandeau)
        zone = tk.Frame(bandeau, bg=C["carte"], padx=px(12), pady=px(10))
        self.zone_scan = bandeau.create_window(0, 0, window=zone, anchor="sw")
        etiquette(zone, "Réseau à scanner", 9, "bold", C["doux"]).pack(side="left")
        self.cible = tk.StringVar()
        Champ(zone, self.cible, largeur=18, taille=10).pack(side="left", padx=px(8), ipady=px(5))
        self.bouton_scan = Bouton(zone, "Lancer le scan", self.scanner, "primaire", "📡")
        self.bouton_scan.pack(side="left")
        self.progression = ttk.Progressbar(self, mode="indeterminate", style="Accent.Horizontal.TProgressbar")

        self.tableau = Tableau(self, ["État", "IP", "Nom", "Fabricant", "Type probable", "Services", "Statut",
                                      "Dernière vue"],
                               [100, 125, 205, 150, 165, 165, 125, 150],
                               vide="Lancez un scan pour découvrir le réseau.")
        self.tableau.couleurs({"NOUVEAU": C["succes_clair"], "hors": "#f1f5f9"})
        self.tableau.pack(fill="both", expand=True)
        self.tableau.arbre.bind("<Double-1>", lambda e: self.ouvrir_fiche())

    def dessiner_bandeau(self, e=None):
        b = self.bandeau
        largeur, hauteur = b.winfo_width(), b.winfo_height()
        degrade(b, largeur, hauteur, [C["marque_sombre"], C["accent"], C["violet"]])
        b.delete("deco")
        points = [(largeur * x, hauteur * y) for x, y in ((.50, .30), (.57, .70), (.64, .25), (.70, .62), (.60, .45))]
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            b.create_line(x1, y1, x2, y2, fill="#fde68a", dash=(4, 4), tags="deco")
        for x, y in points:
            r = px(7)
            b.create_oval(x - r, y - r, x + r, y + r, fill="white", outline="#fde68a", width=3, tags="deco")
        b.create_text(px(26), px(34), text="Scanner le réseau local", anchor="w", fill="white",
                      font=police(16, "bold"), tags="deco")
        b.create_text(px(26), px(64), text="Vide = réseau /24 du serveur  ·  double-clic : fiche de l'appareil",
                      anchor="w", fill="#fef3c7", font=police(9), tags="deco")
        b.coords(self.zone_scan, px(26), hauteur - px(16))
        if self.compteur:
            en_ligne, total, nouveaux = self.compteur
            x = largeur - px(34)
            b.create_text(x, px(62), text=f"{en_ligne}/{total}", anchor="e", fill="white",
                          font=police(34, "bold"), tags="deco")
            b.create_text(x, px(104), text="appareils en ligne", anchor="e", fill="#fef3c7",
                          font=police(10, "bold"), tags="deco")
            if nouveaux:
                b.create_text(x, px(128), text=f"✨ {nouveaux} pas encore enregistré(s)", anchor="e",
                              fill="#fde68a", font=police(9), tags="deco")

    @staticmethod
    def embellir(l):
        # ip;nom;mac;fabricant;type;en_ligne;statut;ports;premiere_vue;derniere_vue
        fabricant = "MAC aléatoire" if l[3].startswith("Adresse aléatoire") else l[3]
        return ["● en ligne" if l[5] == "oui" else "○ hors ligne", l[0], l[1] or "—", fabricant, l[4],
                services_courts(l[7]), "✨ NOUVEAU" if l[6] == "NOUVEAU" else "✓ connu", l[9][:16]]

    def afficher(self, lignes):
        self.tableau.remplir(lignes, tag=lambda l: "NOUVEAU" if l[6] == "NOUVEAU" else
                             (None if l[5] == "oui" else "hors"), affichage=self.embellir)
        self.compteur = (sum(l[5] == "oui" for l in lignes), len(lignes), sum(l[6] == "NOUVEAU" for l in lignes))
        self.dessiner_bandeau()

    def actualiser(self):
        self.app.requete("LIST_APPAREILS", suite=lambda _, lignes: self.afficher(lignes))

    def scanner(self):
        self.bouton_scan.activer(False)
        self.progression.pack(fill="x", pady=(0, px(12)), before=self.tableau)
        self.progression.start(10)
        self.app.notifier("Scan en cours…", "Ping en parallèle (64 threads), puis noms et services de chaque "
                          "appareil : 10 à 15 secondes", "info", 5000)

        def fin(_, lignes):
            nouveaux = sum(1 for l in lignes if l[6] == "NOUVEAU")
            self.app.notifier("Scan terminé", f"{len(lignes)} appareil(s) en ligne, dont {nouveaux} pas encore "
                              "enregistré(s)", "succes")
            self.actualiser()   # la liste complète, avec ceux qui sont hors ligne

        def toujours():
            self.progression.stop()
            self.progression.pack_forget()
            self.bouton_scan.activer(True)

        self.app.requete("SCAN", self.cible.get().strip(), suite=fin, toujours=toujours)

    def ouvrir_fiche(self):
        a = self.exiger_selection(self.tableau, "Sélectionnez un appareil dans le tableau.")
        if a:
            FicheAppareil(self.app, a[0], self)

    def reveiller(self):
        a = self.exiger_selection(self.tableau, "Sélectionnez l'ordinateur à allumer.")
        if a:
            reveiller_appareil(self.app, a[2] or a[0], a[1] or a[0])

    def valider(self, a=None):
        a = a or self.exiger_selection(self.tableau, "Sélectionnez un appareil trouvé par le scan.")
        if not a:
            return
        if a[6] != "NOUVEAU":
            self.app.notifier("Déjà enregistré", "Cet appareil est déjà dans l'inventaire.", "info")
            return
        type_defaut = a[4] if a[4] not in ("Inconnu", "") else "Ordinateur"
        r = formulaire(self.app, f"Enregistrer {a[1] or a[0]}", [
            ("type", "TYPE", {"valeurs": TYPES, "libre": True, "defaut": type_defaut}),
            ("service", "SERVICE", {"valeurs": self.app.choix_services()}),
            ("marque", "MARQUE (vide = fabricant détecté)", {"defaut": a[3]}),
        ], f"{a[0]} · MAC {a[2] or 'inconnue'} · l'appareil sera surveillé par ping")
        if r:
            self.app.requete("VALIDER_APPAREIL", a[0], r["type"], self.app.id_depuis_choix(r["service"]),
                             r["marque"], suite=lambda *_: (self.actualiser(), self.app.charger_services()),
                             message=True)


class FicheAppareil(tk.Toplevel):
    """Fiche d'un appareil, en trois onglets (Général, Réseau, Services).

    Les informations viennent de la commande DETAIL_APPAREIL : des lignes
    INFO;rubrique;valeur et SERVICE;port;service;annonce.
    """
    ONGLETS = {
        "Général": (["Nom", "Type", "Fabricant", "État", "Inventaire", "Vu la première fois", "Vu la dernière fois"],
                    "Le type est deviné grâce aux ports ouverts, au nom et au fabricant (début de l'adresse MAC)."),
        "Réseau": (["Adresse IP", "Adresse MAC", "MAC aléatoire", "Répond au ping", "Nom DNS", "Nom NetBIOS",
                    "Nom mDNS"],
                   "Noms demandés par DNS inverse, NetBIOS (UDP 137) et mDNS (UDP 5353, multicast 224.0.0.251)."),
    }

    def __init__(self, app, ip, page):
        super().__init__(app)
        self.app, self.ip, self.page = app, ip, page
        self.title(f"Fiche de l'appareil {ip}")
        self.configure(bg=C["carte"])
        self.transient(app)
        self.geometry(f"{px(660)}x{px(600)}")
        self.minsize(px(560), px(480))
        self.infos = {}

        self.entete = tk.Canvas(self, height=px(112), highlightthickness=0, bg=C["accent"])
        self.entete.pack(fill="x")
        self.entete.bind("<Configure>", lambda e: self.dessiner_entete())

        boutons = tk.Frame(self, bg=C["carte"], padx=px(20))
        boutons.pack(side="bottom", fill="x", pady=(px(4), px(16)))
        Bouton(boutons, "Fermer", self.destroy, "secondaire").pack(side="right")
        self.bouton_analyse = Bouton(boutons, "Analyser à nouveau", self.analyser, "primaire", "⟳")
        self.bouton_analyse.pack(side="right", padx=px(8))
        Bouton(boutons, "Allumer (Wake on LAN)", self.reveiller, "secondaire", "⏻").pack(side="left")

        self.onglets = ttk.Notebook(self, style="Fiche.TNotebook")
        self.onglets.pack(fill="both", expand=True, padx=px(16), pady=(px(6), px(8)))
        self.valeurs = {}
        for nom, (rubriques, aide) in self.ONGLETS.items():
            cadre = tk.Frame(self.onglets, bg=C["carte"], padx=px(20), pady=px(14))
            self.onglets.add(cadre, text=nom)
            for i, rubrique in enumerate(rubriques):
                etiquette(cadre, rubrique, 10, couleur=C["doux"], fond=C["carte"]).grid(
                    row=i, column=0, sticky="w", pady=px(5))
                v = etiquette(cadre, "…", 10, "bold", fond=C["carte"], wraplength=px(380), justify="left")
                v.grid(row=i, column=1, sticky="w", padx=(px(24), 0), pady=px(5))
                self.valeurs[rubrique] = v
            etiquette(cadre, aide, 8, couleur=C["tres_doux"], fond=C["carte"], wraplength=px(560),
                      justify="left").grid(row=len(rubriques), column=0, columnspan=2, sticky="w", pady=(px(14), 0))
        cadre = tk.Frame(self.onglets, bg=C["carte"], padx=px(12), pady=px(12))
        self.onglets.add(cadre, text="Services")
        etiquette(cadre, "Connexion TCP sur 14 ports courants. « Annonce » : ce que le service envoie (SSH, FTP) "
                         "ou le titre de sa page web (requête HTTP GET).", 8, couleur=C["tres_doux"],
                  fond=C["carte"], wraplength=px(580), justify="left").pack(side="bottom", anchor="w", pady=(px(8), 0))
        self.services = Tableau(cadre, ["Port", "Service", "Annonce"], [60, 200, 300],
                                vide="Aucun service TCP ouvert.")
        self.services.pack(fill="both", expand=True)

        centrer(self, app)
        self.charger("DETAIL_APPAREIL")

    def dessiner_entete(self):
        t = self.entete
        largeur, hauteur = t.winfo_width(), t.winfo_height()
        degrade(t, largeur, hauteur, [C["marque_sombre"], C["accent"], C["violet"]])
        t.delete("deco")
        r = px(30)
        cx, cy = px(24) + r, hauteur / 2
        t.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#fffbeb", outline="#fde68a", width=2, tags="deco")
        t.create_text(cx, cy, text=icone_type(self.infos.get("Type")), font=police(22), tags="deco")
        x = cx + r + px(18)
        nom = self.infos.get("Nom", self.ip)
        if nom == "(inconnu)":   # pas de nom : on affiche le fabricant
            nom = self.infos.get("Fabricant", self.ip)
        t.create_text(x, cy - px(14), text=nom, anchor="w", fill="white",
                      font=police(15, "bold"), tags="deco")
        t.create_text(x, cy + px(14), text=f"{self.ip}  ·  {self.infos.get('Type', '…')}", anchor="w",
                      fill="#fef3c7", font=police(10), tags="deco")
        en_ligne = self.infos.get("État") == "en ligne"
        texte = "● En ligne" if en_ligne else ("○ Hors ligne" if self.infos else "…")
        x2, y = largeur - px(22), px(22)
        largeur_pastille = px(104)
        rectangle_arrondi(t, x2 - largeur_pastille, y, x2, y + px(28), px(14), tags="deco",
                          fill=C["succes"] if en_ligne else "#64748b")
        t.create_text(x2 - largeur_pastille / 2, y + px(14), text=texte, fill="white", font=police(9, "bold"),
                      tags="deco")

    def charger(self, commande):
        self.bouton_analyse.activer(False)

        def fin(_, lignes):
            if not self.winfo_exists():
                return
            self.infos = {l[1]: l[2] for l in lignes if l[0] == "INFO"}
            for rubrique, etiq in self.valeurs.items():
                etiq.config(text=self.infos.get(rubrique, "—"))
            self.services.remplir([l[1:4] for l in lignes if l[0] == "SERVICE"])
            self.dessiner_entete()
            if commande == "ANALYSER_APPAREIL":
                self.app.notifier("Analyse terminée", f"{self.ip} · {self.infos.get('Nom')}", "succes", 3000)
                self.page.actualiser()

        def toujours():
            if self.winfo_exists():
                self.bouton_analyse.activer(True)

        self.app.requete(commande, self.ip, suite=fin, toujours=toujours)

    def analyser(self):
        self.app.notifier("Analyse en cours…", "Noms DNS, NetBIOS, mDNS et 14 ports TCP", "info", 3000)
        self.charger("ANALYSER_APPAREIL")

    def reveiller(self):
        mac = self.infos.get("Adresse MAC", "")
        reveiller_appareil(self.app, mac if ":" in mac else self.ip, self.infos.get("Nom") or self.ip)


class PageUtilisateurs(Page):
    titre, sous_titre = "Utilisateurs", "Comptes et rôles (administrateur, chef de service, maintenance)"

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Ajouter", self.ajouter, "primaire", "+")
        self.tableau = Tableau(self, ["ID", "Nom", "Identifiant", "Rôle", "Service"], [60, 240, 170, 180, 220])
        self.tableau.pack(fill="both", expand=True)

    def actualiser(self):
        emblemes = {ADMIN: "🛡 administrateur", CHEF: "👔 chef de service", MAINT: "🔧 maintenance"}
        self.app.requete("LIST_USERS", suite=lambda _, lignes: self.tableau.remplir(
            lignes, affichage=lambda l: l[:3] + [emblemes.get(l[3], l[3])] + l[4:]))

    def ajouter(self):
        r = formulaire(self.app, "Nouvel utilisateur", [
            ("nom", "NOM COMPLET", {}),
            ("login", "IDENTIFIANT", {}),
            ("mdp", "MOT DE PASSE", {"secret": True, "aide": "Règle : " + protocole.REGLE_MOT_DE_PASSE}),
            ("role", "RÔLE", {"valeurs": [ADMIN, CHEF, MAINT]}),
            ("service", "SERVICE (obligatoire pour un chef)", {"valeurs": ["(aucun)"] + self.app.choix_services()}),
        ], "Le mot de passe est haché (PBKDF2) avant d'être stocké",
            verifier=lambda r: protocole.probleme_mot_de_passe(r["mdp"]))
        if r:
            self.app.requete("ADD_USER", r["nom"], r["login"], r["mdp"], r["role"],
                             self.app.id_depuis_choix(r["service"]), suite=lambda *_: self.actualiser(),
                             message=True)


class PageAlertes(Page):
    titre, sous_titre = "Alertes", "Reçues en direct par UDP · historique relu par TCP depuis le journal du serveur"

    def __init__(self, app):
        super().__init__(app)
        self.bouton("Actualiser", self.actualiser, "secondaire", "⟳")
        self.tableau = Tableau(self, ["Date", "Équipement", "Service", "Message", "Urgence"],
                               [160, 260, 170, 330, 120], vide="Aucune alerte pour le moment.")
        self.tableau.couleurs({"nouvelle": C["danger_clair"], "info": C["succes_clair"]})
        self.tableau.pack(fill="both", expand=True)

    def actualiser(self):
        self.app.badge("alertes", 0)
        self.app.requete("LIST_ALERTES", "100", suite=lambda _, lignes: self.tableau.remplir(
            [[l[0]] + l[2:6] for l in reversed(lignes)]))

    def nouvelle(self, champs):
        self.tableau.ajouter(["⚡ à l'instant"] + champs[1:5], "info" if champs[4] == "INFO" else "nouvelle",
                             en_haut=True)


# Navigation : clé, icône, libellé, classe, rôles autorisés
NAVIGATION = [
    ("accueil", "◉", "Tableau de bord", PageTableauDeBord, {ADMIN, CHEF, MAINT}),
    ("equipements", "▣", "Équipements", PageEquipements, {ADMIN, CHEF, MAINT}),
    ("pannes", "⚑", "Pannes", PagePannes, {ADMIN, CHEF, MAINT}),
    ("alertes", "🔔", "Alertes", PageAlertes, {ADMIN, MAINT}),
    ("services", "🏢", "Services", PageServices, {ADMIN}),
    ("reseau", "📡", "Réseau", PageReseau, {ADMIN}),
    ("utilisateurs", "👥", "Utilisateurs", PageUtilisateurs, {ADMIN}),
]


# =======================================================================
#  Fenêtre principale
# =======================================================================

class ApplicationClient(tk.Tk):
    def __init__(self, hote=None):
        super().__init__()
        self.title(f"{config.NOM_APP} · Gestion du parc informatique de {config.ECOLE}")
        appliquer_style(self)
        taille_fenetre(self, 1360, 860)
        self.minsize(px(1100), px(660))
        self.notifications = Notifications(self)
        self.hote_defaut = hote or config.SERVEUR_PAR_DEFAUT
        self.client = None
        self.ecouteur = None
        self.services = []
        self.pages = {}
        self.file = queue.Queue()
        self.after(100, self.traiter_file)
        self.protocol("WM_DELETE_WINDOW", self.quitter)
        self.afficher_connexion()

    # ---- Réseau en arrière-plan ---------------------------------------

    def en_fond(self, travail, suite=None, toujours=None):
        """Exécute travail() dans un thread, puis suite(résultat) dans le thread graphique."""
        def executer():
            try:
                self.file.put((suite, travail(), None, toujours))
            except Exception as e:
                self.file.put((suite, None, e, toujours))
        threading.Thread(target=executer, daemon=True).start()

    def traiter_file(self):
        try:
            while True:
                suite, resultat, erreur, toujours = self.file.get_nowait()
                if toujours:
                    toujours()
                if erreur is not None:
                    self.erreur_reseau(erreur)
                elif suite:
                    suite(resultat)
        except queue.Empty:
            pass
        self.after(100, self.traiter_file)

    def requete(self, *champs, suite=None, message=False, toujours=None):
        """Envoie une commande au serveur ; suite(valeurs, lignes) est appelée si la réponse est OK."""
        if self.client is None:
            return
        client = self.client

        def fin(reponse):
            statut, valeurs, lignes = reponse
            if statut != "OK":
                messagebox.showerror("Le serveur a refusé", " - ".join(valeurs), parent=self)
                return
            if message:
                detail = f"Numéro attribué : {valeurs[1]}" if len(valeurs) > 1 and valeurs[1] else ""
                self.notifier(valeurs[0] if valeurs else "OK", detail, "succes", 4000)
            if suite:
                suite(valeurs, lignes)

        self.en_fond(lambda: client.requete(*champs), fin, toujours)

    def erreur_reseau(self, erreur):
        if self.client is None:
            self.erreur_connexion.config(text=f"⚠  Serveur injoignable : {erreur}")
            return
        messagebox.showerror("Connexion perdue", f"La connexion avec le serveur est perdue :\n{erreur}", parent=self)
        self.deconnecter(envoyer_logout=False)

    def notifier(self, titre, texte="", genre="info", duree=7000):
        self.notifications.afficher(titre, texte, genre, duree)

    # ---- Écran de connexion -------------------------------------------

    def vider(self):
        for widget in self.winfo_children():
            if not isinstance(widget, tk.Toplevel):
                widget.destroy()

    def afficher_connexion(self):
        self.vider()
        self.title(f"{config.NOM_APP} · Gestion du parc informatique de {config.ECOLE}")
        gauche = tk.Canvas(self, highlightthickness=0, bg=C["accent"])
        gauche.place(relx=0, rely=0, relwidth=0.52, relheight=1)
        gauche.bind("<Configure>", lambda e: self.dessiner_vitrine(gauche, e.width, e.height))

        droite = tk.Frame(self, bg=C["carte"])
        droite.place(relx=0.52, rely=0, relwidth=0.48, relheight=1)
        formulaire_ = tk.Frame(droite, bg=C["carte"])
        formulaire_.place(relx=0.5, rely=0.5, anchor="center")

        etiquette(formulaire_, "Bon retour 👋", 22, "bold").pack(anchor="w")
        etiquette(formulaire_, "Connectez-vous pour accéder au parc informatique.", 10,
                  couleur=C["doux"]).pack(anchor="w", pady=(px(2), px(14)))
        self.v_hote = tk.StringVar(value=self.hote_defaut)
        self.v_port = tk.StringVar(value=str(config.PORT_TCP))
        self.v_login = tk.StringVar()
        self.v_mdp = tk.StringVar()

        ligne = tk.Frame(formulaire_, bg=C["carte"])
        ligne.pack(fill="x")
        for texte, var, largeur, cote in (("ADRESSE DU SERVEUR", self.v_hote, 24, "left"),
                                          ("PORT", self.v_port, 7, "right")):
            bloc = tk.Frame(ligne, bg=C["carte"])
            bloc.pack(side=cote, fill="x", expand=cote == "left")
            etiquette(bloc, texte, 8, "bold", C["doux"]).pack(anchor="w", pady=(0, px(4)))
            Champ(bloc, var, largeur=largeur).pack(fill="x", ipady=px(6), padx=(0, px(10)) if cote == "left" else 0)

        # Recherche des serveurs du réseau (UDP broadcast) : un clic sur un résultat remplit l'adresse.
        recherche = tk.Frame(formulaire_, bg=C["carte"])
        recherche.pack(fill="x", pady=(px(6), 0))
        self.lien_recherche = etiquette(recherche, "🔍  Rechercher les serveurs du réseau", 9, "bold",
                                        C["accent"], cursor="hand2")
        self.lien_recherche.pack(side="left")
        self.lien_recherche.bind("<Button-1>", lambda e: self.chercher_serveurs())
        self.etat_recherche = etiquette(recherche, "", 8, couleur=C["tres_doux"])
        self.etat_recherche.pack(side="right")
        self.liste_serveurs = tk.Frame(formulaire_, bg=C["carte"])
        self.liste_serveurs.pack(fill="x")
        champs = {}
        for texte, var, secret in (("IDENTIFIANT", self.v_login, False), ("MOT DE PASSE", self.v_mdp, True)):
            etiquette(formulaire_, texte, 8, "bold", C["doux"]).pack(anchor="w", pady=(px(12), px(4)))
            champs[texte] = Champ(formulaire_, var, secret=secret, largeur=36)
            champs[texte].pack(fill="x", ipady=px(6))
        champs["IDENTIFIANT"].focus_set()

        self.bouton_connexion = Bouton(formulaire_, "Se connecter   →", self.connecter, taille=11)
        self.bouton_connexion.pack(fill="x", pady=(px(18), 0), ipady=px(3))
        self.erreur_connexion = etiquette(formulaire_, "", 9, couleur=C["danger"], wraplength=px(380),
                                          justify="left")
        self.erreur_connexion.pack(anchor="w", pady=(px(10), 0))

        demo = tk.Frame(formulaire_, bg=C["champ"], highlightthickness=1, highlightbackground=C["bord"],
                        padx=px(12), pady=px(10))
        demo.pack(fill="x", pady=(px(6), 0))
        etiquette(demo, "Comptes de démonstration", 9, "bold", fond=C["champ"]).pack(anchor="w")
        for login, mdp, role in config.COMPTES_DEMO:
            if login == "chef_info":
                continue   # trois exemples suffisent à l'écran (un par rôle)
            lien = etiquette(demo, f"●  {login} / {mdp}  —  {LIBELLES_ROLES[role]}", 9,
                             couleur=COULEURS_ROLES[role], fond=C["champ"], cursor="hand2")
            lien.pack(anchor="w")
            lien.bind("<Button-1>", lambda e, l=login, m=mdp: (self.v_login.set(l), self.v_mdp.set(m)))
        etiquette(demo, "(cliquez sur un compte pour le remplir)", 8, couleur=C["tres_doux"],
                  fond=C["champ"]).pack(anchor="w", pady=(px(4), 0))
        self.bind("<Return>", lambda e: self.client is None and self.connecter())
        if not getattr(self, "recherche_faite", False):   # première ouverture : recherche automatique
            self.recherche_faite = True
            self.after(400, self.chercher_serveurs)

    def chercher_serveurs(self):
        """Envoie la question SUPLINK_RECHERCHE en broadcast (dans un thread) et affiche les réponses."""
        self.etat_recherche.config(text="recherche en cours…")
        for w in self.liste_serveurs.winfo_children():
            w.destroy()

        def fin(serveurs):
            if not self.lien_recherche.winfo_exists():
                return   # on s'est connecté entre-temps
            self.etat_recherche.config(text=f"{len(serveurs)} serveur(s) trouvé(s)" if serveurs else
                                       "aucun serveur trouvé · saisissez l'adresse")
            for s in serveurs:
                carte = tk.Frame(self.liste_serveurs, bg=C["champ"], highlightthickness=1,
                                 highlightbackground=C["bord"], padx=px(10), pady=px(6))
                carte.pack(fill="x", pady=(px(4), 0))
                etiquette(carte, "🗄", 12, fond=C["champ"]).pack(side="left", padx=(0, px(8)))
                etiquette(carte, s["nom"], 9, "bold", fond=C["champ"]).pack(side="left")
                etiquette(carte, f"{s['ip']} : {s['port']}", 9, couleur=C["doux"], fond=C["champ"]).pack(side="right")
                rendre_cliquable(carte, lambda s=s, c=carte: self.choisir_serveur(s, c))
            if len(serveurs) == 1:   # un seul serveur : on le choisit directement
                self.choisir_serveur(serveurs[0], self.liste_serveurs.winfo_children()[0])

        self.en_fond(chercher_serveurs, fin)

    def choisir_serveur(self, serveur, carte):
        self.v_hote.set(serveur["ip"])
        self.v_port.set(str(serveur["port"]))
        for c in self.liste_serveurs.winfo_children():
            c.configure(bg=C["champ"])
            for w in c.winfo_children():
                w.configure(bg=C["champ"])
        carte.configure(bg=C["accent_clair"])
        for w in carte.winfo_children():
            w.configure(bg=C["accent_clair"])

    def dessiner_vitrine(self, t, l, h):
        """Panneau gauche : dégradé + petit dessin de réseau (serveur au centre, postes autour)."""
        degrade(t, l, h, [C["marque_sombre"], C["accent"], C["violet"], C["rose"]])
        t.delete("deco")
        marge = px(48)
        dessiner_logo(t, marge, px(30), px(52), texte=True, tags="deco", contour="#fde68a")
        t.create_text(marge + px(66), px(46), text=config.NOM_APP, anchor="w", fill="white",
                      font=police(20, "bold"), tags="deco")
        t.create_text(marge + px(66), px(72), text=f"{config.ECOLE} · {config.SLOGAN.lower()}", anchor="w",
                      fill="#fde68a", font=police(9), tags="deco")
        titre = t.create_text(marge, px(118), text="Gérez tout votre parc informatique, en temps réel.",
                              anchor="nw", fill="white", font=police(24, "bold"), width=l - 2 * marge,
                              tags="deco")
        y = t.bbox(titre)[3] + px(22)
        for texte in ("Inventaire centralisé par service", "Alertes de panne instantanées (UDP)",
                      "Découverte automatique du réseau"):
            t.create_text(marge, y, text="✓", anchor="w", fill="#86efac", font=police(11, "bold"), tags="deco")
            t.create_text(marge + px(24), y, text=texte, anchor="w", fill="#fef3c7", font=police(11), tags="deco")
            y += px(30)
        t.create_text(marge, h - px(30), text="Programmation d'application réseau · Python · TCP / UDP",
                      anchor="w", fill="#fde68a", font=police(9), tags="deco")

        haut, bas = y + px(30), h - px(70)
        rayon = min(l * 0.36, (bas - haut) / 2 - px(30))
        if rayon < px(70):
            return
        cx, cy = l / 2, (haut + bas) / 2
        icones = ["💻", "🖨", "🖥", "📡", "💻", "🔧"]
        for i, icone in enumerate(icones):
            angle = math.radians(i * 60 - 90)
            x, y = cx + rayon * 1.25 * math.cos(angle), cy + rayon * math.sin(angle)
            t.create_line(cx, cy, x, y, fill="#fcd34d", width=2, dash=(6, 5), tags="deco")
            r = px(26)
            t.create_oval(x - r, y - r, x + r, y + r, fill="white", outline="#fde68a", width=4, tags="deco")
            t.create_text(x, y, text=icone, font=police(15), tags="deco")
        r = px(46)
        t.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C["marque_sombre"], outline="#fcd34d", width=5, tags="deco")
        t.create_text(cx, cy - px(8), text="🗄", font=police(20), fill="white", tags="deco")
        t.create_text(cx, cy + px(22), text="SERVEUR", fill="white", font=police(8, "bold"), tags="deco")

    def connecter(self):
        hote, port = self.v_hote.get().strip(), self.v_port.get().strip()
        login, mdp = self.v_login.get().strip(), self.v_mdp.get()
        if not (hote and port.isdigit() and login):
            self.erreur_connexion.config(text="⚠  Remplissez l'adresse, le port et l'identifiant.")
            return
        self.erreur_connexion.config(text="")
        self.bouton_connexion.activer(False)
        self.bouton_connexion.config(text="Connexion en cours…")

        def travail():
            client = ClientReseau(hote, int(port))
            ecouteur = EcouteurAlertes(client.ip_serveur,
                                       callback=lambda ch: self.file.put((self.notification_recue, ch, None, None)))
            ecouteur.start()
            return client, ecouteur, client.requete("LOGIN", login, mdp, ecouteur.port)

        def fin(resultat):
            client, ecouteur, (statut, valeurs, _) = resultat
            if statut != "OK":
                client.fermer()
                ecouteur.arreter()
                self.erreur_connexion.config(text=f"⚠  {' - '.join(valeurs)}")
                return
            self.client, self.ecouteur = client, ecouteur
            self.nom, self.role = valeurs[0].replace("Bienvenue ", "", 1), valeurs[1]
            self.afficher_principal()
            self.notifier(f"Bienvenue, {self.nom} !", f"Connecté en tant que {LIBELLES_ROLES[self.role]}", "succes")

        def reactiver():
            if self.client is None and self.bouton_connexion.winfo_exists():
                self.bouton_connexion.activer(True)
                self.bouton_connexion.config(text="Se connecter   →")

        self.en_fond(travail, fin, reactiver)

    # ---- Écran principal ----------------------------------------------

    def afficher_principal(self):
        self.vider()
        self.unbind("<Return>")
        self.title(f"{config.NOM_APP} · {self.nom} ({LIBELLES_ROLES[self.role]})")

        lateral = tk.Frame(self, bg=C["lateral"], width=px(260))
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        logo = tk.Frame(lateral, bg=C["lateral"], padx=px(22), pady=px(24))
        logo.pack(fill="x")
        dessin_logo(logo, 40, fond=C["lateral"]).pack(side="left")
        textes = tk.Frame(logo, bg=C["lateral"])
        textes.pack(side="left", padx=px(10))
        etiquette(textes, config.NOM_APP, 14, "bold", "white").pack(anchor="w")
        etiquette(textes, f"{config.ECOLE} · parc informatique", 8, couleur=C["lateral_texte"]).pack(anchor="w")

        etiquette(lateral, "MENU", 8, "bold", "#475569", padx=px(24)).pack(anchor="w", pady=(px(8), px(6)))
        self.boutons_nav, self.badges = {}, {}
        for cle, icone, libelle, classe, roles in NAVIGATION:
            if self.role in roles:
                self.creer_entree_nav(lateral, cle, icone, libelle)

        bas = tk.Frame(lateral, bg=C["lateral"], padx=px(16), pady=px(18))
        bas.pack(side="bottom", fill="x")
        profil = tk.Frame(bas, bg=C["lateral_survol"], padx=px(12), pady=px(10))
        profil.pack(fill="x")
        initiales = "".join(m[0] for m in self.nom.split()[:2]).upper() or "?"
        avatar(profil, initiales, COULEURS_ROLES[self.role], 38).pack(side="left")
        textes = tk.Frame(profil, bg=C["lateral_survol"])
        textes.pack(side="left", padx=px(10), fill="x", expand=True)
        nom = self.nom if len(self.nom) <= 16 else self.nom[:15] + "…"
        etiquette(textes, nom, 10, "bold", "white").pack(anchor="w")
        etiquette(textes, LIBELLES_ROLES[self.role], 8, couleur=C["lateral_texte"]).pack(anchor="w")
        Bouton(bas, "Déconnexion", self.deconnecter, "sombre", "⏻").pack(fill="x", pady=(px(10), 0))

        droite = tk.Frame(self, bg=C["fond"])
        droite.pack(side="left", fill="both", expand=True)
        statut = tk.Frame(droite, bg=C["carte"], highlightthickness=1, highlightbackground=C["bord"],
                          padx=px(16), pady=px(6))
        statut.pack(side="bottom", fill="x")
        etiquette(statut, "●", 10, couleur=C["succes"]).pack(side="left")
        etiquette(statut, f"Connecté au serveur {self.client.ip_serveur}:{self.v_port.get()} (TCP)   ·   "
                          f"alertes en écoute sur le port UDP {self.ecouteur.port}", 9,
                  couleur=C["doux"]).pack(side="left", padx=px(6))
        self.zone = tk.Frame(droite, bg=C["fond"])
        self.zone.pack(fill="both", expand=True)

        self.pages = {cle: classe(self) for cle, _, _, classe, roles in NAVIGATION if self.role in roles}
        self.page_active = None
        self.montrer("pannes" if self.role == MAINT else "accueil", actualiser=False)
        self.charger_services()

    def creer_entree_nav(self, parent, cle, icone, libelle):
        cadre = tk.Frame(parent, bg=C["lateral"], cursor="hand2")
        cadre.pack(fill="x", padx=px(12), pady=1)
        barre = tk.Frame(cadre, bg=C["lateral"], width=px(4))
        barre.pack(side="left", fill="y")
        badge = etiquette(cadre, "", 8, "bold", "white", fond=C["lateral"], padx=px(7))
        badge.pack(side="right", padx=px(10))
        texte = etiquette(cadre, f" {icone}   {libelle}", 10, couleur=C["lateral_texte"], fond=C["lateral"],
                          anchor="w", pady=px(10), padx=px(8))
        texte.pack(side="left", fill="x", expand=True)
        self.badges[cle] = badge
        self.boutons_nav[cle] = (cadre, barre, texte, badge)
        for w in (cadre, texte, barre, badge):
            w.bind("<Button-1>", lambda e, c=cle: self.montrer(c))
            w.bind("<Enter>", lambda e, c=cle: self.survol_nav(c, True))
            w.bind("<Leave>", lambda e, c=cle: self.survol_nav(c, False))

    def survol_nav(self, cle, dedans):
        if cle == self.page_active:
            return
        cadre, barre, texte, badge = self.boutons_nav[cle]
        fond = C["lateral_survol"] if dedans else C["lateral"]
        for w in (cadre, texte):
            w.configure(bg=fond)
        if not badge.cget("text"):
            badge.configure(bg=fond)

    def aller(self, cle, **filtres):
        """Ouvre une page en lui donnant des filtres (clic sur le tableau de bord)."""
        if cle in self.pages:
            self.pages[cle].preparer(**filtres)
            self.montrer(cle)

    def montrer(self, cle, actualiser=True):
        if self.page_active:
            self.pages[self.page_active].pack_forget()
        for c, (cadre, barre, texte, badge) in self.boutons_nav.items():
            actif = c == cle
            fond = C["lateral_survol"] if actif else C["lateral"]
            cadre.configure(bg=fond)
            texte.configure(bg=fond, fg="white" if actif else C["lateral_texte"],
                            font=police(10, "bold" if actif else "normal"))
            barre.configure(bg=C["accent"] if actif else fond)
            if not badge.cget("text"):
                badge.configure(bg=fond)
        self.page_active = cle
        self.pages[cle].pack(fill="both", expand=True)
        if actualiser:
            self.pages[cle].actualiser()

    def badge(self, cle, nombre):
        badge = self.badges.get(cle)
        if badge is None:
            return
        if cle == "alertes" and nombre:
            nombre = (int(badge.cget("text") or 0)) + nombre
        if nombre:
            badge.configure(text=str(nombre), bg=C["danger"] if cle == "alertes" else C["accent"])
        else:
            cadre = self.boutons_nav[cle][0]
            badge.configure(text="", bg=cadre["bg"])

    def charger_services(self):
        def fin(_, lignes):
            self.services = [(l[0], l[1]) for l in lignes]
            for page in self.pages.values():
                page.services_changes()
            self.tout_actualiser()
        self.requete("LIST_SERVICES", suite=fin)

    def tout_actualiser(self, sauf=None):
        for page in self.pages.values():
            if page is not sauf:
                page.actualiser()

    def choix_services(self):
        return [f"{i} - {nom}" for i, nom in self.services]

    def choix_depuis_nom(self, nom):
        return next((f"{i} - {n}" for i, n in self.services if n == nom), "")

    @staticmethod
    def id_depuis_choix(choix):
        debut = choix.split(" - ", 1)[0]
        return debut if debut.isdigit() else ""

    # ---- Notifications UDP --------------------------------------------

    def notification_recue(self, champs):
        if self.client is None:
            return
        if champs[0] == "ALERTE" and len(champs) >= 5:
            _, equip, service, message, urgence = champs[:5]
            self.bell()
            genre = "succes" if urgence == "INFO" else "danger"
            self.notifier(f"Alerte {urgence.lower()} · {equip}", f"{service} — {message}", genre, 10000)
            alertes = self.pages.get("alertes")
            if alertes:
                alertes.nouvelle(champs)
                if self.page_active != "alertes":
                    self.badge("alertes", 1)
            self.tout_actualiser(sauf=alertes)
        elif champs[0] == "NOUVEL_APPAREIL" and len(champs) >= 5:
            nom = champs[5] if len(champs) > 5 and champs[5] else champs[3]
            self.notifier("Nouvel appareil sur le réseau", f"{champs[1]} · {nom} ({champs[4]})\n"
                          "Page Réseau pour l'enregistrer.", "info", 10000)

    # ---- Fin de session -----------------------------------------------

    def deconnecter(self, envoyer_logout=True):
        client, ecouteur = self.client, self.ecouteur
        self.client = self.ecouteur = None
        self.pages = {}
        if client:
            try:
                if envoyer_logout:
                    client.requete("LOGOUT")
            except OSError:
                pass
            client.fermer()
        if ecouteur:
            ecouteur.arreter()
        self.afficher_connexion()

    def quitter(self):
        self.deconnecter()
        self.destroy()


if __name__ == "__main__":
    ApplicationClient(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()
