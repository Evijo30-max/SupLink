# SupLink — gestion des équipements de Sup'PTIC (application client-serveur)

Projet du cours **Programmation d'application réseau** (Python 3, bibliothèque standard uniquement).

## Fichiers

| Fichier | Rôle |
|---|---|
| `serveur.py` | Serveur central : TCP (un thread par client), alertes UDP, surveillance, scan |
| `client.py` | Client en mode terminal avec un menu par rôle |
| `protocole.py` | Règles du protocole, partagées par le client et le serveur (`\n`, `;`, lecture du flux TCP) |
| `database.py` | Base SQLite (5 tables) et hachage des mots de passe |
| `reseau.py` | Ping, test de port, table ARP, scan parallèle, réveil Wake on LAN |
| `identification.py` | Nom d'un appareil (DNS inverse, NetBIOS UDP 137, mDNS multicast UDP 5353), services ouverts et leurs annonces, type deviné |
| `oui.py` | Fabricant d'un appareil à partir du début de son adresse MAC |
| `config.py` | Ports, intervalles, chemins |
| `test_clients.py` | Tests réseau : plusieurs clients, alerte UDP, coupure brutale, messages fragmentés |
| `client_graphique.py` | Client graphique (Tkinter) : même protocole, réseau dans des threads, alertes UDP en notifications |
| `interface.py` | Panneau de contrôle qui lance les scripts (`subprocess`) et affiche le journal du serveur |
| `theme.py` | Thème visuel des fenêtres |
| `creer_logo.py`, `logo_suplink.png`, `logo_suplink.ico` | Logo SupLink (icônes des fenêtres et des .exe) ; nom et slogan dans `config.py` |
| `construire_executables.py`, `lanceur_serveur.py` | Fabrication des .exe (PyInstaller) dans `executables/` |
| `documentation/generer_documentation.py` | Produit `Documentation_application.docx` et `.pdf` (à relancer à chaque modification) |
| `documentation/generer_fiche_revision.py` | Produit `Fiche_revision_SupLink.docx` et `.pdf` : questions/réponses pour préparer l'oral |

## Lancer

Le plus simple : double-cliquer sur **`lancer_interface.bat`** (panneau de contrôle). Voir `GUIDE_EXECUTION.md`.

En ligne de commande :

```powershell
python serveur.py
```
Au premier démarrage, la base `allocation.db` et le compte **admin / Admin@2026** sont créés.

