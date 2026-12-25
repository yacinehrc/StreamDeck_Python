# Y-LAB Monitor

Dashboard de supervision du homelab. Il n'affiche que ce qu'il mesure : aucune machine n'est écrite à l'avance.

## 1. Installer le serveur

Sur la machine Debian qui reste allumée (le HP aujourd'hui, le Lenovo plus tard) :

```bash
unzip ylab-monitor.zip && cd ylab-monitor
sudo bash install-serveur.sh
```

Le script demande un mot de passe pour le dashboard, puis l'adresse et le mot de passe du switch.
Ouvre ensuite `http://IP-DU-SERVEUR:8099`. L'agent de cette machine est installé en même temps.

Changer un mot de passe plus tard : `sudo ylab-setup`.

### Sur Windows, sans attendre

1. Installe Python depuis python.org, si tu ne l'as pas.
2. Double-clique sur `Demarrer-Windows.bat`. Il demande les mots de passe la première fois, puis ouvre le dashboard. Garde sa fenêtre ouverte.
3. Double-clique sur `Installer-agent-Windows.bat` et réponds `O` à la question sur les capteurs : RAM, stockage et températures de ce PC arrivent dans le dashboard.

Si Windows demande une autorisation réseau pour Python, accepte pour les réseaux privés, sinon les autres machines ne pourront pas envoyer leurs mesures.

## 2. Ajouter une machine

1. Branche-la au switch : le pop-up « Nouvel appareil détecté » apparaît.
2. Donne-lui un nom.
3. Sur sa page, copie la commande Linux ou Windows et lance-la sur la machine. RAM, stockage et températures arrivent en quelques secondes.

Sur un Debian minimal, installe d'abord `curl` et `sudo`. Sur Proxmox, connecté en root, retire `sudo` de la commande.

## Donner un nom à un appareil

Clique sur un port du switch, ou sur le crayon d'une carte : tu changes le nom et l'icône.
Si la machine est éteinte ou le port vide, le nom est gardé pour le port, puis proposé quand un appareil y apparaît.

## Mettre à jour

Décompresse la nouvelle archive et relance `sudo bash install-serveur.sh`. Noms, mots de passe et historique sont conservés.

## Températures

| Composant | Linux | Windows |
|---|---|---|
| Processeur, carte mère | sondes du noyau | LibreHardwareMonitor et le pilote PawnIO |
| RAM | sonde des barrettes (`jc42`, `spd5118`) | LibreHardwareMonitor |
| Disques internes | noyau et `smartctl` | SMART de Windows, puis `smartctl` |
| Disques USB (DAS) | `smartctl` | `smartctl` |
| Carte NVIDIA | `nvidia-smi` | `nvidia-smi` |

L'installateur Windows propose d'installer LibreHardwareMonitor, PawnIO et smartmontools. Les disques sont lus toutes les 5 minutes, et un disque en veille n'est pas réveillé.
Certains boîtiers USB bloquent la lecture SMART : le dashboard affiche alors « pas de sonde ».
La RAM n'a une température que si les barrettes ont une sonde.

## Stream Deck

StreamDeck Python peut afficher ce dashboard dans sa page Homelab : ⚙, onglet Homelab, puis l'adresse et le mot de passe du dashboard.

## Électricité

- Mesuré : la puce du processeur (Intel, AMD) et la carte NVIDIA.
- Estimé : le reste de la machine, les disques et les pertes de l'alimentation. C'est indiqué « estimation ».
- Avec un wattmètre, clique sur « Modifier » et saisis la valeur : elle remplace l'estimation. C'est aussi la façon de compter la box ou la TV.
- Prix par défaut : 0,2001 €/kWh, Tarif Bleu EDF Base 3 ou 6 kVA, TTC, depuis le 1er août 2026. « Régler le tarif » le change.
- Les kWh sont comptés quand le serveur tourne. L'abonnement n'est pas inclus.

## Déménager du HP vers le Lenovo

Installe le serveur sur le Lenovo, puis relance la commande d'agent de chaque machine : elle remplace l'ancienne adresse.
Pour garder noms et historique, arrête `ylab-monitor` des deux côtés et copie `/var/lib/ylab-monitor` avant (`sudo chown -R ylab:ylab /var/lib/ylab-monitor` après la copie).

## Dépannage

- `journalctl -u ylab-monitor -f` : le serveur. `journalctl -u ylab-agent -f` : l'agent.
- `python3 agent.py --print` : ce que l'agent arrive à lire.
- « Mot de passe du switch refusé » : le serveur n'insiste pas, pour ne pas verrouiller le switch. Lance `sudo ylab-setup`.
- Refaire le test du pop-up avec un appareil connu : éteins-le, « Oublier » sur sa page, rallume-le.

## Sécurité

Le dashboard est en http, pour ton réseau local et Tailscale. Ne le publie pas avec Cloudflare.
Le mot de passe du switch est dans `/var/lib/ylab-monitor/config.json`, lisible seulement par le service.
Le serveur ne fait que lire le switch, il ne change aucun réglage.

Désinstaller un agent : `sudo bash install-agent.sh --remove` sous Linux, `.\install-agent.ps1 -Remove` sous Windows en administrateur.
