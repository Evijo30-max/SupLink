# Guide d'exécution — SupLink, la gestion des équipements de Sup'PTIC

## 1. Ce qu'il faut

- **Python 3.8 ou plus récent**, installé sur chaque poste. Pour vérifier :
  ```powershell
  python --version
  ```
- **Aucune bibliothèque à installer** : le projet n'utilise que la bibliothèque standard (`socket`, `threading`, `sqlite3`, `subprocess`…).
- Pour l'utiliser à plusieurs : tous les postes doivent être **sur le même réseau** (même Wi-Fi ou même switch).

## 2. Contenu du dossier

| Fichier | À quoi il sert |
|---|---|
| **`lancer_interface.bat`** | **Ouvre le panneau de contrôle** (double-clic) : le plus simple, il lance tout le reste |
| `interface.py` | Le panneau de contrôle : démarrer/arrêter le serveur, ouvrir des clients, tests, démo, documentation |
| `client_graphique.py` | Le client avec fenêtres (connexion, tableau de bord, équipements, pannes, alertes, réseau…) |
| `theme.py` | Couleurs, polices et composants des fenêtres |
| `Documentation_application.docx` / `.pdf` | La documentation pas à pas : chaque bouton, chaque script, chaque protocole |
| `documentation/` | Le générateur de cette documentation, les captures d'écran et les schémas |
| `lancer_serveur.bat` | Démarre le serveur (double-clic) |
| `lancer_client.bat` | Démarre un client (double-clic, demande l'IP du serveur) |
| `lancer_tests.bat` | Lance les tests réseau (le serveur doit tourner) |
| `donnees_demo.py` | Remplit la base avec des services, comptes et équipements d'exemple |
| `serveur.py`, `client.py` | Les deux programmes |
| `protocole.py`, `database.py`, `reseau.py`, `oui.py`, `config.py` | Les modules communs |
| `manuf` | Liste des fabricants (adresse MAC → marque), utilisée par le serveur |
| `allocation.db` | La base de données. Elle est créée toute seule au premier lancement. |
| `alertes.log` | Journal des alertes. Il est créé à la première alerte. |
| `README.md` | Architecture et description complète du protocole |

## 3. Démarrage rapide sur un seul ordinateur

La base est déjà créée et contient les données de démonstration.

### Avec l'interface graphique (recommandé)

1. Double-cliquez sur **`lancer_interface.bat`** : le panneau de contrôle s'ouvre.
2. Carte **Serveur** → **▶ Démarrer**. Le voyant passe au vert et le journal affiche l'activité du serveur.
3. Carte **Clients** → laissez `127.0.0.1` → **Ouvrir un client graphique**. Cliquez autant de fois que vous voulez de clients.
4. Dans le client, cliquez sur un **compte de démonstration** puis **Se connecter**.
5. Carte **Outils** → **Documentation pas à pas (PDF)** explique tout ce qui se passe quand on clique sur chaque bouton.

Pour tout arrêter : **■ Arrêter** dans le panneau, ou fermez-le (il propose d'arrêter le serveur).

### Avec les terminaux (version texte)

1. Double-cliquez sur **`lancer_serveur.bat`**. Laissez la fenêtre ouverte : elle affiche ce qui se passe, comme les connexions, les alertes et les scans.
   - Au tout premier lancement, Windows peut demander d'**autoriser Python** dans le pare-feu. Cochez « Réseaux privés » et cliquez sur **Autoriser**.
2. Double-cliquez sur **`lancer_client.bat`** et appuyez sur **Entrée** pour utiliser `127.0.0.1`.
3. Connectez-vous avec l'un des comptes de la section 4.
4. Pour simuler plusieurs utilisateurs, relancez `lancer_client.bat` autant de fois que nécessaire. Chaque fenêtre est un client indépendant.

En ligne de commande, c'est la même chose. Dans un premier terminal :
```powershell
python serveur.py
```
Dans un second terminal :
```powershell
python client.py
```

Pour **arrêter le serveur** : `Ctrl+C` dans sa fenêtre.

## 4. Comptes de démonstration

| Identifiant | Mot de passe | Rôle | Ce qu'il peut faire |
|---|---|---|---|
| `admin` | `Admin@2026` | administrateur | Tout : services, équipements, utilisateurs, scan du réseau |
| `chef_scol` | `Scol@2026` | chef de service (Scolarité) | Voir le matériel de son service, déclarer une panne |
| `chef_info` | `Info@2026` | chef de service (Informatique) | Idem, pour le service informatique |
| `maint` | `Maint@2026` | maintenance | Recevoir les alertes, faire avancer les pannes |

**Règle des mots de passe** (pour tous les comptes, démonstration comprise) : au moins **8 caractères**, dont **une majuscule**, **un chiffre** et **un caractère spécial** (`@ # ! - _ .`…). Le client et le serveur refusent un mot de passe qui ne la respecte pas. Une ancienne base est mise à jour par `python donnees_demo.py`.

> Avant une vraie utilisation, créez de vrais comptes et changez les mots de passe d'exemple.

## 5. Scénario de démonstration (pour la présentation)

Ouvrez **1 serveur et 3 clients**, si possible sur des postes différents.

1. **Client 1 — `maint`**. Laissez-le sur le menu : c'est lui qui recevra les alertes.
2. **Client 2 — `chef_scol`** :
   - *Équipements de mon service* : seuls les équipements de la Scolarité apparaissent.
   - *Déclarer une panne* : ID `3` (l'imprimante HP), description « Bourrage papier », urgence `urgente`.
   - **Le message `*** ALERTE [URGENTE] ... ***` apparaît aussitôt dans la fenêtre du client maintenance.** C'est l'alerte UDP.
3. **Client 1 — `maint`** :
   - *Pannes*, puis *Changer le statut d'une panne* : `en cours`, puis `resolue`.
   - L'équipement passe de « en panne » à « en maintenance », puis redevient « fonctionnel ».
   - *Journal des alertes* relit les alertes en TCP, au cas où un datagramme UDP se serait perdu.
4. **Client 3 — `admin`** :
   - *Équipements : compter par service*.
   - *Réseau : scanner* (Entrée = réseau du serveur). En 10 à 15 secondes s'affichent les appareils allumés, avec leur **nom** (par exemple `Android_74N9849C.local`, trouvé par mDNS), leur adresse MAC, leur fabricant, leurs **ports ouverts** et la mention **NOUVEAU** s'ils ne sont pas dans la base.
   - *Réseau : fiche d'un appareil* : donnez l'IP de la box (souvent `.1`). Vous voyez ses noms (DNS, NetBIOS, mDNS) et ses services, par exemple `SSH-2.0-OpenSSH_8.4` ou le titre de sa page web.
   - *Réseau : enregistrer un appareil détecté* : donnez une IP trouvée par le scan, un type et un service. L'appareil devient un équipement **supervisé**.
   - Dans le client graphique, la page **Réseau** montre la même chose : le compteur « x/y en ligne », et une fiche à onglets par double-clic.
   - *Réseau : réveiller un PC (Wake on LAN)* : donnez la MAC d'un PC éteint, relié par câble et dont le Wake on LAN est activé dans le BIOS. Il s'allume.
5. **Surveillance automatique** : débranchez ou éteignez l'appareil supervisé. Après 3 pings ratés, soit environ 1 min 30, il passe **hors ligne** et une alerte `Ne repond plus` arrive chez la maintenance, sans que personne ne l'ait signalée. Rallumez-le : l'alerte « De nouveau en ligne » arrive et la panne est fermée automatiquement.
6. Dans la fenêtre du serveur, montrez les noms de threads entre crochets, par exemple `[client-192.168.1.20:52144]` et `[surveillance]`. Ils prouvent qu'il y a un thread par client.

## 6. Utilisation sur plusieurs ordinateurs

### a) Trouver l'adresse IP du serveur
Au démarrage, le serveur affiche `IP de la machine : 192.168.x.x`. Sinon, sur le poste serveur :
```powershell
ipconfig
```
Prenez l'« Adresse IPv4 » de la carte connectée au réseau commun (Wi-Fi ou Ethernet). Ignorez les cartes « VMware » et « VirtualBox ».

### b) Copier le dossier sur les postes clients
Chaque client a seulement besoin de `client.py`, `protocole.py`, `config.py` et `lancer_client.bat`. Le plus simple est de copier tout le dossier.

### c) Lancer le client vers le serveur
Double-cliquez sur `lancer_client.bat` et tapez l'IP du serveur. Ou en ligne de commande :
```powershell
python client.py 192.168.1.207
```
(remplacez par l'IP du serveur).

### d) Pare-feu Windows
Si un client n'arrive pas à se connecter, ou si les alertes n'arrivent pas, ouvrez **PowerShell en administrateur** (clic droit, « Exécuter en tant qu'administrateur ») et tapez les commandes ci-dessous.

**Sur le poste serveur** : autoriser les connexions TCP sur le port 5000.
```powershell
New-NetFirewallRule -DisplayName "Allocation - serveur TCP 5000" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Any
```

**Sur chaque poste client** : autoriser Python à recevoir les alertes UDP.
```powershell
New-NetFirewallRule -DisplayName "Allocation - alertes UDP" -Direction Inbound -Protocol UDP -Program (Get-Command python).Source -Action Allow -Profile Any
```

**Facultatif, sur les postes à surveiller** : accepter le ping.
```powershell
New-NetFirewallRule -DisplayName "Allocation - ping" -Direction Inbound -Protocol ICMPv4 -IcmpType 8 -Action Allow -Profile Any
```

Pour retirer ces règles après la présentation :
```powershell
Remove-NetFirewallRule -DisplayName "Allocation - *"
```

## 7. Lancer les tests réseau

Le serveur doit être lancé. Double-cliquez sur `lancer_tests.bat`, ou :
```powershell
python test_clients.py 127.0.0.1 10
```
Les deux derniers paramètres sont l'IP du serveur et le nombre de clients simultanés. Résultat attendu : que des `[OK]`.

1. 10 clients en parallèle, 0 erreur.
2. L'alerte UDP est reçue juste après la déclaration de panne.
3. Un client qui se coupe au milieu d'un message ne bloque pas le serveur.
4. Un message envoyé en plusieurs morceaux, et deux messages collés, sont bien séparés grâce au `\n`.

Les tests créent puis suppriment eux-mêmes un service et un équipement « Test ».

## 8. Réglages (`config.py`)

| Paramètre | Défaut | Effet |
|---|---|---|
| `PORT_TCP` | 5000 | Port du serveur. Il doit être le même sur tous les postes. |
| `RESEAU_A_SCANNER` | `None` | Réseau scanné, par exemple `"192.168.1.0/24"`. `None` = réseau du serveur. |
| `INTERVALLE_SURVEILLANCE` | 30 s | Temps entre deux tours de ping |
| `ECHECS_AVANT_ALERTE` | 3 | Nombre de pings ratés de suite avant l'alerte « hors ligne » |
| `INTERVALLE_SCAN_AUTO` | 600 s | Scan automatique du réseau (0 = désactivé) |

Pour une démonstration plus rapide, mettez par exemple `INTERVALLE_SURVEILLANCE = 10` et `ECHECS_AVANT_ALERTE = 2`, puis relancez le serveur.

## 9. Liste des fabricants (fichier `manuf`)

Le dossier contient le fichier **`manuf`**, la liste des fabricants publiée par Wireshark et construite à partir du registre de l'IEEE. Le serveur le charge au démarrage et affiche `Base OUI : 58931 préfixes de fabricants connus`. Si le fichier est absent, `oui.py` se contente d'une quinzaine de fabricants.

Pour mettre la liste à jour (elle évolue chaque semaine) :
```powershell
Invoke-WebRequest https://www.wireshark.org/download/automated/data/manuf -OutFile manuf
```
(à lancer dans le dossier du projet, puis relancer le serveur).

`oui.py` sait aussi lire le fichier officiel de l'IEEE, `oui.txt`, s'il est placé dans le dossier et que `manuf` est absent.

Les fabricants des équipements déjà enregistrés ne changent pas. Seuls les nouveaux scans et les nouveaux ajouts en profitent.

## 10. Version exécutable (.exe), sans Python

Le dossier **`executables`** contient :

| Fichier | Rôle |
|---|---|
| `SupLink_Panneau.exe` | Le panneau de contrôle (lance les deux autres) |
| `SupLink_Serveur.exe` | Le serveur. Aussi : `--client [ip]` (client terminal), `--tests [ip n]`, `--demo` |
| `SupLink_Client.exe` | Le client graphique. **Ce seul fichier suffit sur un poste client.** |
| `manuf`, `allocation.db`, `alertes.log` | Les données du serveur (à garder à côté de `SupLink_Serveur.exe`) |

- **Poste serveur** : copiez tout le dossier `executables`, double-cliquez sur `SupLink_Panneau.exe`, puis **▶ Démarrer**.
- **Postes clients** : copiez seulement `SupLink_Client.exe`, double-cliquez, tapez l'IP du serveur et vos identifiants.
- Windows SmartScreen peut dire « Windows a protégé votre ordinateur » (fichier non signé) : **Informations complémentaires → Exécuter quand même**.
- La version .exe a **sa propre base** (`executables\allocation.db`), distincte de celle de la version Python.

Après une modification du code, reconstruisez les .exe (environ 2 minutes, la base du dossier `executables` est conservée) :
```powershell
python construire_executables.py
```

### Démarrer et arrêter le serveur (.exe)

- **Démarrer** : double-clic sur `SupLink_Serveur.exe`. Une fenêtre noire affiche le journal. **Laissez-la ouverte** : fermer la fenêtre arrête le serveur.
- **Arrêter** : **Ctrl+C** dans cette fenêtre, ou fermez-la, ou bouton **■ Arrêter** du panneau de contrôle. Ce bouton marche aussi pour un serveur lancé par double-clic : le voyant est alors orange, « lancé ailleurs ».
- **Un seul serveur à la fois** : un deuxième serveur ne peut pas prendre le port 5000. Sa fenêtre affiche « Le port TCP 5000 est déjà utilisé » et attend que vous appuyiez sur Entrée.

### Trouver le serveur depuis un poste client

À l'ouverture de `SupLink_Client.exe`, le client **cherche tout seul les serveurs** du réseau local. Il envoie une question en UDP broadcast sur le port 5001, et chaque serveur répond avec son nom et son adresse. Cliquez sur le serveur voulu : l'adresse et le port se remplissent. Le lien « 🔍 Rechercher les serveurs du réseau » relance la recherche.

## 10 bis. La documentation pas à pas (Word + PDF)

`Documentation_application.docx` et `Documentation_application.pdf` expliquent, pour chaque bouton, quel script est lancé, comment, quels messages réseau partent (TCP, UDP, ICMP, ARP) et toutes les étapes, avec captures d'écran et schémas. Pour les régénérer après une modification de l'application, ajoutez une ligne dans `HISTORIQUE` (en haut de `documentation/generer_documentation.py`), fermez le document dans Word, puis :
```powershell
python documentation\generer_documentation.py
```
Il faut `python-docx` et `Pillow` (`python -m pip install python-docx pillow`) et Microsoft Word pour produire le PDF. L'application elle-même n'en a pas besoin.

## 11. Repartir de zéro

Arrêtez le serveur, supprimez `allocation.db` et `alertes.log`, puis :
```powershell
python donnees_demo.py
```
Sans cette commande, le serveur recrée une base vide avec seulement le compte `admin` / `Admin@2026`.

## 12. Problèmes fréquents

| Symptôme | Cause probable / solution |
|---|---|
| `Impossible de joindre le serveur` | Le serveur n'est pas lancé, l'IP est mauvaise, ou le pare-feu du serveur bloque le port 5000 (voir 6.d). |
| `OSError: [WinError 10048]` au démarrage du serveur | Un serveur tourne déjà. Fermez l'autre fenêtre. |
| Les alertes n'apparaissent pas chez la maintenance | Pare-feu du poste client (règle UDP, voir 6.d). Les alertes restent visibles dans *Journal des alertes*. |
| Le scan trouve peu d'appareils | Beaucoup d'appareils bloquent le ping. Ceux qui répondent à ARP apparaissent quand même. Lancez le scan une deuxième fois. |
| Un appareil n'a pas de nom | Il ne répond ni au DNS, ni à NetBIOS, ni à mDNS. C'est normal pour certains appareils. Réessayez plus tard avec « Analyser à nouveau ». |
| « Allumer » (Wake on LAN) ne fait rien | Le PC doit être branché sur secteur, relié **par câble** au même réseau que le serveur, avec le Wake on LAN activé dans le BIOS et dans les réglages de sa carte réseau. |
| `SupLink_Serveur.exe` s'ouvre et se ferme aussitôt | Un serveur tourne déjà (parfois caché, sans fenêtre) et occupe le port 5000. Ouvrez le panneau de contrôle et cliquez sur **■ Arrêter** : il trouve ce serveur et l'arrête. Depuis la version 1.7, la fenêtre reste ouverte et affiche le message d'erreur. |
| « Aucun serveur trouvé » sur l'écran de connexion | Le serveur n'est pas démarré, il est sur un autre réseau, ou le pare-feu bloque l'UDP (port 5001). Tapez l'adresse du serveur à la main. |
| Le scan ne voit pas le bon réseau | Le serveur a plusieurs cartes réseau (VMware…). Indiquez le réseau à la main, par exemple `192.168.1.0/24`. |
| Fabricant « Inconnu » | Vérifiez que le fichier `manuf` est bien dans le dossier du serveur (section 9). Une adresse « aléatoire » (téléphone, VM) n'a pas de fabricant. |
| `python` n'est pas reconnu | Python n'est pas dans le PATH. Réinstallez-le en cochant « Add Python to PATH ». |