Sur chaque poste client (même réseau) :
```powershell
python client.py 192.168.1.10
```
(remplacer par l'IP affichée par le serveur ; sans argument, le client **cherche les serveurs du réseau** en UDP broadcast et propose de choisir).

Pour **arrêter** le serveur : Ctrl+C dans sa fenêtre, ou fermer la fenêtre, ou le bouton « ■ Arrêter » du panneau (qui arrête aussi un serveur lancé ailleurs).

Tests, pendant que le serveur tourne :
```powershell
python test_clients.py 127.0.0.1 10
```

> Pare-feu Windows : autoriser Python sur le port TCP 5000 du serveur et en UDP sur les clients,
> sinon les connexions des autres postes et les alertes seront bloquées.

## Architecture réseau

```
 [Client admin]     [Client chef]     [Client maintenance]
   |  ^               |                 |  ^
   |  | UDP           |                 |  | UDP (alertes)
   v  |               v                 v  |
 ===== TCP 5000 : commandes / réponses =====
              [ SERVEUR ]
   thread accept() -> 1 thread par client
   thread surveillance (ping toutes les 30 s)
   thread scan-auto (toutes les 10 min)
   thread decouverte (UDP 5001 : « où est le serveur ? »)
              |
        [ SQLite allocation.db ]      alertes.log
```

- **TCP**, pour les échanges qui doivent arriver à coup sûr : connexion, inventaire, pannes. La connexion reste ouverte pendant toute la session.
- **UDP**, pour les alertes en temps réel. Au `LOGIN`, le client donne le port UDP sur lequel il écoute. Le système choisit ce port, ce qui permet de lancer plusieurs clients sur le même poste. Le serveur envoie l'alerte à l'adresse IP de la connexion TCP du client, sur ce port. UDP ne garantit pas l'arrivée : chaque alerte est donc aussi écrite dans `alertes.log`, et la maintenance peut la relire en TCP avec `LIST_ALERTES`.
- **Threads** : chaque client a son propre thread, si bien qu'un `SCAN` de quelques secondes ne bloque que le client qui l'a demandé. La base est partagée entre tous les threads et protégée par un verrou (`threading.Lock`).

## Le protocole

- 1 message = 1 ligne UTF-8 terminée par `\n`. TCP est un flux sans frontières entre les messages : le `\n` indique où chaque message se termine.
- Champs séparés par `;`. Un `;` présent dans une valeur est remplacé par `,`.
- Réponses : `OK;...`, `ERREUR;message`, ou `LISTE;n` suivie de `n` lignes.

| Commande | Rôles | Réponse |
|---|---|---|
| `LOGIN;login;mdp[;port_udp]` | tous | `OK;Bienvenue X;role;service_id` |
| `LOGOUT` | tous | `OK` |
| `ADD_SERVICE;nom;localisation` | admin | `OK;...;id` |
| `LIST_SERVICES` | tous | `LISTE` : id;nom;localisation;nb_equipements |
| `DEL_SERVICE;id` | admin | `OK` |
| `ADD_USER;nom;login;mdp;role[;service_id]` | admin | `OK;...;id` |
| `LIST_USERS` | admin | `LISTE` : id;nom;login;role;service |
| `ADD_EQUIP;type;marque;num_serie;service_id[;date;ip;mac]` | admin | `OK;...;id` |
| `MOD_EQUIP;id;champ;valeur` | admin | `OK` |
| `DEL_EQUIP;id` | admin | `OK` |
| `LIST_EQUIP;service_id\|*` | tous (chef : son service) | `LISTE` : id;type;marque;serie;service;etat;ip;mac;fabricant;supervise;derniere_reponse |
| `COUNT;service_id\|*` | tous | `LISTE` : service;total;hors_service |
| `SEARCH;texte` | tous | `LISTE` (comme `LIST_EQUIP`) |
| `DECLARE_PANNE;id_equip;description;faible\|moyenne\|urgente` | tous | `OK;...;id_panne` + alerte UDP |
| `UPDATE_PANNE;id;signalee\|en cours\|resolue` | admin, maintenance | `OK` |
| `LIST_PANNES[;tous]` | tous | `LISTE` : id;equipement;service;date;description;urgence;statut;declarant |
| `LIST_ALERTES[;n]` | admin, maintenance | `LISTE` : date;ALERTE;equipement;service;message;urgence |
| `SCAN[;reseau/masque]` | admin | `LISTE` : ip;nom;mac;fabricant;type;en_ligne;connu\|NOUVEAU;ports;premiere_vue;derniere_vue |
| `LIST_APPAREILS` | admin | `LISTE` (comme `SCAN`) : tous les appareils déjà vus |
| `LIST_DETECTES` | admin | `LISTE` : ip;mac;fabricant;type;nom (pas encore dans l'inventaire) |
| `DETAIL_APPAREIL;ip` | admin | `LISTE` : `INFO;rubrique;valeur` et `SERVICE;port;service;annonce` |
| `ANALYSER_APPAREIL;ip` | admin | comme `DETAIL_APPAREIL`, après une nouvelle analyse |
| `VALIDER_APPAREIL;ip;type;service_id[;marque]` | admin | `OK;...;id` |
| `REVEILLER;mac\|ip` | admin, maintenance | `OK;Paquet magique envoyé à ...` (Wake on LAN) |

Recherche des serveurs (écran de connexion, client terminal lancé sans adresse) :
```
client  -> broadcast 255.255.255.255:5001 (UDP) : SUPLINK_RECHERCHE
serveur -> client (UDP)                         : SUPLINK_SERVEUR;DESKTOP-9HGO62B;5000;192.168.1.207
```

Messages UDP envoyés par le serveur :
```
ALERTE;Imprimante HP (#3);Scolarité;Ne repond plus;URGENT      -> maintenance + admin
NOUVEL_APPAREIL;192.168.1.42;A4:5E:60:12:34:56;Dell;Ordinateur;PC-COMPTA -> admin
```

## Découverte et surveillance

- **Scan** : les adresses du réseau /24 reçoivent un ping en parallèle (64 threads), puis le serveur lit la table **ARP** du système pour obtenir les adresses MAC. Un appareil dont le pare-feu bloque le ping apparaît quand même s'il a répondu à la requête ARP.
- **Identification** (`identification.py`) : pour chaque appareil trouvé, en parallèle :
  - le **nom** par DNS inverse, NetBIOS (UDP 137, PC Windows) et mDNS (question UDP en **multicast** vers 224.0.0.251:5353 : téléphones, imprimantes, Mac) ;
  - les **services** : connexion TCP sur 14 ports courants, puis lecture de l'annonce (bannière SSH/FTP, titre de la page web obtenu par une requête `GET` HTTP écrite à la main) ;
  - le **type** deviné à partir des ports (9100 → imprimante, 135/445/3389 → PC Windows, 53 → box…), du nom et du fabricant.
- **Appareils gardés dans la base** (table `appareil`) : « vu la première / dernière fois », en ligne ou hors ligne. La page Réseau affiche le compteur « x/y en ligne » et une fiche à onglets (Général, Réseau, Services) par appareil.
- **Wake on LAN** : `REVEILLER` envoie le « paquet magique » (6 × `FF` + 16 × l'adresse MAC) en **UDP broadcast** sur les ports 9 et 7 ; la carte réseau du PC éteint le reconnaît et allume la machine.
- **Ping sans droits administrateur** : on appelle la commande `ping` du système. Si le ping échoue, on tente une connexion TCP sur quelques ports courants. Une réponse « connexion refusée » prouve que l'appareil est allumé.
- **Surveillance** : toutes les 30 s, chaque équipement supervisé (celui qui a une IP) reçoit un ping. Après 3 échecs de suite, il passe « hors ligne », une panne « système » est créée et une alerte part. Quand l'appareil revient, la panne est résolue automatiquement.
- **Fabricant** : au démarrage, le serveur charge le fichier `manuf` de Wireshark, construit à partir du registre IEEE (environ 59 000 préfixes de 24, 28 et 36 bits). Sans ce fichier, il lit `oui.txt` (format officiel IEEE) ou, à défaut, l'échantillon contenu dans `oui.py`.
