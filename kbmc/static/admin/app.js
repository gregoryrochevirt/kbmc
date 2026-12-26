// kbmc — interface d'administration de l'appliance (français / anglais, thème Auto / Clair / Sombre).
import { langue as langueCourante, selecteurs, brancherSelecteurs, suivreSysteme, themeEffectif } from '/static/commun/prefs.js';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let csrf = '', moi = null, PUB = {};
let langue = langueCourante();

const T = {
  fr: {
    connexion: 'Connexion', utilisateur: 'Utilisateur', mdp: 'Mot de passe',
    entrer: 'Se connecter', deconnexion: 'Déconnexion', code: 'Code d\'enrôlement',
    nouveau_mdp: 'Nouveau mot de passe (12 caractères minimum)', confirmer: 'Confirmation', valider: 'Valider',
    premier_acces: 'Premier accès', code_aide: 'Saisir le code d\'enrôlement affiché sur la console de la VM.',
    creer_compte: 'Créer le compte administrateur', identifiant_admin: 'Identifiant administrateur',
    identifiant_aide: 'Minuscules, 3 à 32 caractères, lettre en tête, puis lettres, chiffres, « _ » ou « - ».',
    activer_2fa: 'Activer la double authentification', activer_2fa_case: 'Activer la double authentification (TOTP)',
    activer_2fa_aide: 'Recommandé : code à 6 chiffres de l\'application d\'authentification à chaque connexion.',
    activer: 'Activer', code_6: 'Code à 6 chiffres affiché par l\'application', secret_totp: 'Secret TOTP',
    secret_aide: 'À saisir dans l\'application si le QR code ne peut pas être scanné.', uri_otp: 'URI otpauth',
    compte_cree: 'Compte administrateur créé : se connecter.', totp_active: 'Double authentification activée.',
    totp_desactive: 'Double authentification désactivée.', mdp_change: 'Mot de passe changé.', plus_tard: 'Plus tard',
    mdp_ovf_aide: 'Ce mot de passe a été donné au déploiement : il reste lisible dans les options vApp de la VM. Le changer maintenant ? Le compte console kbmc-ops prend le même mot de passe.',
    totp_requis: 'Saisir le code à 6 chiffres de l\'application d\'authentification.',
    double_auth: 'Double authentification', secours: 'Mot de passe oublié : console de la VM, compte kbmc-ops, puis « sudo kbmc-ctl reset-admin ».',
    tableau: 'Tableau de bord', bmcs: 'BMC simulées', nouvelle: 'Nouvelle BMC', hyperviseurs: 'Hyperviseurs', medias: 'Cache de médias',
    requetes: 'Journal des requêtes', audit: 'Journal d\'audit', config: 'Configuration', comptes: 'Accès & sécurité', schema: 'Schémas',
    exploitation: 'Exploitation', administration: 'Administration', aucune_bmc: 'Aucune BMC simulée. Déclarez un hyperviseur puis lancez l\'assistant.',
    vm: 'VM liée', ip: 'IP dédiée', alim: 'Alimentation', ouvrir: 'Ouvrir l\'interface de la BMC', modifier: 'Modifier', supprimer: 'Supprimer',
    ecoutes: 'Écoutes', media: 'Média virtuel', aucun: 'aucun', enregistrer: 'Enregistrer', annuler: 'Annuler',
    adresse: 'Adresse (nom DNS ou IP)', port: 'Port', empreinte: 'Empreinte SHA-256 du certificat', lire_empreinte: 'Lire l\'empreinte',
    prefixe: 'Préfixe obligatoire des noms de VM (périmètre)', hotes: 'Hôtes autorisés (séparés par des virgules)', centres: 'Centres de données autorisés',
    datastore: 'Datastore du cache de médias', identifiant: 'Identifiant', privileges: 'Privilèges manquants', aucun_manque: 'aucun',
    etape1: '1. Solution BMC', etape2: '2. VM de l\'inventaire', etape3: '3. IP dédiée et certificat', suivant: 'Suivant', precedent: 'Précédent',
    solution: 'Solution simulée', modele: 'Modèle de serveur', licence: 'Licence', firmware: 'Version du micrologiciel', sans_media: 'sans média virtuel ni console',
    service_tag: 'Numéro de série (Service Tag)', hyperviseur: 'Hyperviseur', choisir_vm: 'Choisissez la VM qui jouera le serveur physique',
    nom_dns: 'Nom DNS de la BMC', passerelle: 'Passerelle', verifier: 'Vérifier que l\'adresse est libre', libre: 'adresse libre', occupee: 'adresse occupée',
    certificat: 'Certificat', autosigne: 'Auto-signé généré par kbmc (CN = nom DNS, SAN = IP)', importer: 'Importer un certificat et sa clé (PEM)',
    compte_root: 'Compte administrateur de la BMC', creer: 'Créer la BMC simulée', sol: 'Port série réseau de la VM (SOL, facultatif)',
    taille: 'Taille', source: 'Source', utilise: 'Dernière utilisation', purger: 'Purger', occupation: 'Occupation',
    non_impl: 'Requêtes non implémentées seulement', synthese: 'Synthèse des requêtes non implémentées', date: 'Date', proto: 'Protocole',
    client: 'Client', requete: 'Requête', statut: 'Statut', outil: 'Outil', acteur: 'Acteur', action: 'Action', cible: 'Cible', detail: 'Détail',
    exporter: 'Exporter', phrase: 'Phrase de passe pour inclure les secrets chiffrés (facultatif, 12 caractères au moins)',
    importer_cfg: 'Importer un fichier de configuration', apercu: 'Aperçu des différences', appliquer: 'Appliquer', fichier: 'Fichier',
    aucune_diff: 'Aucune différence.', sections: 'Sections modifiées', avant: 'Avant', apres: 'Après', chemin: 'Chemin',
    mon_compte: 'Mon compte', changer_mdp: 'Changer de mot de passe', actuel: 'Mot de passe actuel', activer_totp: 'Activer la double authentification',
    retirer_totp: 'Désactiver la double authentification', totp_actif: 'Double authentification active', scanner: 'Scanner le QR code avec l\'application d\'authentification, puis saisir le code affiché.',
    autres_comptes: 'Comptes locaux', role: 'Rôle', ajouter: 'Ajouter', fait: 'Fait.', confirmer_suppr: 'Supprimer définitivement ?',
    schema_intro: 'Schémas dessinés avec les valeurs réelles de l\'appliance (état des VM relu à l\'affichage).', rafraichir: 'Rafraîchir',
    pied: 'kbmc — simulateur de BMC, logiciel libre (AGPL-3.0-or-later). Les noms de produits cités décrivent une compatibilité ; kbmc n\'est affilié à aucun éditeur.',
    unites: 'o Kio Mio Gio Tio', firmware_vm: 'Micrologiciel', cle_privee: 'Clé privée (PEM)', datastores: 'Datastores',
    schema_json: 'Schéma JSON', secrets_manquants: 'Secrets manquants',
    erreurs: 'Erreurs récentes du service', services: 'Services', on: 'allumée', off: 'éteinte', inconnu: 'inconnu',
    mdp_differents: 'Les deux mots de passe diffèrent.', session_expiree: 'Session expirée : reconnectez-vous.',
    media_telechargement: 'téléchargement', media_depot: 'dépôt sur le datastore', media_montage: 'montage', media_erreur: 'erreur',
    ports_releve: 'Relevé interne des ports en écoute', ports_releve_p: 'Sockets en écoute relevées dans l\'appliance à l\'ouverture de la page, comparées aux ports ouverts ci-dessus (adresses de bouclage exclues). Lecture seule.',
    rafraichir_releve: 'Relever', releve_conforme: 'Conforme aux ports ouverts', releve_manquants: 'Attendus mais absents', releve_inattendus: 'En écoute hors des ports ouverts', processus: 'Processus', adresse_locale: 'Adresse locale',
    ports: 'Ports', a_propos: 'À propos', service: 'Service',
    ports_ouverts: 'Ports ouverts actuellement par le pare-feu de l\'appliance',
    ap_desc: 'Simulateur de BMC : fait passer des machines virtuelles pour des serveurs physiques, chacune avec sa BMC sur une IP dédiée.',
    ap_version: 'Version', ap_ova: 'Appliance (OVA)', ap_construite: 'construite le {0}', ap_auteurs: 'Auteurs', ap_licence: 'Licence',
    ap_licence_lien: 'texte complet de la licence', ap_source: 'Code source', ap_source_lien: 'archive du code source de cette version',
    ap_source_aide: 'AGPL-3.0, article 13 : le code source correspondant de la version en service est fourni par l\'appliance elle-même.',
    ap_slogan: 'L\'intelligence artificielle est formidable, ne lui faites pas confiance.',
    ap_slogan_detail: 'kbmc a été écrit avec l\'aide d\'une IA : malgré tous ses talents, elle se trompe parfois, exactement comme les humains. Vérifiez vos sauvegardes 😊',
    // administration commune des applis locales
    access: 'Accès & sécurité', settings: 'Réglages', system: 'Système', updates: 'Mises à jour', alerts: 'Alertes', logs: 'Journaux',
    about: 'À propos', account: 'Mon compte', menu_langue: 'Langue', menu_theme: 'Thème', th_auto: 'Automatique', th_clair: 'Clair', th_sombre: 'Sombre',
    lg_fr: 'Français', lg_en: 'English', role_reader: 'Lecture', role_operator: 'Opérateur', role_admin: 'Administrateur',
    m_local: 'local', m_oidc: 'Keycloak (OIDC)', m_ad: 'Active Directory', m_token: 'jeton', m_console: 'console', methode: 'Méthode',
    methodes: 'Méthodes d\'accès', oidc_titre: 'Keycloak (OIDC)', ad_titre: 'Active Directory (LDAPS)', locaux: 'Comptes locaux',
    locaux_aide: 'Toujours actifs : accès de secours, non désactivable.', actif: 'Activé', inactif: 'Désactivé',
    issuer: 'Émetteur (issuer)', client_id: 'Client', client_secret: 'Secret du client', inchange: 'inchangé (laisser vide)',
    claim_groupes: 'Claim des groupes', claim_util: 'Claim de l\'identifiant', url_pub: 'Adresse publique (facultatif)',
    url_pub_aide: 'Adresse de retour : {0}/auth/callback (à déclarer dans le client Keycloak).',
    groupes_roles: 'Groupes → rôles (séparés par des virgules)', tester: 'Tester', test_ok: 'Essai réussi.',
    serveurs_ldap: 'Serveurs (ldaps://dc01.exemple.lan:636, séparés par des virgules)', base_dn: 'Base de recherche',
    bind_user: 'Compte de liaison', bind_mdp: 'Mot de passe du compte de liaison', ca_pem: 'Certificat de l\'autorité (PEM)',
    verif_tls: 'Vérifier le certificat du serveur', starttls: 'StartTLS (ldap://)', attr_util: 'Attribut de l\'identifiant',
    essai_util: 'Identifiant d\'essai (facultatif)', essai_mdp: 'Mot de passe d\'essai', derniere_cnx: 'Dernière connexion',
    reset_totp: 'Réinitialiser le TOTP', jetons: 'Jetons d\'API', nom: 'Nom', expire: 'Expire', dernier_usage: 'Dernier usage',
    cree_par: 'Créé par', creer_jeton: 'Créer', revoquer: 'Révoquer', jours: 'Validité (jours, vide : sans fin)', jamais: 'jamais',
    jeton_cree: 'Jeton créé : copiez-le maintenant, il ne sera plus affiché.', ssh_titre: 'Accès SSH de maintenance',
    ssh_aide: 'kbmc n\'a pas de serveur SSH de maintenance : la maintenance passe par la console de la VM, compte {0} (sudo limité à kbmc-ctl). Les ports 22 ouverts sont ceux des BMC simulées.',
    reglages_aide: 'Réglages propres à kbmc.', opt_ni: 'Journal des requêtes non implémentées', opt_jours: 'Durée de conservation du journal des requêtes (jours)',
    machine: 'Machine', hote: 'Nom d\'hôte', systeme_os: 'Système', depuis: 'En service depuis', charge: 'Charge', memoire: 'Mémoire',
    heure: 'Heure', synchro: 'synchronisée', non_synchro: 'non synchronisée', fuseau: 'Fuseau horaire', ntp: 'Serveurs NTP (séparés par des virgules)',
    reglages_machine: 'Réglages de la machine', reseau: 'Réseau', mode: 'Mode', dhcp: 'DHCP', statique: 'Statique', adresse_pref: 'Adresse (avec préfixe)',
    dns: 'DNS (séparés par des virgules)', domaine: 'Domaines de recherche', reseau_aide: 'Un changement d\'adresse coupe cette page : se reconnecter sur la nouvelle adresse.',
    cert_https: 'Certificat HTTPS', sujet: 'Sujet', emetteur: 'Émetteur', validite: 'Validité', importer_cert: 'Importer', certificat_pem: 'Certificat (PEM)',
    regenerer: 'Régénérer l\'autosigné', cert_aide: 'Le service redémarre avec le nouveau certificat : recharger la page.',
    alimentation: 'Alimentation', redemarrer: 'Redémarrer', eteindre: 'Éteindre', reauth: 'Confirmer avec le mot de passe ou le code TOTP.',
    confirmer_action: 'Confirmer', demande_envoyee: 'Demande envoyée.',
    installee: 'Version installée', disponible: 'Disponible', notes: 'Notes de version', src_github: 'Releases GitHub', src_gitlab: 'Releases GitLab',
    src_http: 'Serveur HTTP', src_file: 'Fichier déposé', url: 'Adresse', jeton_gitlab: 'Jeton GitLab (lecture, facultatif)', verifier_maj: 'Vérifier',
    appliquer_maj: 'Appliquer', deposer: 'Déposer l\'archive kbmc-<version>.tar.gz', a_jour: 'À jour.', maj_lancee: 'Mise à jour lancée : le service redémarre.',
    maj_resultat: 'Dernière installation', url_aide: 'GitLab : https://<gitlab>/api/v4/projects/<id> ; HTTP : dossier contenant latest.json, l\'archive et SHA256SUMS.',
    revisions: 'Révisions', auteur: 'Auteur', telecharger: 'Télécharger',
    problemes: 'Problèmes en cours', aucun_pb: 'Aucun problème.', serveur_envoi: 'Serveur d\'envoi', fournisseur: 'Fournisseur',
    f_relay: 'Relais SMTP', f_gmail: 'Gmail', f_m365: 'Microsoft 365', f_outlook: 'Outlook.com', securite: 'Sécurité', smtp_user: 'Identifiant SMTP',
    smtp_mdp: 'Mot de passe SMTP (ou mot de passe d\'application)', expediteur: 'Expéditeur', destinataires: 'Destinataires (séparés par des virgules)',
    rapport: 'Rapport programmé', r_off: 'aucun', r_daily: 'quotidien', r_weekly: 'hebdomadaire (lundi)', heure_rapport: 'Heure du rapport',
    essai_mail: 'E-mail d\'essai', alertes_aide: 'Un e-mail à chaque nouveau problème (au plus un par problème et par heure).',
    syslog_titre: 'Serveur syslog distant', syslog_aide: 'RFC 5424 : journaux du service et entrées du journal d\'audit.', protocole: 'Protocole',
    essai_syslog: 'Message d\'essai', paquet: 'Paquet de logs pour le support', paquet_aide: 'Version, machine, configuration sans secrets, journal du service, audit, requêtes non implémentées.',
    tous: 'Tous', reussis: 'Réussis', echecs: 'Échecs', changements: 'Changements', connexions: 'Connexions', objet: 'Objet', resultat: 'Résultat', res_echec: 'échec',
    verifier_chaine: 'Vérifier la chaîne', chaine_ok: 'Chaîne intègre : {0} entrées.', chaine_ko: 'Chaîne rompue à l\'entrée {0} ({1} entrées intègres avant).',
    sso: 'Se connecter avec Keycloak', ou: 'ou', compte_info: 'Compte {0} : rôle et mot de passe gérés par {1}.',
    et_code: 'Code d\'enrôlement', et_compte: 'Compte administrateur', et_totp: 'Double authentification', et_machine: 'Machine', et_acces: 'Accès centralisé', et_fin: 'Terminé',
    // sauvegarde de l'application (.kbak)
    appbackup: 'Sauvegarde de l\'application',
    sv_intro: 'La sauvegarde de l\'application (fichier .kbak chiffré) remet l\'appliance exactement dans son état : base complète, BMC déclarées avec leurs IP dédiées, comptes, certificats et clés SSH, hyperviseurs et leurs empreintes, clé maîtresse des secrets, comptes et TOTP, jetons d\'API, accès centralisé, alertes et syslog, journal d\'audit et journaux, index du cache de médias (les images restent sur le datastore).',
    sv_pas_config: 'Ce n\'est pas le fichier de configuration (page Configuration) : celui-ci décrit les réglages choisis pour reproduire une installation, sans l\'historique, les journaux, les comptes ni les clés de l\'appliance.',
    sv_etat: 'État', sv_derniere: 'Dernière tentative', sv_reussie: 'Dernière réussite', sv_prochaine: 'Prochaine sauvegarde planifiée', sv_aucune: 'aucune',
    sv_lancer: 'Sauvegarder maintenant', sv_lancee: 'Sauvegarde créée : {0}', sv_planif: 'Sauvegarde planifiée', sv_actif: 'Activer la sauvegarde planifiée',
    sv_frequence: 'Fréquence', sv_quotidienne: 'quotidienne', sv_hebdomadaire: 'hebdomadaire', sv_jour: 'Jour (hebdomadaire)',
    sv_j0: 'lundi', sv_j1: 'mardi', sv_j2: 'mercredi', sv_j3: 'jeudi', sv_j4: 'vendredi', sv_j5: 'samedi', sv_j6: 'dimanche',
    sv_heure: 'Heure (heure de l\'appliance)', sv_retention: 'Fichiers gardés sur la destination', sv_destination: 'Destination', sv_type: 'Type',
    d_smb: 'SMB 2/3 (NAS, serveur Windows)', d_nfs: 'NFS v3', d_sftp: 'SFTP', sv_hote: 'Serveur (nom DNS ou IP)', sv_partage: 'Partage',
    sv_export: 'Export NFS', sv_chemin: 'Dossier (facultatif)', sv_util: 'Utilisateur', sv_domaine: 'Domaine (facultatif)', sv_mdp: 'Mot de passe de la destination',
    sv_phrase: 'Phrase de passe des sauvegardes (12 caractères au moins)', sv_phrase2: 'Confirmation de la phrase de passe',
    sv_phrase_aide: 'Gardée chiffrée sur l\'appliance pour les sauvegardes planifiées, jamais réaffichée. À conserver aussi hors de l\'appliance : sans elle, une sauvegarde ne peut pas être restaurée.',
    sv_phrases_diff: 'Les deux phrases de passe diffèrent.', sv_tester: 'Tester la destination', sv_test_ok: 'Destination joignable : écriture, relecture, liste et suppression réussies ({0}).',
    sv_locales: 'Sauvegardes sur l\'appliance', sv_locales_aide: 'Les {0} dernières sauvegardes de l\'appliance, les fichiers envoyés et la sauvegarde automatique faite avant chaque restauration.',
    sv_distantes: 'Sauvegardes sur la destination', sv_lister: 'Lister', sv_cree: 'Créée le', sv_hote_src: 'Appliance', sv_origine: 'Origine',
    sv_origine_local: 'appliance', sv_origine_recu: 'envoyé', sv_restaurer: 'Restaurer', sv_apercu: 'Aperçu', sv_envoyer: 'Envoyer un fichier .kbak',
    sv_restau_titre: 'Restaurer une sauvegarde', sv_restau_aide: 'Contrôles : appli kbmc, version inférieure ou égale à la version installée, phrase de passe, intégrité (SHA-256 de chaque élément). L\'état courant est sauvegardé automatiquement avant la restauration. Les BMC reviennent avec leurs IP dédiées et leurs certificats ; la session est fermée.',
    sv_restau_ok: 'Restauration terminée (sauvegarde du {0}, kbmc {1}, appliance {2}). État précédent sauvegardé : {3}. Se connecter avec un compte de la sauvegarde.',
    sv_confirmer: 'Restaurer {0} ? L\'état actuel de l\'appliance sera remplacé.', sv_elements: '{0} éléments, {1}',
    sv_ports: 'Flux sortants vers la destination : SMB 445/TCP, NFS 2049/TCP et 111/TCP (portmapper), SFTP 22/TCP (page Ports).',
    sv_echec: 'échec', sv_ok: 'réussie', sv_source: 'Source', sv_src_fichier: 'Fichier .kbak', sv_src_dest: 'Destination (NAS)', sv_choisir: 'Sauvegarde',
    sv_planifiee: 'planifiée', sv_manuelle: 'manuelle', sv_locale: 'sur l\'appliance seulement', sv_phrase_definie: 'Phrase de passe enregistrée',
    et_restaurer: 'Restaurer une sauvegarde', et_sauvegarde: 'Sauvegarde planifiée',
    as_restau_aide: 'Appliance de remplacement : restaurer une sauvegarde .kbak remet tout l\'état (comptes compris). Sinon, passer à l\'étape suivante.',
    as_sauv_aide: 'Proposé : sauvegarde quotidienne à 02:00 vers un NAS (SMB, NFS ou SFTP), 14 fichiers gardés. Modifiable ensuite dans Administration › Sauvegarde de l\'application.',
    garder: 'Garder ces valeurs', passer: 'Passer', ouvrir_admin: 'Ouvrir l\'administration', continuer: 'Continuer',
    fin_aide: 'Adresse : {0} — compte : {1} — double authentification : {2}.', oui: 'oui', non: 'non',
    compte_cree_ok: 'Compte administrateur créé.', abr_j: 'j', adresse_ip: 'Adresse',
    acces_aide: 'Facultatif : Keycloak et Active Directory se règlent aussi plus tard dans Accès & sécurité.',
    ap_retour: 'Retour', ap_non_affil: 'Les noms de produits cités décrivent une compatibilité ; kbmc n\'est affilié à aucun éditeur et ne reprend ni les logos, ni les images, ni le code des constructeurs de serveurs. Les noms et logos cités (page Ports : logos Simple Icons, CC0) sont des marques de leurs propriétaires respectifs.',
  },
  en: {
    connexion: 'Sign in', utilisateur: 'User', mdp: 'Password', entrer: 'Sign in', deconnexion: 'Sign out',
    code: 'Enrolment code', nouveau_mdp: 'New password (at least 12 characters)',
    confirmer: 'Confirm', valider: 'Submit',
    premier_acces: 'First access', code_aide: 'Enter the enrolment code shown on the VM console.',
    creer_compte: 'Create the administrator account', identifiant_admin: 'Administrator username',
    identifiant_aide: 'Lowercase, 3 to 32 characters, starting with a letter, then letters, digits, "_" or "-".',
    activer_2fa: 'Enable two-factor authentication', activer_2fa_case: 'Enable two-factor authentication (TOTP)',
    activer_2fa_aide: 'Recommended: 6-digit code from the authenticator app at every sign-in.',
    activer: 'Enable', code_6: '6-digit code shown by the app', secret_totp: 'TOTP secret',
    secret_aide: 'Enter it in the app if the QR code cannot be scanned.', uri_otp: 'otpauth URI',
    compte_cree: 'Administrator account created: sign in.', totp_active: 'Two-factor authentication enabled.',
    totp_desactive: 'Two-factor authentication disabled.', mdp_change: 'Password changed.', plus_tard: 'Later',
    mdp_ovf_aide: 'This password was set at deployment: it remains readable in the vApp options of the VM. Change it now? The kbmc-ops console account gets the same password.',
    totp_requis: 'Enter the 6-digit code from the authenticator app.',
    double_auth: 'Two-factor authentication', secours: 'Forgotten password: VM console, kbmc-ops account, then "sudo kbmc-ctl reset-admin".', tableau: 'Dashboard', bmcs: 'Simulated BMCs', nouvelle: 'New BMC', hyperviseurs: 'Hypervisors',
    medias: 'Media cache', requetes: 'Request log', audit: 'Audit log', config: 'Configuration', comptes: 'Access & security', schema: 'Diagrams',
    exploitation: 'Operations', administration: 'Administration', aucune_bmc: 'No simulated BMC yet. Declare a hypervisor, then run the wizard.',
    vm: 'Linked VM', ip: 'Dedicated IP', alim: 'Power', ouvrir: 'Open the BMC interface', modifier: 'Edit', supprimer: 'Delete',
    ecoutes: 'Listeners', media: 'Virtual media', aucun: 'none', enregistrer: 'Save', annuler: 'Cancel',
    adresse: 'Address (DNS name or IP)', port: 'Port', empreinte: 'Certificate SHA-256 fingerprint', lire_empreinte: 'Read fingerprint',
    prefixe: 'Mandatory VM name prefix (scope)', hotes: 'Allowed hosts (comma separated)', centres: 'Allowed datacenters',
    datastore: 'Media cache datastore', identifiant: 'Identifier', privileges: 'Missing privileges', aucun_manque: 'none',
    etape1: '1. BMC solution', etape2: '2. Inventory VM', etape3: '3. Dedicated IP and certificate', suivant: 'Next', precedent: 'Back',
    solution: 'Simulated solution', modele: 'Server model', licence: 'License', firmware: 'Firmware version', sans_media: 'no virtual media or console',
    service_tag: 'Serial number (Service Tag)', hyperviseur: 'Hypervisor', choisir_vm: 'Pick the VM that will play the physical server',
    nom_dns: 'BMC DNS name', passerelle: 'Gateway', verifier: 'Check that the address is free', libre: 'address free', occupee: 'address in use',
    certificat: 'Certificate', autosigne: 'Self-signed, generated by kbmc (CN = DNS name, SAN = IP)', importer: 'Import a certificate and its key (PEM)',
    compte_root: 'BMC administrator account', creer: 'Create the simulated BMC', sol: 'VM network serial port (SOL, optional)',
    taille: 'Size', source: 'Source', utilise: 'Last used', purger: 'Purge', occupation: 'Usage',
    non_impl: 'Unimplemented requests only', synthese: 'Unimplemented requests summary', date: 'Date', proto: 'Protocol',
    client: 'Client', requete: 'Request', statut: 'Status', outil: 'Tool', acteur: 'Actor', action: 'Action', cible: 'Target', detail: 'Detail',
    exporter: 'Export', phrase: 'Passphrase to include encrypted secrets (optional, at least 12 characters)',
    importer_cfg: 'Import a configuration file', apercu: 'Preview differences', appliquer: 'Apply', fichier: 'File',
    aucune_diff: 'No differences.', sections: 'Changed sections', avant: 'Before', apres: 'After', chemin: 'Path',
    mon_compte: 'My account', changer_mdp: 'Change password', actuel: 'Current password', activer_totp: 'Enable two-factor authentication',
    retirer_totp: 'Disable two-factor authentication', totp_actif: 'Two-factor authentication enabled', scanner: 'Scan the QR code with the authenticator app, then enter the code it shows.',
    autres_comptes: 'Local accounts', role: 'Role', ajouter: 'Add', fait: 'Done.', confirmer_suppr: 'Delete permanently?',
    schema_intro: 'Diagrams drawn with the live values of the appliance (VM state read when displayed).', rafraichir: 'Refresh',
    pied: 'kbmc — BMC simulator, free software (AGPL-3.0-or-later). Product names describe compatibility only; kbmc is not affiliated with any vendor.',
    unites: 'B KiB MiB GiB TiB', firmware_vm: 'Firmware', cle_privee: 'Private key (PEM)', datastores: 'Datastores',
    schema_json: 'JSON Schema', secrets_manquants: 'Missing secrets',
    erreurs: 'Recent service errors', services: 'Services', on: 'on', off: 'off', inconnu: 'unknown',
    mdp_differents: 'The two passwords differ.', session_expiree: 'Session expired: sign in again.',
    media_telechargement: 'downloading', media_depot: 'uploading to the datastore', media_montage: 'mounting', media_erreur: 'error',
    ports_releve: 'Internal listing of listening ports', ports_releve_p: 'Listening sockets read inside the appliance when the page opens, compared with the open ports above (loopback addresses excluded). Read only.',
    rafraichir_releve: 'Read again', releve_conforme: 'Matches the open ports', releve_manquants: 'Expected but missing', releve_inattendus: 'Listening outside the open ports', processus: 'Process', adresse_locale: 'Local address',
    ports: 'Ports', a_propos: 'About', service: 'Service',
    ports_ouverts: 'Ports currently opened by the appliance firewall',
    ap_desc: 'BMC simulator: makes virtual machines look like physical servers, each with its own BMC on a dedicated IP.',
    ap_version: 'Version', ap_ova: 'Appliance (OVA)', ap_construite: 'built on {0}', ap_auteurs: 'Authors', ap_licence: 'License',
    ap_licence_lien: 'full license text', ap_source: 'Source code', ap_source_lien: 'source code archive of this version',
    ap_source_aide: 'AGPL-3.0, section 13: the corresponding source code of the running version is provided by the appliance itself.',
    ap_slogan: 'Artificial intelligence is amazing — don\'t trust it.',
    ap_slogan_detail: 'kbmc was written with the help of an AI: for all its talents, it sometimes gets things wrong, exactly like humans do. Check your backups 😊',
    access: 'Access & security', settings: 'Settings', system: 'System', updates: 'Updates', alerts: 'Alerts', logs: 'Logs',
    about: 'About', account: 'My account', menu_langue: 'Language', menu_theme: 'Theme', th_auto: 'Automatic', th_clair: 'Light', th_sombre: 'Dark',
    lg_fr: 'Français', lg_en: 'English', role_reader: 'Read-only', role_operator: 'Operator', role_admin: 'Administrator',
    m_local: 'local', m_oidc: 'Keycloak (OIDC)', m_ad: 'Active Directory', m_token: 'token', m_console: 'console', methode: 'Method',
    methodes: 'Sign-in methods', oidc_titre: 'Keycloak (OIDC)', ad_titre: 'Active Directory (LDAPS)', locaux: 'Local accounts',
    locaux_aide: 'Always enabled: fallback access, cannot be disabled.', actif: 'Enabled', inactif: 'Disabled',
    issuer: 'Issuer', client_id: 'Client', client_secret: 'Client secret', inchange: 'unchanged (leave empty)',
    claim_groupes: 'Groups claim', claim_util: 'User name claim', url_pub: 'Public address (optional)',
    url_pub_aide: 'Callback address: {0}/auth/callback (to declare in the Keycloak client).',
    groupes_roles: 'Groups → roles (comma-separated)', tester: 'Test', test_ok: 'Test succeeded.',
    serveurs_ldap: 'Servers (ldaps://dc01.example.lan:636, comma-separated)', base_dn: 'Search base',
    bind_user: 'Bind account', bind_mdp: 'Bind account password', ca_pem: 'Certificate authority (PEM)',
    verif_tls: 'Verify the server certificate', starttls: 'StartTLS (ldap://)', attr_util: 'User name attribute',
    essai_util: 'Test user name (optional)', essai_mdp: 'Test password', derniere_cnx: 'Last sign-in',
    reset_totp: 'Reset TOTP', jetons: 'API tokens', nom: 'Name', expire: 'Expires', dernier_usage: 'Last used',
    cree_par: 'Created by', creer_jeton: 'Create', revoquer: 'Revoke', jours: 'Validity (days, empty: no end)', jamais: 'never',
    jeton_cree: 'Token created: copy it now, it will not be shown again.', ssh_titre: 'Maintenance SSH access',
    ssh_aide: 'kbmc has no maintenance SSH server: maintenance goes through the VM console, account {0} (sudo limited to kbmc-ctl). The open ports 22 belong to the simulated BMCs.',
    reglages_aide: 'kbmc settings.', opt_ni: 'Log of unimplemented requests', opt_jours: 'Request log retention (days)',
    machine: 'Machine', hote: 'Host name', systeme_os: 'System', depuis: 'Up since', charge: 'Load', memoire: 'Memory',
    heure: 'Time', synchro: 'synchronised', non_synchro: 'not synchronised', fuseau: 'Time zone', ntp: 'NTP servers (comma-separated)',
    reglages_machine: 'Machine settings', reseau: 'Network', mode: 'Mode', dhcp: 'DHCP', statique: 'Static', adresse_pref: 'Address (with prefix)',
    dns: 'DNS (comma-separated)', domaine: 'Search domains', reseau_aide: 'An address change cuts this page: sign in again on the new address.',
    cert_https: 'HTTPS certificate', sujet: 'Subject', emetteur: 'Issuer', validite: 'Validity', importer_cert: 'Import', certificat_pem: 'Certificate (PEM)',
    regenerer: 'Regenerate the self-signed one', cert_aide: 'The service restarts with the new certificate: reload the page.',
    alimentation: 'Power', redemarrer: 'Restart', eteindre: 'Shut down', reauth: 'Confirm with your password or TOTP code.',
    confirmer_action: 'Confirm', demande_envoyee: 'Request sent.',
    installee: 'Installed version', disponible: 'Available', notes: 'Release notes', src_github: 'GitHub releases', src_gitlab: 'GitLab releases',
    src_http: 'HTTP server', src_file: 'Uploaded file', url: 'Address', jeton_gitlab: 'GitLab token (read, optional)', verifier_maj: 'Check',
    appliquer_maj: 'Apply', deposer: 'Upload the kbmc-<version>.tar.gz archive', a_jour: 'Up to date.', maj_lancee: 'Update started: the service restarts.',
    maj_resultat: 'Last installation', url_aide: 'GitLab: https://<gitlab>/api/v4/projects/<id>; HTTP: folder holding latest.json, the archive and SHA256SUMS.',
    revisions: 'Revisions', auteur: 'Author', telecharger: 'Download',
    problemes: 'Current problems', aucun_pb: 'No problem.', serveur_envoi: 'Sending server', fournisseur: 'Provider',
    f_relay: 'SMTP relay', f_gmail: 'Gmail', f_m365: 'Microsoft 365', f_outlook: 'Outlook.com', securite: 'Security', smtp_user: 'SMTP user name',
    smtp_mdp: 'SMTP password (or app password)', expediteur: 'Sender', destinataires: 'Recipients (comma-separated)',
    rapport: 'Scheduled report', r_off: 'none', r_daily: 'daily', r_weekly: 'weekly (Monday)', heure_rapport: 'Report hour',
    essai_mail: 'Test e-mail', alertes_aide: 'One e-mail for each new problem (at most one per problem and per hour).',
    syslog_titre: 'Remote syslog server', syslog_aide: 'RFC 5424: service logs and audit log entries.', protocole: 'Protocol',
    essai_syslog: 'Test message', paquet: 'Log bundle for support', paquet_aide: 'Version, machine, configuration without secrets, service log, audit, unimplemented requests.',
    tous: 'All', reussis: 'Succeeded', echecs: 'Failures', changements: 'Changes', connexions: 'Sign-ins', objet: 'Object', resultat: 'Result', res_echec: 'failure',
    verifier_chaine: 'Verify the chain', chaine_ok: 'Chain intact: {0} entries.', chaine_ko: 'Chain broken at entry {0} ({1} intact entries before).',
    sso: 'Sign in with Keycloak', ou: 'or', compte_info: 'Account {0}: role and password managed by {1}.',
    et_code: 'Enrolment code', et_compte: 'Administrator account', et_totp: 'Two-factor authentication', et_machine: 'Machine', et_acces: 'Central access', et_fin: 'Done',
    // application backup (.kbak)
    appbackup: 'Application backup',
    sv_intro: 'The application backup (encrypted .kbak file) puts the appliance back exactly as it was: full database, declared BMCs with their dedicated IPs, accounts, certificates and SSH keys, hypervisors and their fingerprints, the master key of the secrets, accounts and TOTP, API tokens, central access, alerts and syslog, audit log and logs, media cache index (the images stay on the datastore).',
    sv_pas_config: 'It is not the configuration file (Configuration page): that file describes the chosen settings to reproduce an installation, without the history, logs, accounts or keys of the appliance.',
    sv_etat: 'Status', sv_derniere: 'Last attempt', sv_reussie: 'Last success', sv_prochaine: 'Next scheduled backup', sv_aucune: 'none',
    sv_lancer: 'Back up now', sv_lancee: 'Backup created: {0}', sv_planif: 'Scheduled backup', sv_actif: 'Enable the scheduled backup',
    sv_frequence: 'Frequency', sv_quotidienne: 'daily', sv_hebdomadaire: 'weekly', sv_jour: 'Day (weekly)',
    sv_j0: 'Monday', sv_j1: 'Tuesday', sv_j2: 'Wednesday', sv_j3: 'Thursday', sv_j4: 'Friday', sv_j5: 'Saturday', sv_j6: 'Sunday',
    sv_heure: 'Time (appliance time)', sv_retention: 'Files kept on the destination', sv_destination: 'Destination', sv_type: 'Type',
    d_smb: 'SMB 2/3 (NAS, Windows server)', d_nfs: 'NFS v3', d_sftp: 'SFTP', sv_hote: 'Server (DNS name or IP)', sv_partage: 'Share',
    sv_export: 'NFS export', sv_chemin: 'Folder (optional)', sv_util: 'User', sv_domaine: 'Domain (optional)', sv_mdp: 'Destination password',
    sv_phrase: 'Backup passphrase (at least 12 characters)', sv_phrase2: 'Confirm the passphrase',
    sv_phrase_aide: 'Kept encrypted on the appliance for scheduled backups, never shown again. Keep it outside the appliance too: without it, a backup cannot be restored.',
    sv_phrases_diff: 'The two passphrases differ.', sv_tester: 'Test the destination', sv_test_ok: 'Destination reachable: write, read back, list and delete succeeded ({0}).',
    sv_locales: 'Backups on the appliance', sv_locales_aide: 'The last {0} backups of the appliance, uploaded files and the automatic backup made before each restore.',
    sv_distantes: 'Backups on the destination', sv_lister: 'List', sv_cree: 'Created', sv_hote_src: 'Appliance', sv_origine: 'Origin',
    sv_origine_local: 'appliance', sv_origine_recu: 'uploaded', sv_restaurer: 'Restore', sv_apercu: 'Preview', sv_envoyer: 'Upload a .kbak file',
    sv_restau_titre: 'Restore a backup', sv_restau_aide: 'Checks: kbmc application, version lower than or equal to the installed version, passphrase, integrity (SHA-256 of every item). The current state is backed up automatically before the restore. BMCs come back with their dedicated IPs and certificates; the session is closed.',
    sv_restau_ok: 'Restore finished (backup of {0}, kbmc {1}, appliance {2}). Previous state saved: {3}. Sign in with an account of the backup.',
    sv_confirmer: 'Restore {0}? The current state of the appliance will be replaced.', sv_elements: '{0} items, {1}',
    sv_ports: 'Outbound flows to the destination: SMB 445/TCP, NFS 2049/TCP and 111/TCP (portmapper), SFTP 22/TCP (Ports page).',
    sv_echec: 'failed', sv_ok: 'succeeded', sv_source: 'Source', sv_src_fichier: '.kbak file', sv_src_dest: 'Destination (NAS)', sv_choisir: 'Backup',
    sv_planifiee: 'scheduled', sv_manuelle: 'manual', sv_locale: 'on the appliance only', sv_phrase_definie: 'Passphrase saved',
    et_restaurer: 'Restore a backup', et_sauvegarde: 'Scheduled backup',
    as_restau_aide: 'Replacement appliance: restoring a .kbak backup brings back the whole state (accounts included). Otherwise, go to the next step.',
    as_sauv_aide: 'Suggested: daily backup at 02:00 to a NAS (SMB, NFS or SFTP), 14 files kept. Can be changed later in Administration › Application backup.',
    garder: 'Keep these values', passer: 'Skip', ouvrir_admin: 'Open administration', continuer: 'Continue',
    fin_aide: 'Address: {0} — account: {1} — two-factor authentication: {2}.', oui: 'yes', non: 'no',
    compte_cree_ok: 'Administrator account created.', abr_j: 'd', adresse_ip: 'Address',
    acces_aide: 'Optional: Keycloak and Active Directory can also be set later in Access & security.',
    ap_retour: 'Back', ap_non_affil: 'Product names describe compatibility only; kbmc is not affiliated with any vendor and uses none of the server vendors\' logos, images or code. Names and logos shown (Ports page: Simple Icons logos, CC0) are trademarks of their respective owners.',
  },
};
const t = (k, ...a) => String(T[langue][k] ?? k).replace(/\{(\d)\}/g, (_, i) => a[i] ?? '');

async function api(m, p, c, brut = false) {
  const h = { 'X-Kbmc': csrf, 'X-Kbmc-Langue': langue };
  if (c !== undefined) h['Content-Type'] = 'application/json';
  const r = await fetch(p, { method: m, headers: h, body: c !== undefined ? JSON.stringify(c) : undefined, credentials: 'same-origin' });
  if (brut) { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || `HTTP ${r.status}`); return r; }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && d.key !== 'auth.reauth' && !p.startsWith('/api/connexion') && !p.startsWith('/api/v1/auth/')) { moi = null; rendre(); throw new Error(d.erreur || t('session_expiree')); }
  if (!r.ok) { const e = new Error(d.erreur || `HTTP ${r.status}`); e.donnees = d; e.statut = r.status; throw e; }
  return d;
}
// Actions destructives : mot de passe ou code TOTP redemandé (réponse 401 « auth.reauth »).
function reauth() {
  return new Promise(ok => {
    const d = document.createElement('dialog'); d.className = 'reauth';
    d.innerHTML = `<form method="dialog"><h2>${t('confirmer_action')}</h2><p>${t('reauth')}</p>
      <label>${t('mdp')}</label><input id="ra-p" type="password" autocomplete="current-password">
      <label>${t('code_6')}</label><input id="ra-c" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono">
      <div class="actions"><button value="ok">${t('confirmer_action')}</button><button value="non" class="second" formnovalidate>${t('annuler')}</button></div></form>`;
    document.body.append(d);
    d.addEventListener('close', () => { const r = d.returnValue === 'ok' ? { password: $('#ra-p', d).value, code: $('#ra-c', d).value } : null; d.remove(); ok(r); });
    d.showModal();
  });
}
async function apiReauth(m, p, c = {}) {
  const r = await reauth();
  if (!r) return undefined;
  return api(m, p, { ...c, ...r });
}
const liste = v => String(v || '').split(',').map(x => x.trim()).filter(Boolean);
const telecharger = async p => {
  const r = await essai(() => api('GET', p, undefined, true));
  if (!r) return;
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob());
  a.download = (r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'kbmc'; a.click();
};
const nomRole = r => t('role_' + r);
const NIVEAU = { reader: 0, operator: 1, admin: 2 };
const peut = r => moi && NIVEAU[moi.role] >= NIVEAU[r];
function message(txt, type = '') {
  const m = $('#messages'); if (!m) return alert(txt);
  const d = document.createElement('div'); d.className = 'message ' + type; d.textContent = txt; m.prepend(d);
  setTimeout(() => d.remove(), type === 'erreur' ? 15000 : 6000);
}
async function essai(fn, ok) { try { const r = await fn(); if (ok) message(ok, 'ok'); return r; } catch (e) { message(e.message, 'erreur'); return undefined; } }
const date = ts => ts ? new Date(ts * 1000).toLocaleString(langue === 'fr' ? 'fr-FR' : 'en-GB') : '';
const octets = n => { const u = t('unites').split(' '); let i = 0; n = Number(n || 0); while (n >= 1024 && i < 4) { n /= 1024; i++; } return `${n.toFixed(i ? 1 : 0)} ${u[i]}`; };
const lu = id => $('#' + id).value.trim();

// ------------------------------------------------------------------ connexion / enrôlement (règle commune des appliances)
// Écran en cours gardé hors du rendu : un changement de langue ou de thème redessine la même étape.
let ecran = null;       // null (connexion) | { type: 'compte' | 'totp' | 'mdp_ovf', ... }
// QR code SVG fourni par le serveur, inséré sans script ni foreignObject ; secret par groupes de 4 dessous, URI repliée
function blocQr(r) {
  const svg = new DOMParser().parseFromString(r.qr_svg || '', 'image/svg+xml').documentElement;
  let qr = '';
  if (svg && svg.nodeName.toLowerCase() === 'svg') {
    for (const balise of ['script', 'foreignObject']) svg.querySelectorAll(balise).forEach(n => n.remove());
    [...svg.attributes].filter(a => /^on/i.test(a.name)).forEach(a => svg.removeAttribute(a.name));
    qr = new XMLSerializer().serializeToString(svg);
  }
  return `<div class="qr-bloc"><div class="qr">${qr}</div>
    <label>${t('secret_totp')}</label><code class="mono qr-secret">${esc(String(r.secret).replace(/(.{4})(?=.)/g, '$1 '))}</code>
    <div class="aide">${t('secret_aide')}</div>
    <details><summary>${t('uri_otp')}</summary><code class="mono">${esc(r.uri)}</code></details></div>`;
}
// Frise des étapes de l'assistant « Premier démarrage » (étape sans objet retirée, ordre commun).
function frise(courante) {
  if (PUB.installation) sessionStorage.setItem('kbmc-avec-code', '1');     // étape « code » gardée jusqu'à « Terminé »
  const et = [...(sessionStorage.getItem('kbmc-avec-code') ? ['code'] : []), 'restaurer', 'compte', 'totp', 'machine', 'acces', 'sauvegarde', 'fin'];
  return `<ol class="frise">${et.map(e => `<li class="${e === courante ? 'actif' : ''}">${t('et_' + e)}</li>`).join('')}</ol>`;
}
function carteConnexion(contenu, pied = '', etape = '') {
  if (etape) contenu = `<div class="assistant">${frise(etape)}<div class="assistant-corps">${contenu}</div></div>`;
  $('#app').innerHTML = `<div class="connexion${etape ? ' large' : ''}"><div class="carte"><div class="carte-entete">
    <img class="logo" src="/favicon.ico" alt=""><div class="titre"><h1>kbmc</h1><div class="sous-titre">${esc(PUB.nom)} · ${esc(PUB.version)}</div></div>
    <div class="prefs-carte">${selecteurs()}</div></div>${contenu}<div id="info" class="etat-ok" role="status"></div><div id="err" class="etat-ko" role="alert"></div>${pied}</div></div>`;
  brancherSelecteurs(changementPrefs);
}
async function entrer(d, info = '') {
  csrf = d.csrf; moi = await api('GET', '/api/moi');
  ecran = moi.mdp_ovf && !sessionStorage.getItem('kbmc-mdp-ovf-plus-tard') ? { type: 'mdp_ovf' } : moi.assistant ? { type: 'restaurer', suite: 'machine', reprise: { info } } : null;
  if (ecran) { pageConnexion(); if (info) $('#info').textContent = info; return; }
  location.hash = '#/tableau'; await rendre(); if (info) message(info, 'ok');
}
function pageConnexion() {
  const erreur = e => { $('#err').textContent = e.message; };
  if (ecran && ecran.type === 'machine') return assistantMachine(erreur);
  if (ecran && ecran.type === 'acces') return assistantAcces(erreur);
  if (ecran && ecran.type === 'restaurer') return assistantRestaurer(erreur);
  if (ecran && ecran.type === 'sauvegarde') return assistantSauvegarde(erreur);
  if (ecran && ecran.type === 'fin') return assistantFin(erreur);
  if (ecran && ecran.type === 'mdp_ovf') {
    carteConnexion(`<h2>${t('changer_mdp')}</h2><p class="aide">${t('mdp_ovf_aide')}</p><form id="f">
      <label>${t('actuel')}</label><input id="a0" type="password" autocomplete="current-password" required autofocus>
      <label>${t('nouveau_mdp')}</label><input id="m1" type="password" autocomplete="new-password" required>
      <label>${t('confirmer')}</label><input id="m2" type="password" autocomplete="new-password" required>
      <div class="actions"><button>${t('changer_mdp')}</button><button type="button" class="second" id="b-tard">${t('plus_tard')}</button></div></form>`);
    $('#b-tard').onclick = () => { sessionStorage.setItem('kbmc-mdp-ovf-plus-tard', '1'); ecran = moi.assistant ? { type: 'restaurer', suite: 'machine' } : null; if (ecran) return pageConnexion(); location.hash = '#/tableau'; rendre(); };
    $('#f').onsubmit = async ev => {
      ev.preventDefault();
      try {
        if ($('#m1').value !== $('#m2').value) throw new Error(t('mdp_differents'));
        await api('POST', '/api/moi/mot-de-passe', { actuel: $('#a0').value, nouveau: $('#m1').value });
        if (moi.assistant) { ecran = { type: 'restaurer', suite: 'machine' }; pageConnexion(); $('#info').textContent = t('mdp_change'); return; }
        ecran = null; location.hash = '#/tableau'; await rendre(); message(t('mdp_change'), 'ok');
      } catch (e) { erreur(e); }
    };
    return;
  }
  if (ecran && ecran.type === 'totp') {
    carteConnexion(`<h2>${t('activer_2fa')}</h2><p class="aide">${t('scanner')}</p><form id="f">${blocQr(ecran)}
      <label>${t('code_6')}</label><input id="o" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono" required autofocus>
      <div class="actions"><button>${t('activer')}</button></div></form>`, '', 'totp');
    $('#f').onsubmit = async ev => {
      ev.preventDefault();
      try {
        const d = await api('POST', '/api/connexion/totp', { jeton: ecran.jeton, code: lu('o') });
        ecran = null; await entrer(d, t('totp_active'));
      } catch (e) { erreur(e); }
    };
    return;
  }
  if (PUB.installation && ecran && ecran.type === 'compte') {
    carteConnexion(`<h2>${t('creer_compte')}</h2><form id="f">
      <label>${t('identifiant_admin')}</label><input id="u" autocomplete="username" required value="${esc(ecran.utilisateur)}">
      <div class="aide">${t('identifiant_aide')}</div>
      <label>${t('nouveau_mdp')}</label><input id="m1" type="password" autocomplete="new-password" required autofocus>
      <label>${t('confirmer')}</label><input id="m2" type="password" autocomplete="new-password" required>
      <label class="case"><input type="checkbox" id="avec" checked> ${t('activer_2fa_case')}</label><div class="aide">${t('activer_2fa_aide')}</div>
      <div id="bloc-totp">${blocQr(ecran)}<label>${t('code_6')}</label><input id="o" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono"></div>
      <div class="actions"><button>${t('creer_compte')}</button></div></form>`, '', 'compte');
    $('#avec').onchange = () => { $('#bloc-totp').hidden = !$('#avec').checked; };
    $('#f').onsubmit = async ev => {
      ev.preventDefault();
      try {
        if ($('#m1').value !== $('#m2').value) throw new Error(t('mdp_differents'));
        const r = await api('POST', '/api/installation', { jeton: ecran.jeton, utilisateur: lu('u'), mot_de_passe: $('#m1').value,
          confirmation: $('#m2').value, totp_active: $('#avec').checked, code_totp: $('#avec').checked ? lu('o') : '' });
        PUB.installation = false; PUB.utilisateur = r.utilisateur; ecran = null;
        await entrer(r, t('compte_cree_ok'));
      } catch (e) { erreur(e); }
    };
    return;
  }
  if (PUB.installation) {
    carteConnexion(`<h2>${t('premier_acces')}</h2><p class="aide">${t('code_aide')}</p><form id="f">
      <label>${t('code')}</label><input id="code" class="mono" placeholder="XXXX-XXXX-XXXX-XXXX" autocomplete="off" required autofocus>
      <div class="actions"><button>${t('continuer')}</button><button type="button" class="second" id="b-restau">${t('et_restaurer')}</button></div></form>`, '', 'code');
    $('#f').onsubmit = async ev => {
      ev.preventDefault();
      try { ecran = { type: 'compte', ...(await api('POST', '/api/installation/debut', { code: lu('code') })) }; pageConnexion(); } catch (e) { erreur(e); }
    };
    $('#b-restau').onclick = async () => {
      try { const r = await api('POST', '/api/installation/debut', { code: lu('code') }); ecran = { type: 'restaurer', jeton: r.jeton, suite: 'compte', reprise: r }; pageConnexion(); } catch (e) { erreur(e); }
    };
    return;
  }
  // étape « code à 6 chiffres exigé » gardée dans `ecran` (identifiant et mot de passe déjà saisis)
  const code = ecran && ecran.type === 'code' ? ecran : null;
  carteConnexion(`<form id="f"><label>${t('utilisateur')}</label><input id="u" autocomplete="username" required value="${esc(code ? code.u : PUB.utilisateur || '')}">
      <label>${t('mdp')}</label><input id="p" type="password" autocomplete="current-password" required ${code ? '' : 'autofocus'}>
      <div id="bloc-totp" ${code ? '' : 'hidden'}><label>${t('code_6')}</label><input id="o" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono" ${code ? 'autofocus' : ''}></div>
      <div class="actions"><button>${t('entrer')}</button></div></form>
      ${PUB.methodes && PUB.methodes.oidc ? `<div class="ou">${t('ou')}</div><a class="bouton large" href="/auth/oidc">${t('sso')}</a>` : ''}`, `<p class="aide secours">${t('secours')}</p>`);
  const eo = new URLSearchParams(location.search).get('oidc_erreur');
  if (eo) { $('#err').textContent = eo; history.replaceState(null, '', '/' + location.hash); }
  if (code) { $('#p').value = code.p; $('#info').textContent = t('totp_requis'); $('#o').focus(); }
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    try {
      const r = await fetch('/api/connexion', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kbmc-Langue': langue },
        body: JSON.stringify({ utilisateur: lu('u'), mot_de_passe: $('#p').value, totp: $('#o').value }) });
      const d = await r.json().catch(() => ({}));
      if (d.totp_enrolement) { ecran = { type: 'totp', ...d }; return pageConnexion(); }
      if (d.totp_requis) { ecran = { type: 'code', u: lu('u'), p: $('#p').value }; return pageConnexion(); }
      if (!r.ok) throw new Error(d.erreur || `HTTP ${r.status}`);
      ecran = null; await entrer(d);
    } catch (e) { erreur(e); }
  };
}

// Étapes 4 à 6 de l'assistant (session déjà ouverte) : Machine, Accès centralisé, Terminé.
async function assistantMachine(erreur) {
  const s = await api('GET', '/api/v1/system');
  carteConnexion(`<h2>${t('et_machine')}</h2><form id="f">
    <label>${t('hote')}</label><input id="h" value="${esc(s.reglages.hostname)}" required>
    <label>${t('fuseau')}</label><input id="z" value="${esc(s.reglages.timezone)}">
    <details><summary>${t('ntp')}</summary><input id="n" value="${esc(s.reglages.ntp.join(', '))}"></details>
    <div class="actions"><button>${t('enregistrer')}</button><button type="button" class="second" id="b-garder">${t('garder')}</button></div></form>`, '', 'machine');
  if (ecran.info) $('#info').textContent = ecran.info;
  $('#b-garder').onclick = () => { ecran = { type: 'acces' }; pageConnexion(); };
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    try { await api('PUT', '/api/v1/setup/machine', { hostname: lu('h'), timezone: lu('z'), ntp: liste(lu('n')) }); ecran = { type: 'acces' }; pageConnexion(); } catch (e) { erreur(e); }
  };
}
function assistantAcces(erreur) {
  carteConnexion(`<h2>${t('et_acces')}</h2><p class="aide">${t('acces_aide')}</p><form id="f">
    <h3>${t('oidc_titre')}</h3><label>${t('issuer')}</label><input id="oi" placeholder="https://keycloak.exemple.lan/realms/exemple">
    <label>${t('client_id')}</label><input id="oc" value="kbmc"><label>${t('client_secret')}</label><input id="os" type="password" autocomplete="off">
    <h3>${t('ad_titre')}</h3><label>${t('serveurs_ldap')}</label><input id="as" placeholder="ldaps://dc01.exemple.lan:636">
    <label>${t('base_dn')}</label><input id="ab"><label>${t('bind_user')}</label><input id="au"><label>${t('bind_mdp')}</label><input id="ap" type="password" autocomplete="off">
    <div class="actions"><button>${t('enregistrer')}</button><button type="button" class="second" id="b-passer">${t('passer')}</button></div></form>`, '', 'acces');
  $('#b-passer').onclick = () => { ecran = { type: 'sauvegarde' }; pageConnexion(); };
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    const d = {};
    if (lu('oi')) d.oidc = { enabled: true, issuer: lu('oi'), client_id: lu('oc') || 'kbmc', client_secret: $('#os').value };
    if (lu('as')) d.ad = { enabled: true, servers: liste(lu('as')), base_dn: lu('ab'), bind_user: lu('au'), bind_password: $('#ap').value };
    try { if (d.oidc || d.ad) await api('PUT', '/api/v1/setup/access', d); ecran = { type: 'sauvegarde' }; pageConnexion(); } catch (e) { erreur(e); }
  };
}
function assistantFin(erreur) {
  carteConnexion(`<h2>${t('et_fin')}</h2><p>${t('fin_aide', esc(location.origin), esc(moi.utilisateur), moi.totp ? t('oui') : t('non'))}</p>
    <p class="aide">${t('secours')}</p><p><a href="#/ports" id="l-ports">${t('ports')}</a> · <a href="#/access" id="l-acces">${t('access')}</a></p>
    <div class="actions"><button id="b-fin">${t('ouvrir_admin')}</button></div>`, '', 'fin');
  const finir = async h => { try { await api('POST', '/api/v1/setup/finish'); sessionStorage.removeItem('kbmc-avec-code'); moi.assistant = false; ecran = null; location.hash = h; await rendre(); } catch (e) { erreur(e); } };
  $('#b-fin').onclick = () => finir('#/tableau');
  $('#l-ports').onclick = ev => { ev.preventDefault(); finir('#/ports'); };
  $('#l-acces').onclick = ev => { ev.preventDefault(); finir('#/access'); };
}

// ------------------------------------------------------------------ squelette
// Exploitation (propre à kbmc), puis le groupe Administration commun, dans l'ordre de la règle commune ;
// [route, rôle minimum]. « À propos » est au pied du menu.
const NAV = [['exploitation'], ['tableau', 'reader'], ['bmcs', 'reader'], ['nouvelle', 'operator'], ['medias', 'reader'],
  ['requetes', 'reader'], ['schema', 'reader'], ['hyperviseurs', 'reader'],
  ['administration'], ['access', 'admin'], ['settings', 'admin'], ['system', 'reader'], ['updates', 'reader'], ['config', 'admin'],
  ['appbackup', 'admin'], ['alerts', 'admin'], ['logs', 'admin'], ['audit', 'reader'], ['ports', 'reader']];
const ALIAS = { comptes: 'access', 'a-propos': 'about' };
function menuUtilisateur() {
  const th = document.documentElement.getAttribute('data-theme') || 'auto', lg = langue;
  return `<details class="menu-util"><summary>${esc(moi.utilisateur)} · ${esc(nomRole(moi.role))}</summary><div class="menu-corps">
    <a href="#/account">${t('account')}</a>
    <label for="pref-langue">${t('menu_langue')}</label><select id="pref-langue">${['fr', 'en'].map(v => `<option value="${v}" ${v === lg ? 'selected' : ''}>${t('lg_' + v)}</option>`).join('')}</select>
    <label for="pref-theme">${t('menu_theme')}</label><select id="pref-theme">${['auto', 'clair', 'sombre'].map(v => `<option value="${v}" ${v === th ? 'selected' : ''}>${t('th_' + v)}</option>`).join('')}</select>
    <a href="#/about">${t('about')}</a><button id="b-deco" class="second">${t('deconnexion')}</button></div></details>`;
}
function squelette(route) {
  $('#app').innerHTML = `<header class="entete"><div class="produit">kbmc <small>${esc(PUB.nom)} · ${esc(PUB.version)}</small></div>
    <div class="droite">${menuUtilisateur()}</div></header>
    <div class="cote"><nav>${NAV.filter(([k, r]) => !r || peut(r)).map(([k]) => ['exploitation', 'administration'].includes(k) ? `<div class="sep">${t(k)}</div>`
      : `<a href="#/${k}" class="${route === k ? 'actif' : ''}">${t(k)}</a>`).join('')}
      <a href="#/about" class="pied-menu ${route === 'about' ? 'actif' : ''}">${t('about')}</a></nav>
    <main><div id="messages"></div><div id="page"><p class="attente">…</p></div></main></div>`;
  $('#b-deco').onclick = async () => {
    const r = await api('POST', '/api/v1/auth/logout').catch(() => ({}));
    moi = null; if (r && r.redirection) { location.href = r.redirection; return; } rendre();
  };
  brancherSelecteurs(changementPrefs);
}
// Langue : nouveau rendu ; thème : les CSS suivent seules, les schémas (SVG générés) sont redemandés.
function changementPrefs(type) {
  if (type === 'langue') langue = langueCourante();
  if (type === 'langue' || AVEC_SVG.test(location.hash || '#/')) rendre();
}
const AVEC_SVG = /^#\/(tableau|schema|ports)?$/;
suivreSysteme(() => { if (AVEC_SVG.test(location.hash || '#/')) rendre(); });

const P = {};
const etatAlim = a => a === 'On' ? `<span class="pastille ok"></span>${t('on')}` : a === 'Off' ? `<span class="pastille off"></span>${t('off')}` : t('inconnu');

P.tableau = async () => {
  const e = await api('GET', '/api/etat');
  $('#page').innerHTML = `<h1>${t('tableau')}</h1>
    <div class="grille"><div class="carte"><h2>kbmc</h2><table class="cv">
      <tr><th>Administration</th><td>${esc(location.origin)}/</td></tr>
      <tr><th>${t('hyperviseurs')}</th><td>${e.hyperviseurs.map(h => esc(h.adresse)).join(', ') || '—'}</td></tr>
      <tr><th>${t('bmcs')}</th><td>${e.bmcs.length}</td></tr>
      <tr><th>${t('medias')}</th><td>${octets(e.cache.utilise)} / ${octets(e.cache.libre)} libres</td></tr></table></div>
    ${e.sauvegarde ? `<div class="carte"><h2>${t('appbackup')}</h2><table class="cv">
      <tr><th>${t('sv_reussie')}</th><td>${etatSauvegarde(e.sauvegarde.reussie)}</td></tr>
      ${e.sauvegarde.derniere && !e.sauvegarde.derniere.ok ? `<tr><th>${t('sv_derniere')}</th><td>${etatSauvegarde(e.sauvegarde.derniere)}</td></tr>` : ''}
      <tr><th>${t('sv_prochaine')}</th><td>${e.sauvegarde.prochaine ? date(e.sauvegarde.prochaine) : t('sv_aucune')}</td></tr></table>
</div>` : ''}
    ${e.erreurs.length ? `<div class="carte"><h2>${t('erreurs')}</h2><table>${e.erreurs.slice().reverse().map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.objet)}</td><td>${esc(x.message)}</td></tr>`).join('')}</table></div>` : ''}</div>
    <h2>${t('bmcs')}</h2>${cartesBmc(e.bmcs)}
    <h2 class="mt20">${t('schema')}</h2><div class="schema"><img alt="" src="/api/schemas/liaisons.svg?langue=${langue}&amp;theme=${themeEffectif()}&amp;t=${Date.now()}"></div>`;
  brancherCartes();
};
function cartesBmc(l) {
  if (!l.length) return `<div class="message">${t('aucune_bmc')}</div>`;
  return `<div class="cartes-bmc">${l.map(b => `<div class="carte"><h2>${esc(b.id)} — ${esc(b.solution)} · ${esc(b.modele)}</h2>
    <table class="cv"><tr><th>${t('ip')}</th><td>${esc(b.ip)} <span class="sous">(${esc(b.nom)})</span></td></tr>
    <tr><th>${t('vm')}</th><td>${esc(b.vm)}</td></tr><tr><th>${t('alim')}</th><td id="alim-${esc(b.id)}">${etatAlim(b.alimentation)}</td></tr>
    <tr><th>${t('licence')}</th><td>${esc(b.licence)}</td></tr><tr><th>${t('media')}</th><td>${esc(b.media || t('aucun'))}${b.media_etat && b.media_etat !== 'connecte' && b.media_etat !== 'deconnecte' ? ` (${esc(t('media_' + b.media_etat))})` : ''}</td></tr>
    <tr><th>${t('ecoutes')}</th><td>${['https', 'ssh', 'ipmi'].map(k => `<span class="badge ${b.ecoutes[k] ? 'ok' : 'ko'}">${k.toUpperCase()} ${b.ecoutes[k] || '—'}</span>`).join(' ')}</td></tr></table>
    <div class="actions"><a class="bouton" target="_blank" rel="noopener" href="https://${esc(b.ecoutes.ip || b.ip.split('/')[0])}${b.ecoutes.https && b.ecoutes.https !== 443 ? ':' + b.ecoutes.https : ''}/">${t('ouvrir')}</a>
    <button class="second" data-rafr="${esc(b.id)}">${t('rafraichir')}</button>${peut('operator') ? `<button class="second" data-mod="${esc(b.id)}">${t('modifier')}</button>` : ''}</div></div>`).join('')}</div>`;
}
function brancherCartes() {
  $$('[data-rafr]').forEach(x => x.onclick = async () => { const r = await essai(() => api('POST', `/api/bmcs/${x.dataset.rafr}/rafraichir`)); if (r) $(`#alim-${x.dataset.rafr}`).innerHTML = etatAlim(r.alimentation); });
  $$('[data-mod]').forEach(x => x.onclick = () => { location.hash = `#/bmc/${x.dataset.mod}`; });
}
P.bmcs = async () => { const e = await api('GET', '/api/etat'); $('#page').innerHTML = `<h1>${t('bmcs')}</h1>${cartesBmc(e.bmcs)}`; brancherCartes(); };

P.bmc = async id => {
  const e = await api('GET', '/api/etat');
  const b = e.bmcs.find(x => x.id === id);
  if (!b) { $('#page').textContent = '?'; return; }
  const p = await api('GET', `/api/bmcs/proposition?solution=${encodeURIComponent(b.id_solution)}`);
  $('#page').innerHTML = `<h1>${esc(b.id)} — ${esc(b.solution)}</h1><div class="carte"><div class="ligne-champs">
    <div><label>${t('modele')}</label><select id="mo">${p.modeles.map(m => `<option ${m === b.modele ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>
    <div><label>${t('licence')}</label><select id="li">${p.licences.map(l => `<option value="${esc(l.id)}" ${l.id === b.licence ? 'selected' : ''}>${esc(l.nom)}</option>`).join('')}</select></div>
    <div><label>${t('firmware')}</label><input id="fw" value="${esc(b.firmware)}"></div>
    <div><label>${t('ip')}</label><input id="ad" value="${esc(b.ip)}"></div><div><label>${t('nom_dns')}</label><input id="no" value="${esc(b.nom)}"></div>
    <div><label>${t('compte_root')} — ${t('mdp')}</label><input id="mr" type="password" autocomplete="new-password"></div></div>
    <div class="actions"><button id="b-ok">${t('enregistrer')}</button><button class="danger" id="b-suppr">${t('supprimer')}</button></div></div>`;
  $('#b-ok').onclick = async () => {
    const c = { modele: lu('mo'), licence: lu('li'), firmware: lu('fw') };
    if (lu('ad') !== b.ip) c.adresse = lu('ad');
    if (lu('no') !== b.nom) c.nom = lu('no');
    if ($('#mr').value) c.mot_de_passe_root = $('#mr').value;
    if (await essai(() => api('PATCH', `/api/bmcs/${id}`, c), t('fait'))) location.hash = '#/bmcs';
  };
  $('#b-suppr').onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/bmcs/${id}`), t('fait'))) location.hash = '#/bmcs'; };
};

// ------------------------------------------------------------------ assistant
const A = { etape: 1 };
P.nouvelle = async () => {
  const e = await api('GET', '/api/etat');
  if (!e.hyperviseurs.length) { $('#page').innerHTML = `<h1>${t('nouvelle')}</h1><div class="message">${t('aucune_bmc')}</div>`; return; }
  if (!A.prop || A.prop.solution !== (A.solution || 'idrac9')) A.prop = await api('GET', `/api/bmcs/proposition?solution=${encodeURIComponent(A.solution || 'idrac9')}`);
  A.hyp ||= e.hyperviseurs[0].id;
  const ent = `<h1>${t('nouvelle')}</h1><div class="etapes">${[1, 2, 3].map(n => `<span class="${A.etape === n ? 'actif' : ''}">${t('etape' + n)}</span>`).join('')}</div>`;
  if (A.etape === 1) {
    const p = A.prop;
    $('#page').innerHTML = ent + `<div class="carte"><div class="ligne-champs">
      <div><label>${t('solution')}</label><select id="so">${p.solutions.map(x => `<option value="${esc(x.id)}" ${x.id === p.solution ? 'selected' : ''}>${esc(x.editeur)} ${esc(x.nom)}</option>`).join('')}</select></div>
      <div><label>${t('modele')}</label><select id="mo">${p.modeles.map(m => `<option ${m === (A.modele || p.model) ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>
      <div><label>${t('licence')}</label><select id="li">${p.licences.map(l => `<option value="${esc(l.id)}" ${l.id === (A.licence || p.license) ? 'selected' : ''}>${esc(l.nom)}${l.media ? '' : ` (${esc(t('sans_media'))})`}</option>`).join('')}</select></div>
      <div><label>${t('firmware')}</label><input id="fw" value="${esc(A.firmware || p.firmware)}"></div>
      <div><label>${t('service_tag')}</label><input id="st" value="${esc(A.service_tag || p.service_tag)}" maxlength="${p.serie_long}"></div></div>
      <div class="actions"><button id="b-s">${t('suivant')}</button></div></div>`;
    $('#so').onchange = () => { ['modele', 'licence', 'firmware', 'service_tag', 'nom', 'utilisateur'].forEach(k => delete A[k]); A.solution = lu('so'); P.nouvelle(); };
    $('#b-s').onclick = () => { Object.assign(A, { solution: lu('so'), modele: lu('mo'), licence: lu('li'), firmware: lu('fw'), service_tag: lu('st').toUpperCase(), etape: 2 }); P.nouvelle(); };
  } else if (A.etape === 2) {
    $('#page').innerHTML = ent + `<div class="carte"><label>${t('hyperviseur')}</label><select id="hy">${e.hyperviseurs.map(h => `<option ${h.id === A.hyp ? 'selected' : ''} value="${esc(h.id)}">${esc(h.id)} — ${esc(h.adresse)}</option>`).join('')}</select>
      <p>${t('choisir_vm')}</p><div id="inv" class="attente">…</div>
      <div class="actions"><button class="second" id="b-p">${t('precedent')}</button><button id="b-s" disabled>${t('suivant')}</button></div></div>`;
    $('#hy').onchange = () => { A.hyp = lu('hy'); A.vm = null; P.nouvelle(); };
    $('#b-p').onclick = () => { A.etape = 1; P.nouvelle(); };
    $('#b-s').onclick = () => { A.etape = 3; P.nouvelle(); };
    const inv = await essai(() => api('GET', `/api/hyperviseurs/${A.hyp}/inventaire`));
    if (!inv) return;
    $('#inv').className = '';
    $('#inv').innerHTML = `<table><tr><th>VM</th><th>${t('hotes')}</th><th>${t('alim')}</th><th>${t('firmware_vm')}</th><th>vCPU</th><th>RAM</th><th>CD</th><th>BMC</th></tr>
      ${inv.vms.map(v => `<tr class="cliquable ${v.nom === A.vm ? 'choisie' : ''}" data-vm="${esc(v.nom)}" data-bmc="${esc(v.bmc || '')}"><td>${esc(v.nom)}</td><td>${esc(v.hote)}</td><td>${esc(v.alimentation)}</td><td>${esc(v.firmware)}</td><td>${v.vcpu}</td><td>${Math.round(v.memoire_mo / 1024)} Go</td><td>${v.cd ? '✓' : '—'}</td><td>${esc(v.bmc || '')}</td></tr>`).join('')}</table>`;
    $$('[data-vm]').forEach(r => r.onclick = () => { if (r.dataset.bmc) return; A.vm = r.dataset.vm; $$('[data-vm]').forEach(x => x.classList.toggle('choisie', x === r)); $('#b-s').disabled = false; });
    if (A.vm) $('#b-s').disabled = false;
  } else {
    const p = A.prop;
    A.id ||= A.vm.replace(/^[^a-z0-9]+/i, '').toLowerCase().replace(/[^a-z0-9-]/g, '-').slice(0, 30);
    $('#page').innerHTML = ent + `<div class="carte"><div class="ligne-champs">
      <div><label>${t('identifiant')}</label><input id="id" value="${esc(A.id)}"></div>
      <div><label>${t('ip')} (CIDR)</label><input id="ad" value="${esc(A.adresse || p.ip_proposee || '')}"></div>
      <div><label>${t('passerelle')}</label><input id="gw" value="${esc(A.passerelle || '')}"></div>
      <div><label>${t('nom_dns')}</label><input id="no" value="${esc(A.nom || (A.id + p.suffixe))}"></div></div>
      <div class="actions"><button class="second" id="b-v">${t('verifier')}</button><span id="v-res"></span></div>
      <h2 class="mt18">${t('certificat')}</h2>
      <label><input type="radio" name="ce" value="auto" checked class="mw0"> ${t('autosigne')}</label>
      <label><input type="radio" name="ce" value="imp" class="mw0"> ${t('importer')}</label>
      <div id="imp" hidden><label>PEM</label><textarea id="crt" rows="5" cols="70"></textarea><label>${t('cle_privee')}</label><textarea id="key" rows="5" cols="70"></textarea></div>
      <h2 class="mt18">${t('compte_root')}</h2><div class="ligne-champs">
      <div><label>${t('utilisateur')}</label><input id="ur" value="${esc(A.utilisateur || p.utilisateur)}" maxlength="${p.user_max}"></div>
      <div><label>${t('mdp')} (1-20)</label><input id="mr" value="${esc(p.mot_de_passe)}" maxlength="20"></div>
      <div><label>${t('sol')}</label><input id="sp" type="number" min="1024" max="65535"></div></div>
      <div class="actions"><button class="second" id="b-p">${t('precedent')}</button><button id="b-c">${t('creer')}</button></div></div>`;
    $$('[name=ce]').forEach(r => r.onchange = () => { $('#imp').hidden = $('[name=ce]:checked').value !== 'imp'; });
    $('#b-p').onclick = () => { A.etape = 2; P.nouvelle(); };
    $('#b-v').onclick = async () => { const r = await essai(() => api('POST', '/api/bmcs/verifier-ip', { adresse: lu('ad') })); if (r) $('#v-res').innerHTML = r.libre ? `<span class="etat-ok">${t('libre')}</span>` : `<span class="etat-ko">${t('occupee')} : ${esc(r.raison)}</span>`; };
    $('#b-c').onclick = async () => {
      const c = { id: lu('id'), solution: A.solution || 'idrac9', modele: A.modele, licence: A.licence, firmware: A.firmware, service_tag: A.service_tag,
        hyperviseur: A.hyp, vm: A.vm, adresse: lu('ad'), passerelle: lu('gw'), nom: lu('no'), utilisateur: lu('ur'), mot_de_passe: $('#mr').value,
        sol_port: $('#sp').value ? Number($('#sp').value) : null };
      if ($('[name=ce]:checked').value === 'imp') { c.certificat = $('#crt').value; c.cle = $('#key').value; }
      const v = await essai(() => api('POST', '/api/bmcs/verifier-ip', { adresse: c.adresse }));
      if (!v) return;
      if (!v.libre && !confirm(`${t('occupee')} : ${v.raison}`)) return;
      const r = await essai(() => api('POST', '/api/bmcs', c), t('fait'));
      if (r) { if (r.avertissement) message(r.avertissement, 'erreur'); Object.keys(A).forEach(k => delete A[k]); A.etape = 1; location.hash = '#/bmcs'; }
    };
  }
};

// ------------------------------------------------------------------ hyperviseurs
P.hyperviseurs = async () => {
  const e = await api('GET', '/api/etat');
  $('#page').innerHTML = `<h1>${t('hyperviseurs')}</h1>
    ${e.hyperviseurs.map(h => `<div class="carte"><h2>${esc(h.id)} — vCenter ${esc(h.adresse)}</h2><table class="cv">
      <tr><th>${t('utilisateur')}</th><td>${esc(h.utilisateur)}</td></tr><tr><th>${t('datastore')}</th><td>${esc(h.datastore)}</td></tr>
      <tr><th>${t('prefixe')}</th><td>${esc(h.perimetre.name_prefix)}</td></tr><tr><th>${t('hotes')}</th><td>${esc(h.perimetre.hosts.join(', '))}</td></tr>
      <tr><th>${t('centres')}</th><td>${esc(h.perimetre.datacenters.join(', '))}</td></tr></table>
      <div class="actions"><button class="danger" data-suppr="${esc(h.id)}">${t('supprimer')}</button></div></div>`).join('')}
    <div class="carte"><h2>vCenter</h2><div class="ligne-champs">
      <div><label>${t('identifiant')}</label><input id="hid" value="vc${e.hyperviseurs.length + 1}"></div>
      <div><label>${t('adresse')}</label><input id="had"></div><div><label>${t('port')}</label><input id="hpo" value="443" type="number"></div></div>
      <div class="ligne-champs"><div><label>${t('empreinte')}</label><input id="hem" size="70"></div><button class="second" id="b-em">${t('lire_empreinte')}</button></div>
      <div class="ligne-champs"><div><label>${t('utilisateur')}</label><input id="hus" autocomplete="off"></div>
      <div><label>${t('mdp')}</label><input id="hmd" type="password" autocomplete="new-password"></div></div>
      <div class="ligne-champs"><div><label>${t('prefixe')}</label><input id="hpr"></div><div><label>${t('hotes')}</label><input id="hho"></div>
      <div><label>${t('centres')}</label><input id="hce"></div><div><label>${t('datastore')}</label><input id="hds"></div></div>
      <div class="actions"><button id="b-ok">${t('enregistrer')}</button></div><div id="h-res"></div></div>`;
  $$('[data-suppr]').forEach(b => b.onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/hyperviseurs/${b.dataset.suppr}`), t('fait'))) P.hyperviseurs(); });
  $('#b-em').onclick = async () => { const r = await essai(() => api('POST', '/api/hyperviseurs/empreinte', { adresse: lu('had'), port: Number(lu('hpo')) })); if (r) $('#hem').value = r.empreinte; };
  const liste = s => s.split(',').map(x => x.trim()).filter(Boolean);
  $('#b-ok').onclick = async () => {
    const r = await essai(() => api('POST', '/api/hyperviseurs', { id: lu('hid'), adresse: lu('had'), port: Number(lu('hpo')), empreinte: lu('hem'),
      utilisateur: lu('hus'), mot_de_passe: $('#hmd').value, prefixe: lu('hpr'), hotes: liste(lu('hho')), centres: liste(lu('hce')), datastore: lu('hds') }), t('fait'));
    if (r) $('#h-res').innerHTML = `<div class="message ok">${esc(r.apropos?.fullName || '')} — ${t('privileges')} : ${esc(r.privileges_manquants.join(', ') || t('aucun_manque'))}</div>`;
  };
};

// ------------------------------------------------------------------ médias, journaux, audit
P.medias = async () => {
  const r = await api('GET', '/api/medias');
  $('#page').innerHTML = `<h1>${t('medias')}</h1><div class="carte"><p>${t('occupation')} : ${octets(r.occupation.utilise)} — ${octets(r.occupation.libre)} (${r.medias.length} images)</p>
    <table><tr><th>SHA-256</th><th>${t('source')}</th><th>${t('taille')}</th><th>${t('datastores')}</th><th>${t('utilise')}</th><th></th></tr>
    ${r.medias.map(m => `<tr><td class="mono">${esc(m.sha256.slice(0, 16))}…</td><td class="mono">${esc(m.source)}</td><td>${octets(m.taille)}</td><td>${esc(m.datastores.join(', '))}</td><td>${date(m.utilise)}</td>
      <td>${peut('operator') ? `<button class="second" data-p="${esc(m.sha256)}">${t('purger')}</button>` : ''}</td></tr>`).join('')}</table></div>`;
  $$('[data-p]').forEach(b => b.onclick = async () => { if (await essai(() => api('DELETE', `/api/medias/${b.dataset.p}`), t('fait'))) P.medias(); });
};
P.requetes = async () => {
  const ni = sessionStorage.getItem('kbmc-ni') === '1';
  const [l, s] = await Promise.all([api('GET', `/api/requetes?non_implementees=${ni ? 1 : 0}&limite=400`), api('GET', '/api/requetes/synthese')]);
  $('#page').innerHTML = `<h1>${t('requetes')}</h1>
    <div class="carte"><h2>${t('synthese')}</h2><table><tr><th>BMC</th><th>${t('proto')}</th><th>${t('requete')}</th><th>${t('outil')}</th><th>n</th><th>${t('date')}</th></tr>
      ${s.map(x => `<tr><td>${esc(x.bmc)}</td><td>${esc(x.proto)}</td><td class="mono">${esc(x.methode)} ${esc(x.chemin)}</td><td>${esc(x.outil)}</td><td>${x.n}</td><td>${date(x.dernier)}</td></tr>`).join('') || `<tr><td colspan="6">${t('aucun')}</td></tr>`}</table></div>
    <div class="carte"><label><input type="checkbox" id="ni" ${ni ? 'checked' : ''} class="mw0"> ${t('non_impl')}</label>
    <table><tr><th>${t('date')}</th><th>BMC</th><th>${t('proto')}</th><th>${t('client')}</th><th>${t('requete')}</th><th>${t('statut')}</th><th>ms</th><th>${t('outil')}</th></tr>
    ${l.map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.bmc)}</td><td>${esc(x.proto)}</td><td>${esc(x.client)}</td><td class="mono">${x.implemente ? '' : '<span class="etat-warn">✗ </span>'}${esc(x.methode)} ${esc(x.chemin)}</td><td>${x.statut}</td><td>${x.ms}</td><td>${esc(x.outil)}</td></tr>`).join('')}</table></div>`;
  $('#ni').onchange = () => { sessionStorage.setItem('kbmc-ni', $('#ni').checked ? '1' : '0'); P.requetes(); };
};
P.audit = async () => {
  const f = sessionStorage.getItem('kbmc-audit-filtre') || '';
  const l = await api('GET', `/api/v1/audit?filtre=${encodeURIComponent(f)}&limite=500`);
  const filtres = [['', 'tous'], ['ok', 'reussis'], ['echec', 'echecs'], ['changements', 'changements'], ['connexions', 'connexions']];
  $('#page').innerHTML = `<h1>${t('audit')}</h1><div class="carte"><div class="actions">${filtres.map(([v, k]) => `<button class="${v === f ? '' : 'second'}" data-f="${v}">${t(k)}</button>`).join('')}
      <button class="second" id="b-ch">${t('verifier_chaine')}</button></div><div id="chaine"></div>
    <div class="defile"><table><tr><th>${t('date')}</th><th>${t('acteur')}</th><th>${t('methode')}</th><th>${t('action')}</th><th>${t('objet')}</th><th>${t('resultat')}</th><th>${t('adresse_ip')}</th><th>${t('detail')}</th></tr>
    ${l.map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.acteur)}</td><td>${x.methode ? esc(t('m_' + x.methode)) : '—'}</td><td>${esc(x.action)}</td><td>${esc(x.cible)}</td>
      <td>${x.resultat === 'ok' ? '<span class="etat-ok">ok</span>' : `<span class="etat-ko">${x.resultat === 'echec' ? t('res_echec') : esc(x.resultat)}</span>`}</td><td>${esc(x.adresse)}</td><td class="mono">${esc(x.detail)}</td></tr>`).join('')}</table></div></div>`;
  $$('[data-f]').forEach(b => b.onclick = () => { sessionStorage.setItem('kbmc-audit-filtre', b.dataset.f); P.audit(); });
  $('#b-ch').onclick = async () => {
    const r = await essai(() => api('GET', '/api/v1/audit/verify'));
    if (r) $('#chaine').innerHTML = r.ok ? `<p class="etat-ok">${t('chaine_ok', r.entrees)}</p>` : `<p class="etat-ko">${t('chaine_ko', r.rupture, r.entrees)}</p>`;
  };
};

// ------------------------------------------------------------------ fichier de configuration
P.config = async () => {
  $('#page').innerHTML = `<h1>${t('config')}</h1>
    <div class="carte"><h2>${t('exporter')}</h2><label>${t('phrase')}</label><input id="ph" type="password" autocomplete="new-password" size="40">
      <div class="actions"><button id="b-ex">${t('exporter')}</button><a class="bouton second" href="/api/v1/config/schema" target="_blank">${t('schema_json')}</a></div></div>
    <div class="carte"><h2>${t('importer_cfg')}</h2><label>${t('fichier')}</label><input type="file" id="fi" accept=".yaml,.yml,.json">
      <textarea class="config" id="tx"></textarea><label>${t('phrase')}</label><input id="ph2" type="password" autocomplete="off" size="40">
      <div class="actions"><button class="second" id="b-ap">${t('apercu')}</button><button id="b-app" disabled>${t('appliquer')}</button></div><div id="diff"></div></div>
    <div class="carte"><h2>${t('revisions')}</h2><div id="revs"></div></div>`;
  api('GET', '/api/v1/config/revisions').then(l => {
    $('#revs').innerHTML = `<table><tr><th>${t('date')}</th><th>${t('auteur')}</th><th>${t('action')}</th><th></th></tr>${l.map(r => `<tr><td>${date(r.ts)}</td><td>${esc(r.auteur)}</td><td>${esc(r.action)}</td><td><button class="second" data-rev="${r.id}">${t('telecharger')}</button></td></tr>`).join('')}</table>`;
    $$('[data-rev]').forEach(b => b.onclick = () => telecharger(`/api/v1/config/revisions/${b.dataset.rev}`));
  }).catch(e => message(e.message, 'erreur'));
  $('#b-ex').onclick = async () => {
    const r = await essai(() => api('POST', '/api/config/export', { phrase: $('#ph').value }, true));
    if (!r) return;
    const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob());
    a.download = (r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'kbmc-config.yaml'; a.click();
  };
  $('#fi').onchange = async () => { const f = $('#fi').files[0]; if (f) $('#tx').value = await f.text(); };
  $('#b-ap').onclick = async () => {
    const r = await essai(() => api('POST', '/api/config/apercu', { texte: $('#tx').value, phrase: $('#ph2').value }));
    if (!r) return;
    $('#diff').innerHTML = (r.secrets_manquants.length ? `<div class="message erreur">${t('secrets_manquants')} : ${esc(r.secrets_manquants.join(', '))}</div>` : '') +
      (r.differences.length ? `<p>${t('sections')} : ${esc(r.sections.join(', '))}</p><table><tr><th>${t('chemin')}</th><th>${t('avant')}</th><th>${t('apres')}</th></tr>
      ${r.differences.map(d => `<tr><td class="mono">${esc(d.path)}</td><td class="mono diff-av">${esc(JSON.stringify(d.before))}</td><td class="mono diff-ap">${esc(JSON.stringify(d.after))}</td></tr>`).join('')}</table>` : `<p>${t('aucune_diff')}</p>`);
    $('#b-app').disabled = !r.differences.length;
  };
  $('#b-app').onclick = async () => { if (await essai(() => api('POST', '/api/config/appliquer', { texte: $('#tx').value, phrase: $('#ph2').value }), t('fait'))) $('#b-app').disabled = true; };
};

// ------------------------------------------------------------------ Mon compte
// ------------------------------------------------------------------ sauvegarde de l'application (.kbak, norme commune)
// Formulaire de destination (SMB, NFS, SFTP) commun à la page et à l'assistant ; préfixe des identifiants des champs.
function formDestination(p, d = {}, mdpDefini = false) {
  const ty = d.type || 'smb';
  return `<div class="ligne-champs"><div><label for="${p}-ty">${t('sv_type')}</label><select id="${p}-ty">${['smb', 'nfs', 'sftp'].map(x => `<option value="${x}" ${x === ty ? 'selected' : ''}>${t('d_' + x)}</option>`).join('')}</select></div>
    <div>${champ(p + '-h', t('sv_hote'), d.hote || '')}</div></div>
    <div class="ligne-champs"><div data-pour="smb">${champ(p + '-pa', t('sv_partage'), d.partage || '')}</div><div data-pour="nfs">${champ(p + '-ex', t('sv_export'), d.export || '')}</div>
    <div data-pour="sftp">${champ(p + '-po', t('port'), d.port || 22, 'number')}</div><div>${champ(p + '-ch', t('sv_chemin'), d.chemin || '')}</div></div>
    <div class="ligne-champs" data-pour="smb sftp"><div>${champ(p + '-u', t('sv_util'), d.utilisateur || '')}</div><div data-pour="smb">${champ(p + '-do', t('sv_domaine'), d.domaine || '')}</div>
    <div>${champ(p + '-m', t('sv_mdp'), '', 'secret', { ph: mdpDefini ? t('inchange') : '' })}</div></div>`;
}
function brancherDestination(p) {
  const sel = $('#' + p + '-ty'), zone = sel.closest('form');
  const maj = () => $$('[data-pour]', zone).forEach(e => { e.hidden = !e.dataset.pour.split(' ').includes(sel.value); });
  sel.onchange = maj; maj();
}
const luDestination = p => ({ type: lu(p + '-ty'), hote: lu(p + '-h'), partage: lu(p + '-pa'), export: lu(p + '-ex'), port: Number(lu(p + '-po') || 22),
  chemin: lu(p + '-ch'), utilisateur: lu(p + '-u'), domaine: lu(p + '-do') });
const etatSauvegarde = r => !r ? t('sv_aucune') : `${date(r.ts)} — ${r.ok ? `<span class="etat-ok">${t('sv_ok')}</span>` : `<span class="etat-ko">${t('sv_echec')}</span>`}${r.fichier ? ` <span class="mono">${esc(r.fichier)}</span>` : ''}${r.ok ? '' : ` — ${esc(langue === 'en' ? r.erreur_en || r.erreur : r.erreur)}`}`;
// Envoi d'un fichier .kbak (corps brut) ; en-tête X-Kbmc-Setup pendant l'assistant sans compte.
async function envoyerKbak(url, f, setup = '') {
  const h = { 'X-Kbmc': csrf, 'X-Kbmc-Langue': langue, 'Content-Type': 'application/octet-stream', 'X-Kbmc-Fichier': f.name };
  if (setup) h['X-Kbmc-Setup'] = setup;
  const x = await fetch(url, { method: 'POST', headers: h, body: f });
  const d = await x.json().catch(() => ({})); if (!x.ok) throw new Error(d.erreur || `HTTP ${x.status}`); return d;
}
const resumeApercu = r => `<p>${esc(r.entete.app)} ${esc(r.entete.version)} — ${esc(r.entete.host)} — ${esc(r.entete.created)}<br>${t('sv_elements', r.elements.length, octets(r.elements.reduce((a, e) => a + e.taille, 0)))}</p>
  <details><summary>${t('detail')}</summary><pre class="code">${esc(r.elements.map(e => `${e.chemin}  ${e.taille}`).join('\n'))}</pre></details>`;
function apresRestauration(r) {
  moi = null; csrf = ''; ecran = null; sessionStorage.removeItem('kbmc-avec-code');
  const txt = t('sv_restau_ok', r.entete.created, r.entete.version, r.entete.host, r.avant || '—');
  return fetch('/api/v1/auth/methods').then(x => x.json()).then(p => { PUB = p; location.hash = '#/tableau'; rendre(); $('#info').textContent = txt; });
}
P.appbackup = async () => {
  const b = await api('GET', '/api/v1/appbackup'), r = b.settings, s = b.status;
  const jours = [0, 1, 2, 3, 4, 5, 6].map(j => `<option value="${j}" ${j === r.jour ? 'selected' : ''}>${t('sv_j' + j)}</option>`).join('');
  $('#page').innerHTML = `<h1>${t('appbackup')}</h1><div class="message">${t('sv_intro')}<br>${t('sv_pas_config')}</div>
    <div class="grille"><div class="carte"><h2>${t('sv_etat')}</h2><table class="cv">
      <tr><th>${t('sv_derniere')}</th><td>${etatSauvegarde(s.derniere)}</td></tr><tr><th>${t('sv_reussie')}</th><td>${etatSauvegarde(s.reussie)}</td></tr>
      <tr><th>${t('sv_prochaine')}</th><td>${s.prochaine ? date(s.prochaine) : t('sv_aucune')}</td></tr>
      <tr><th>${t('sv_destination')}</th><td class="mono">${esc(s.destination || '—')}</td></tr></table>
      <div class="actions"><button id="b-run">${t('sv_lancer')}</button></div></div>
    <div class="carte"><h2>${t('sv_planif')}</h2><form id="f-sv">${caseCoche('sv-a', t('sv_actif'), r.actif)}
      <div class="ligne-champs"><div><label for="sv-f">${t('sv_frequence')}</label><select id="sv-f">${['quotidienne', 'hebdomadaire'].map(x => `<option value="${x}" ${x === r.frequence ? 'selected' : ''}>${t('sv_' + x)}</option>`).join('')}</select></div>
      <div><label for="sv-j">${t('sv_jour')}</label><select id="sv-j">${jours}</select></div><div>${champ('sv-hh', t('sv_heure'), r.heure, 'time')}</div>
      <div>${champ('sv-r', t('sv_retention'), r.retention, 'number')}</div></div>
      <h3>${t('sv_destination')}</h3>${formDestination('sv', r.destination, r.mot_de_passe_defini)}
      ${champ('sv-p1', t('sv_phrase'), '', 'secret', { ph: r.phrase_definie ? t('inchange') : '' })}${champ('sv-p2', t('sv_phrase2'), '', 'secret')}
      <div class="aide">${t('sv_phrase_aide')}</div><div class="aide">${t('sv_ports')}</div>
      <div class="actions"><button>${t('enregistrer')}</button><button type="button" class="second" id="b-test">${t('sv_tester')}</button></div></form></div></div>
    <div class="carte"><h2>${t('sv_restau_titre')}</h2><p class="aide">${t('sv_restau_aide')}</p>
      <div class="ligne-champs"><div><label for="sv-src">${t('sv_source')}</label><select id="sv-src"><option value="local">${t('sv_locales')}</option><option value="remote">${t('sv_distantes')}</option></select></div>
      <div><label for="sv-nom">${t('sv_choisir')}</label><select id="sv-nom"></select></div><div><button type="button" class="second" id="b-lister">${t('sv_lister')}</button></div></div>
      ${champ('sv-rp', t('sv_phrase'), '', 'secret')}<label for="sv-up">${t('sv_envoyer')}</label><input type="file" id="sv-up" accept=".kbak">
      <div class="actions"><button type="button" class="second" id="b-ap">${t('sv_apercu')}</button><button type="button" id="b-rest">${t('sv_restaurer')}</button></div><div id="sv-apercu"></div></div>
    <div class="carte"><h2>${t('sv_locales')}</h2><p class="aide">${t('sv_locales_aide', b.retention_local)}</p><div id="sv-l"></div></div>
    <div class="carte"><h2>${t('sv_distantes')}</h2><div id="sv-d"><button class="second" id="b-dist">${t('sv_lister')}</button></div></div>`;
  brancherDestination('sv');
  const local = b.local, tableau = (l, src) => l.length ? `<table><tr><th>${t('fichier')}</th><th>${t('taille')}</th>${src === 'local' ? `<th>${t('sv_cree')}</th><th>${t('sv_hote_src')}</th><th>${t('sv_origine')}</th>` : ''}<th></th></tr>
    ${l.map(e => `<tr><td class="mono">${esc(e.nom)}</td><td>${octets(e.taille)}</td>${src === 'local' ? `<td>${esc(e.created || '')}</td><td>${esc(e.host || '')}</td><td>${t('sv_origine_' + e.origine)}</td>` : ''}
      <td><button class="second" data-tel="${esc(e.nom)}" data-src="${src}">${t('telecharger')}</button>${src === 'local' ? ` <button class="second" data-sup="${esc(e.nom)}">${t('supprimer')}</button>` : ''}</td></tr>`).join('')}</table>` : `<p>${t('sv_aucune')}</p>`;
  const brancherListe = () => {
    $$('[data-tel]').forEach(x => x.onclick = () => telecharger(`/api/v1/appbackup/${x.dataset.src === 'local' ? 'files' : 'remote'}/${encodeURIComponent(x.dataset.tel)}`));
    $$('[data-sup]').forEach(x => x.onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/v1/appbackup/files/${encodeURIComponent(x.dataset.sup)}`), t('fait'))) P.appbackup(); });
  };
  $('#sv-l').innerHTML = tableau(local, 'local'); brancherListe();
  let distants = [];
  const choix = () => { const l = lu('sv-src') === 'local' ? local : distants; $('#sv-nom').innerHTML = l.map(e => `<option>${esc(e.nom)}</option>`).join(''); };
  const listerDistants = async () => { const d = await essai(() => api('GET', '/api/v1/appbackup/remote')); if (!d) return; distants = d.files.slice().reverse(); $('#sv-d').innerHTML = tableau(distants, 'remote'); brancherListe(); choix(); };
  choix();
  $('#sv-src').onchange = () => { if (lu('sv-src') === 'remote' && !distants.length) listerDistants(); else choix(); };
  $('#b-lister').onclick = () => lu('sv-src') === 'remote' ? listerDistants() : P.appbackup();
  $('#b-dist').onclick = listerDistants;
  $('#b-run').onclick = async () => { const x = await essai(() => api('POST', '/api/v1/appbackup/run', {})); if (x) { await P.appbackup(); message(t('sv_lancee', x.fichier), 'ok'); } };
  $('#b-test').onclick = async () => {
    const c = { destination: luDestination('sv') }; if ($('#sv-m').value) c.password = $('#sv-m').value;
    const x = await essai(() => api('POST', '/api/v1/appbackup/test', c)); if (x) message(t('sv_test_ok', x.destination), 'ok');
  };
  $('#f-sv').onsubmit = async ev => {
    ev.preventDefault();
    if ($('#sv-p1').value !== $('#sv-p2').value) return message(t('sv_phrases_diff'), 'erreur');
    const c = { actif: $('#sv-a').checked, frequence: lu('sv-f'), jour: Number(lu('sv-j')), heure: lu('sv-hh'), retention: Number(lu('sv-r')), destination: luDestination('sv') };
    if ($('#sv-m').value) c.password = $('#sv-m').value; if ($('#sv-p1').value) c.passphrase = $('#sv-p1').value;
    if (await essai(() => api('PUT', '/api/v1/appbackup/settings', c), t('fait'))) P.appbackup();
  };
  $('#sv-up').onchange = async () => { const f = $('#sv-up').files[0]; if (f && await essai(() => envoyerKbak('/api/v1/appbackup/upload', f), t('fait'))) P.appbackup(); };
  const choisi = () => ({ source: lu('sv-src'), name: lu('sv-nom'), passphrase: $('#sv-rp').value });
  $('#b-ap').onclick = async () => { const x = await essai(() => api('POST', '/api/v1/appbackup/preview', choisi())); if (x) $('#sv-apercu').innerHTML = resumeApercu(x); };
  $('#b-rest').onclick = async () => {
    const c = choisi(); if (!c.name || !confirm(t('sv_confirmer', c.name))) return;
    const x = await essai(() => apiReauth('POST', '/api/v1/appbackup/restore', c)); if (x) apresRestauration(x);
  };
};

// Assistant : « Restaurer une sauvegarde » (fichier ou destination + phrase de passe), dès le début.
function assistantRestaurer(erreur) {
  const setup = ecran.jeton || '', suite = ecran.suite || 'machine';
  carteConnexion(`<h2>${t('et_restaurer')}</h2><p class="aide">${t('as_restau_aide')}</p><form id="f">
    <label for="ar-src">${t('sv_source')}</label><select id="ar-src"><option value="file">${t('sv_src_fichier')}</option><option value="remote">${t('sv_src_dest')}</option></select>
    <div id="ar-fichier"><label for="ar-f">${t('fichier')}</label><input type="file" id="ar-f" accept=".kbak"></div>
    <div id="ar-dest" hidden>${formDestination('ar', { type: 'smb' })}<div class="actions"><button type="button" class="second" id="b-ar-l">${t('sv_lister')}</button></div>
      <label for="ar-nom">${t('sv_choisir')}</label><select id="ar-nom"></select></div>
    ${champ('ar-p', t('sv_phrase'), '', 'secret')}<div id="ar-apercu"></div>
    <div class="actions"><button type="button" class="second" id="b-ar-ap">${t('sv_apercu')}</button><button>${t('sv_restaurer')}</button>
      <button type="button" class="second" id="b-ar-passer">${t('passer')}</button></div></form>`, '', 'restaurer');
  brancherDestination('ar');
  $('#ar-src').onchange = () => { $('#ar-fichier').hidden = lu('ar-src') !== 'file'; $('#ar-dest').hidden = lu('ar-src') === 'file'; };
  const dest = () => { const d = { destination: luDestination('ar') }; if ($('#ar-m').value) d.password = $('#ar-m').value; return d; };
  let envoye = '';
  $('#b-ar-l').onclick = async () => {
    try { const r = await api('POST', '/api/v1/setup/restore/remote', { session: setup, ...dest() }); $('#ar-nom').innerHTML = r.files.slice().reverse().map(e => `<option>${esc(e.nom)}</option>`).join(''); } catch (e) { erreur(e); }
  };
  const corps = async () => {
    const c = { session: setup, passphrase: $('#ar-p').value };
    if (lu('ar-src') === 'remote') return { ...c, ...dest(), source: 'remote', name: lu('ar-nom') };
    const f = $('#ar-f').files[0]; if (!f) throw new Error(t('sv_src_fichier'));
    if (envoye !== f.name + f.size) { await envoyerKbak('/api/v1/setup/restore/upload', f, setup); envoye = f.name + f.size; }
    return { ...c, source: 'local', name: f.name };
  };
  $('#b-ar-ap').onclick = async () => { try { $('#ar-apercu').innerHTML = resumeApercu(await api('POST', '/api/v1/setup/restore', { ...(await corps()), preview: true })); } catch (e) { erreur(e); } };
  $('#b-ar-passer').onclick = () => { ecran = { type: suite, ...(ecran.reprise || {}) }; pageConnexion(); };
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    try { const c = await corps(); if (!confirm(t('sv_confirmer', c.name))) return; apresRestauration(await api('POST', '/api/v1/setup/restore', c)); } catch (e) { erreur(e); }
  };
}
// Assistant : proposition de la sauvegarde planifiée (quotidienne 02:00, 14 fichiers), avant « Terminé ».
function assistantSauvegarde(erreur) {
  carteConnexion(`<h2>${t('et_sauvegarde')}</h2><p class="aide">${t('as_sauv_aide')}</p><form id="f">
    <div class="ligne-champs"><div><label for="as-f">${t('sv_frequence')}</label><select id="as-f"><option value="quotidienne">${t('sv_quotidienne')}</option><option value="hebdomadaire">${t('sv_hebdomadaire')}</option></select></div>
    <div>${champ('as-hh', t('sv_heure'), '02:00', 'time')}</div><div>${champ('as-r', t('sv_retention'), 14, 'number')}</div></div>
    ${formDestination('as', { type: 'smb' })}${champ('as-p1', t('sv_phrase'), '', 'secret')}${champ('as-p2', t('sv_phrase2'), '', 'secret')}
    <div class="aide">${t('sv_phrase_aide')}</div>
    <div class="actions"><button>${t('enregistrer')}</button><button type="button" class="second" id="b-as-t">${t('sv_tester')}</button><button type="button" class="second" id="b-as-passer">${t('passer')}</button></div></form>`, '', 'sauvegarde');
  brancherDestination('as');
  const pw = () => $('#as-m').value ? { password: $('#as-m').value } : {};
  $('#b-as-t').onclick = async () => { try { const x = await api('POST', '/api/v1/appbackup/test', { destination: luDestination('as'), ...pw() }); $('#info').textContent = t('sv_test_ok', x.destination); $('#err').textContent = ''; } catch (e) { erreur(e); } };
  $('#b-as-passer').onclick = () => { ecran = { type: 'fin' }; pageConnexion(); };
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    try {
      if ($('#as-p1').value !== $('#as-p2').value) throw new Error(t('sv_phrases_diff'));
      await api('PUT', '/api/v1/appbackup/settings', { actif: true, frequence: lu('as-f'), jour: 0, heure: lu('as-hh'), retention: Number(lu('as-r')),
        destination: luDestination('as'), passphrase: $('#as-p1').value, ...pw() });
      ecran = { type: 'fin' }; pageConnexion();
    } catch (e) { erreur(e); }
  };
}
P.account = async () => {
  moi = await api('GET', '/api/v1/me');
  if (!moi.local) {
    $('#page').innerHTML = `<h1>${t('account')}</h1><div class="carte"><table class="cv"><tr><th>${t('identifiant')}</th><td>${esc(moi.utilisateur)}</td></tr>
      <tr><th>${t('role')}</th><td>${esc(nomRole(moi.role))}</td></tr><tr><th>${t('methode')}</th><td>${esc(t('m_' + moi.methode))}</td></tr></table>
      <p class="aide">${t('compte_info', esc(moi.utilisateur), esc(t('m_' + moi.methode)))}</p></div>`;
    return;
  }
  $('#page').innerHTML = `<h1>${t('account')}</h1><div class="grille">
    <div class="carte"><h2>${esc(moi.utilisateur)} · ${esc(nomRole(moi.role))} · ${esc(t('m_' + moi.methode))}</h2>
      <label>${t('actuel')}</label><input id="a0" type="password" autocomplete="current-password">
      <label>${t('nouveau_mdp')}</label><input id="a1" type="password" autocomplete="new-password">
      <div class="actions"><button id="b-mdp">${t('changer_mdp')}</button></div></div>
    <div class="carte"><h2>${t('double_auth')}</h2>${moi.totp ? `<p class="etat-ok">${t('totp_actif')}</p><label>${t('code_6')}</label><input id="tr" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono"><div class="actions"><button class="second" id="b-tr">${t('retirer_totp')}</button></div>`
      : `<div class="actions"><button id="b-td">${t('activer_totp')}</button></div><div id="enrol"></div>`}</div></div>`;
  $('#b-mdp').onclick = () => essai(() => api('POST', '/api/v1/me/password', { actuel: $('#a0').value, nouveau: $('#a1').value }), t('mdp_change'));
  if (moi.totp) $('#b-tr').onclick = async () => { if (await essai(() => api('POST', '/api/v1/me/totp/disable', { code: lu('tr') }), t('totp_desactive'))) P.account(); };
  else $('#b-td').onclick = async () => {
    const r = await essai(() => api('POST', '/api/v1/me/totp/start'));
    if (!r) return;
    $('#enrol').innerHTML = `<h3>${t('activer_2fa')}</h3><p>${t('scanner')}</p>${blocQr(r)}<label>${t('code_6')}</label><input id="tc" inputmode="numeric" maxlength="6" autocomplete="one-time-code" class="mono"><div class="actions"><button id="b-tc">${t('activer')}</button></div>`;
    $('#b-tc').onclick = async () => { if (await essai(() => api('POST', '/api/v1/me/totp/enable', { code: lu('tc') }), t('totp_active'))) P.account(); };
  };
};

// ------------------------------------------------------------------ Accès & sécurité
// o : { min, max, ph (texte d'aide dans le champ) } ; type « secret » : mot de passe jamais prérempli
const champ = (id, lib, v = '', type = 'text', o = {}) => `<label for="${id}">${lib}</label><input id="${id}" type="${type === 'secret' ? 'password' : type}" value="${esc(v)}"
  autocomplete="${type === 'secret' ? 'off' : 'on'}" min="${o.min ?? ''}" max="${o.max ?? ''}" placeholder="${esc(o.ph ?? '')}">`;
const caseCoche = (id, lib, v) => `<label class="case"><input type="checkbox" id="${id}" ${v ? 'checked' : ''}> ${lib}</label>`;
const groupesRoles = (p, c) => `<div class="ligne-champs">${['admin', 'operator', 'reader'].map(r => `<div>${champ(p + r, nomRole(r), c['groups_' + r].join(', '))}</div>`).join('')}</div>`;
P.access = async () => {
  const [a, l, j] = await Promise.all([api('GET', '/api/v1/access'), api('GET', '/api/v1/access/local'), api('GET', '/api/v1/access/tokens')]);
  const o = a.oidc, d = a.ad;
  const interrupteur = (id, lib, v, fixe) => `<tr><td>${lib}</td><td><label class="case"><input type="checkbox" id="${id}" ${v ? 'checked' : ''} ${fixe ? 'disabled' : ''}> ${v ? t('actif') : t('inactif')}</label></td></tr>`;
  $('#page').innerHTML = `<h1>${t('access')}</h1>
    <div class="carte"><h2>${t('methodes')}</h2><table class="cv">${interrupteur('mo', t('oidc_titre'), o.enabled)}${interrupteur('ma', t('ad_titre'), d.enabled)}
      ${interrupteur('ml', t('locaux'), true, true)}</table><p class="aide">${t('locaux_aide')}</p></div>
    <div class="carte"><h2>${t('oidc_titre')}</h2>
      ${champ('o-iss', t('issuer'), o.issuer, 'url', { ph: 'https://keycloak.exemple.lan/realms/exemple' })}
      <div class="ligne-champs"><div>${champ('o-cli', t('client_id'), o.client_id)}</div><div>${champ('o-sec', t('client_secret'), '', 'secret', { ph: o.secret_defini ? t('inchange') : '' })}</div>
      <div>${champ('o-gc', t('claim_groupes'), o.groups_claim)}</div><div>${champ('o-uc', t('claim_util'), o.username_claim)}</div></div>
      ${champ('o-url', t('url_pub'), o.public_url, 'url')}<div class="aide">${t('url_pub_aide', esc(o.public_url || location.origin))}</div>
      <h3>${t('groupes_roles')}</h3>${groupesRoles('o-g-', o)}
      <div class="actions"><button id="b-o">${t('enregistrer')}</button><button class="second" id="b-ot">${t('tester')}</button></div><div id="o-res"></div></div>
    <div class="carte"><h2>${t('ad_titre')}</h2>
      ${champ('a-srv', t('serveurs_ldap'), d.servers.join(', '))}
      <div class="ligne-champs"><div>${champ('a-base', t('base_dn'), d.base_dn)}</div><div>${champ('a-bu', t('bind_user'), d.bind_user)}</div>
      <div>${champ('a-bp', t('bind_mdp'), '', 'secret', { ph: d.secret_defini ? t('inchange') : '' })}</div>
      <div><label for="a-attr">${t('attr_util')}</label><select id="a-attr">${['sAMAccountName', 'userPrincipalName', 'uid', 'mail'].map(x => `<option ${x === d.user_attribute ? 'selected' : ''}>${x}</option>`).join('')}</select></div></div>
      ${caseCoche('a-tls', t('verif_tls'), d.verify_tls)} ${caseCoche('a-st', t('starttls'), d.starttls)}
      <label for="a-ca">${t('ca_pem')}</label><textarea id="a-ca" class="config court">${esc(d.ca_pem)}</textarea>
      <h3>${t('groupes_roles')}</h3>${groupesRoles('a-g-', d)}
      <div class="actions"><button id="b-a">${t('enregistrer')}</button></div>
      <div class="ligne-champs"><div>${champ('a-tu', t('essai_util'))}</div><div>${champ('a-tp', t('essai_mdp'), '', 'secret')}</div><button class="second" id="b-at">${t('tester')}</button></div><div id="a-res"></div></div>
    <div class="carte"><h2>${t('locaux')}</h2><table><tr><th>${t('identifiant')}</th><th>${t('role')}</th><th>TOTP</th><th>${t('derniere_cnx')}</th><th></th></tr>
      ${l.map(c => `<tr><td>${esc(c.utilisateur)}</td><td>${esc(nomRole(c.role))}</td><td>${c.totp ? '✓' : '—'}</td><td>${date(c.derniere) || '—'}</td><td>
        ${c.totp ? `<button class="second" data-rt="${esc(c.utilisateur)}">${t('reset_totp')}</button>` : ''}${c.principal ? '' : `<button class="second" data-s="${esc(c.utilisateur)}">${t('supprimer')}</button>`}</td></tr>`).join('')}</table>
      <div class="ligne-champs"><div>${champ('nu', t('identifiant'))}</div><div><label for="nr">${t('role')}</label><select id="nr">${['reader', 'operator', 'admin'].map(r => `<option value="${r}">${esc(nomRole(r))}</option>`).join('')}</select></div>
      <div>${champ('nm', t('mdp'), '', 'secret')}</div><button id="b-nu">${t('ajouter')}</button></div></div>
    <div class="carte"><h2>${t('jetons')}</h2><table><tr><th>${t('nom')}</th><th>${t('role')}</th><th>${t('expire')}</th><th>${t('dernier_usage')}</th><th>${t('cree_par')}</th><th></th></tr>
      ${j.map(x => `<tr><td>${esc(x.nom)}</td><td>${esc(nomRole(x.role))}</td><td>${x.expire ? date(x.expire) : t('jamais')}</td><td>${date(x.dernier) || '—'}</td><td>${esc(x.cree_par)}</td><td><button class="second" data-rv="${esc(x.id)}">${t('revoquer')}</button></td></tr>`).join('')}</table>
      <div class="ligne-champs"><div>${champ('jn', t('nom'))}</div><div><label for="jr">${t('role')}</label><select id="jr">${['reader', 'operator', 'admin'].map(r => `<option value="${r}">${esc(nomRole(r))}</option>`).join('')}</select></div>
      <div>${champ('jd', t('jours'), '', 'number', { min: 1, max: 3650 })}</div><button id="b-j">${t('creer_jeton')}</button></div><div id="j-res"></div></div>
    <div class="carte"><h2>${t('ssh_titre')}</h2><p>${t('ssh_aide', 'kbmc-ops')}</p></div>`;
  const oidc = () => ({ issuer: lu('o-iss'), client_id: lu('o-cli'), groups_claim: lu('o-gc'), username_claim: lu('o-uc'), public_url: lu('o-url'),
    groups_admin: liste(lu('o-g-admin')), groups_operator: liste(lu('o-g-operator')), groups_reader: liste(lu('o-g-reader')), client_secret: $('#o-sec').value });
  const ad = () => ({ servers: liste(lu('a-srv')), base_dn: lu('a-base'), bind_user: lu('a-bu'), user_attribute: lu('a-attr'), verify_tls: $('#a-tls').checked,
    starttls: $('#a-st').checked, ca_pem: $('#a-ca').value.trim(), groups_admin: liste(lu('a-g-admin')), groups_operator: liste(lu('a-g-operator')),
    groups_reader: liste(lu('a-g-reader')), bind_password: $('#a-bp').value });
  $('#mo').onchange = async () => { if (!await essai(() => api('PUT', '/api/v1/access/oidc', { ...oidc(), enabled: $('#mo').checked }), t('fait'))) $('#mo').checked = !$('#mo').checked; P.access(); };
  $('#ma').onchange = async () => { if (!await essai(() => api('PUT', '/api/v1/access/ad', { ...ad(), enabled: $('#ma').checked }), t('fait'))) $('#ma').checked = !$('#ma').checked; P.access(); };
  $('#b-o').onclick = async () => { if (await essai(() => api('PUT', '/api/v1/access/oidc', oidc()), t('fait'))) P.access(); };
  $('#b-a').onclick = async () => { if (await essai(() => api('PUT', '/api/v1/access/ad', ad()), t('fait'))) P.access(); };
  $('#b-ot').onclick = async () => { const r = await essai(() => api('POST', '/api/v1/access/oidc/test'), t('test_ok')); if (r) $('#o-res').innerHTML = `<pre class="code">${esc(JSON.stringify(r, null, 1))}</pre>`; };
  $('#b-at').onclick = async () => { const r = await essai(() => api('POST', '/api/v1/access/ad/test', { username: lu('a-tu'), password: $('#a-tp').value }), t('test_ok')); if (r) $('#a-res').innerHTML = `<pre class="code">${esc(JSON.stringify(r, null, 1))}</pre>`; };
  $$('[data-s]').forEach(b => b.onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/v1/access/local/${encodeURIComponent(b.dataset.s)}`), t('fait'))) P.access(); });
  $$('[data-rt]').forEach(b => b.onclick = async () => { if (confirm(t('reset_totp') + ' ?') && await essai(() => api('POST', `/api/v1/access/local/${encodeURIComponent(b.dataset.rt)}/totp/reset`), t('fait'))) P.access(); });
  $$('[data-rv]').forEach(b => b.onclick = async () => { if (confirm(t('revoquer') + ' ?') && await essai(() => api('DELETE', `/api/v1/access/tokens/${b.dataset.rv}`), t('fait'))) P.access(); });
  $('#b-nu').onclick = async () => { if (await essai(() => api('POST', '/api/v1/access/local', { utilisateur: lu('nu'), role: lu('nr'), mot_de_passe: $('#nm').value }), t('fait'))) P.access(); };
  $('#b-j').onclick = async () => {
    const r = await essai(() => api('POST', '/api/v1/access/tokens', { name: lu('jn'), role: lu('jr'), days: lu('jd') ? Number(lu('jd')) : null }));
    if (!r) return;
    await P.access();
    $('#j-res').innerHTML = `<div class="message ok">${t('jeton_cree')}</div><code class="mono qr-secret">${esc(r.valeur)}</code>`;
  };
};

// ------------------------------------------------------------------ Réglages (propres à kbmc)
P.settings = async () => {
  const r = await api('GET', '/api/v1/settings');
  $('#page').innerHTML = `<h1>${t('settings')}</h1><div class="carte"><p class="aide">${t('reglages_aide')}</p>
    ${caseCoche('s-ni', t('opt_ni'), r.unimplemented_log)}${champ('s-j', t('opt_jours'), r.request_log_days, 'number', { min: 1, max: 365 })}
    <div class="actions"><button id="b-s">${t('enregistrer')}</button></div></div>`;
  $('#b-s').onclick = () => essai(() => api('PUT', '/api/v1/settings', { unimplemented_log: $('#s-ni').checked, request_log_days: Number(lu('s-j')) }), t('fait'));
};

// ------------------------------------------------------------------ Système
const duree = s => { s = Math.max(0, Math.floor(s)); const j = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return `${j ? `${j} ${t('abr_j')} ` : ''}${h} h ${m} min`; };
P.system = async () => {
  const s = await api('GET', '/api/v1/system'), m = s.machine, c = s.certificat, n = s.reseau, adm = peut('admin');
  $('#page').innerHTML = `<h1>${t('system')}</h1><div class="grille">
    <div class="carte"><h2>${t('machine')}</h2><table class="cv"><tr><th>${t('hote')}</th><td>${esc(m.hostname)}</td></tr><tr><th>${t('systeme_os')}</th><td>${esc(m.systeme)} (${esc(m.noyau)})</td></tr>
      <tr><th>${t('ap_version')}</th><td>kbmc ${esc(m.version)}</td></tr><tr><th>${t('depuis')}</th><td>${m.depuis ? `${date(m.depuis)} (${duree(m.heure - m.depuis)})` : '—'}</td></tr>
      <tr><th>${t('charge')}</th><td>${(m.charge || []).join(' · ')}</td></tr><tr><th>${t('memoire')}</th><td>${octets(m.memoire.totale - m.memoire.disponible)} / ${octets(m.memoire.totale)}</td></tr>
      <tr><th>${t('heure')}</th><td>${date(m.heure)} — ${m.synchronisee === null ? '—' : m.synchronisee ? `<span class="etat-ok">${t('synchro')}</span>` : `<span class="etat-warn">${t('non_synchro')}</span>`}</td></tr>
      <tr><th>${t('fuseau')}</th><td>${esc(m.fuseau)}</td></tr><tr><th>NTP</th><td>${esc(m.ntp.join(', ') || '—')}</td></tr></table></div>
    ${adm ? `<div class="carte"><h2>${t('reglages_machine')}</h2>${champ('h', t('hote'), s.reglages.hostname)}${champ('z', t('fuseau'), s.reglages.timezone)}${champ('n', t('ntp'), s.reglages.ntp.join(', '))}
      <div class="actions"><button id="b-h">${t('enregistrer')}</button></div></div>
    <div class="carte"><h2>${t('reseau')}</h2><label for="r-m">${t('mode')}</label><select id="r-m"><option value="dhcp" ${n.mode === 'dhcp' ? 'selected' : ''}>${t('dhcp')}</option><option value="static" ${n.mode === 'static' ? 'selected' : ''}>${t('statique')}</option></select>
      ${champ('r-a', t('adresse_pref'), n.address || '')}${champ('r-g', t('passerelle'), n.gateway || '')}${champ('r-d', t('dns'), n.dns.join(', '))}${champ('r-s', t('domaine'), n.search.join(', '))}
      <p class="aide">${t('reseau_aide')}</p><div class="actions"><button id="b-r">${t('enregistrer')}</button></div></div>` : ''}
    <div class="carte"><h2>${t('cert_https')}</h2>${c ? `<table class="cv"><tr><th>${t('sujet')}</th><td>${esc(c.sujet)}</td></tr><tr><th>${t('emetteur')}</th><td>${esc(c.emetteur)}</td></tr>
      <tr><th>${t('validite')}</th><td>${esc(c.debut.slice(0, 10))} → ${esc(c.fin.slice(0, 10))}</td></tr><tr><th>SAN</th><td>${esc(c.san.join(', '))}</td></tr><tr><th>SHA-256</th><td class="mono">${esc(c.empreinte_sha256)}</td></tr></table>` : '—'}
      ${adm ? `<label for="c-c">${t('certificat_pem')}</label><textarea id="c-c" class="config court"></textarea><label for="c-k">${t('cle_privee')}</label><textarea id="c-k" class="config court"></textarea>
      <p class="aide">${t('cert_aide')}</p><div class="actions"><button id="b-ci">${t('importer_cert')}</button><button class="second" id="b-cr">${t('regenerer')}</button></div>` : ''}</div>
    ${adm ? `<div class="carte"><h2>${t('alimentation')}</h2><div class="actions"><button class="second" id="b-reboot">${t('redemarrer')}</button><button class="danger" id="b-off">${t('eteindre')}</button></div></div>` : ''}</div>`;
  if (!adm) return;
  $('#b-h').onclick = () => essai(() => api('PUT', '/api/v1/system/host', { hostname: lu('h'), timezone: lu('z'), ntp: liste(lu('n')) }), t('fait'));
  $('#b-r').onclick = () => essai(() => api('PUT', '/api/v1/system/network', { mode: lu('r-m'), address: lu('r-a') || null, gateway: lu('r-g') || null, dns: liste(lu('r-d')), search: liste(lu('r-s')) }), t('fait'));
  $('#b-ci').onclick = () => essai(() => api('PUT', '/api/v1/system/tls', { cert: $('#c-c').value, key: $('#c-k').value }), t('cert_aide'));
  $('#b-cr').onclick = () => { if (confirm(t('regenerer') + ' ?')) essai(() => api('POST', '/api/v1/system/tls/selfsigned'), t('cert_aide')); };
  const alim = a => async () => { if (confirm((a === 'reboot' ? t('redemarrer') : t('eteindre')) + ' ?')) await essai(() => apiReauth('POST', '/api/v1/system/power', { action: a }), t('demande_envoyee')); };
  $('#b-reboot').onclick = alim('reboot');
  $('#b-off').onclick = alim('poweroff');
};

// ------------------------------------------------------------------ Mises à jour
P.updates = async () => {
  const u = await api('GET', '/api/v1/updates'), adm = peut('admin'), d = u.derniere;
  const etiquette = u.disponible ? `<span class="badge warn">${t('disponible')}</span>` : `<span class="badge ok">${t('a_jour')}</span>`;
  const res = u.resultat ? (u.resultat.ok ? `<span class="etat-ok">kbmc ${esc(u.resultat.version)} — ${date(u.resultat.ts)}</span>` : `<span class="etat-ko">${esc(u.resultat.erreur)}</span>`) : '—';
  $('#page').innerHTML = `<h1>${t('updates')}</h1><div class="grille">
    <div class="carte"><h2>kbmc</h2><table class="cv"><tr><th>${t('installee')}</th><td>${esc(u.installee)}${u.ova ? ` <span class="sous">(${t('ap_ova')} ${esc(u.ova.version)})</span>` : ''}</td></tr>
      <tr><th>${t('disponible')}</th><td>${d ? esc(d.version) + ' — ' + etiquette : '—'}</td></tr>
      <tr><th>${t('maj_resultat')}</th><td>${res}</td></tr></table>
      ${d && d.notes ? `<details><summary>${t('notes')}</summary><pre class="code">${esc(d.notes)}</pre></details>` : ''}
      <div class="actions"><button class="second" id="b-v">${t('verifier_maj')}</button>${adm ? `<button id="b-a">${t('appliquer_maj')}</button>` : ''}</div></div>
    ${adm ? `<div class="carte"><h2>${t('source')}</h2><label for="u-s">${t('source')}</label><select id="u-s">${['github', 'gitlab', 'http', 'file'].map(x => `<option value="${x}" ${x === u.source ? 'selected' : ''}>${t('src_' + x)}</option>`).join('')}</select>
      ${champ('u-u', t('url'), u.url, 'url')}<div class="aide">${esc(t('url_aide'))}</div>${champ('u-t', t('jeton_gitlab'), '', 'secret', { ph: u.jeton_defini ? t('inchange') : '' })}
      <div class="actions"><button id="b-s">${t('enregistrer')}</button></div>
      <label for="u-f">${esc(t('deposer'))}</label><input type="file" id="u-f" accept=".tar.gz,.tgz">${u.depose ? `<p class="mono">${esc(u.depose.version)} — ${esc(u.depose.sha256)}</p>` : ''}</div>` : ''}</div>`;
  $('#b-v').onclick = async () => { if (await essai(() => api('POST', '/api/v1/updates/check'))) P.updates(); };
  if (!adm) return;
  $('#b-a').onclick = async () => { if (await essai(() => apiReauth('POST', '/api/v1/updates/apply'), t('maj_lancee'))) P.updates(); };
  $('#b-s').onclick = async () => {
    const c = { source: lu('u-s'), url: lu('u-u') }; if ($('#u-t').value) c.token = $('#u-t').value;
    if (await essai(() => api('PUT', '/api/v1/updates/source', c), t('fait'))) P.updates();
  };
  $('#u-f').onchange = async () => {
    const f = $('#u-f').files[0]; if (!f) return;
    const r = await essai(async () => {
      const x = await fetch('/api/v1/updates/upload', { method: 'POST', headers: { 'X-Kbmc': csrf, 'X-Kbmc-Langue': langue, 'Content-Type': 'application/gzip' }, body: f });
      const d = await x.json().catch(() => ({})); if (!x.ok) throw new Error(d.erreur || `HTTP ${x.status}`); return d;
    }, t('fait'));
    if (r) P.updates();
  };
};

// ------------------------------------------------------------------ Alertes
P.alerts = async () => {
  const g = await api('GET', '/api/v1/alerts'), a = g.config;
  $('#page').innerHTML = `<h1>${t('alerts')}</h1>
    <div class="carte"><h2>${t('problemes')}</h2>${g.problemes.length ? `<table>${g.problemes.map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.objet)}</td><td>${esc(x.message)}</td></tr>`).join('')}</table>` : `<p class="etat-ok">${t('aucun_pb')}</p>`}</div>
    <div class="carte"><h2>${t('serveur_envoi')}</h2>${caseCoche('al-on', t('actif'), a.enabled)}<p class="aide">${t('alertes_aide')}</p>
      <div class="ligne-champs"><div><label for="al-f">${t('fournisseur')}</label><select id="al-f">${['relay', 'gmail', 'm365', 'outlook'].map(x => `<option value="${x}" ${x === a.provider ? 'selected' : ''}>${t('f_' + x)}</option>`).join('')}</select></div>
      <div>${champ('al-h', t('adresse'), a.host)}</div><div>${champ('al-p', t('port'), a.port, 'number', { min: 1, max: 65535 })}</div>
      <div><label for="al-s">${t('securite')}</label><select id="al-s">${['starttls', 'tls', 'none'].map(x => `<option ${x === a.security ? 'selected' : ''}>${x}</option>`).join('')}</select></div></div>
      <div class="ligne-champs"><div>${champ('al-u', t('smtp_user'), a.username)}</div><div>${champ('al-m', t('smtp_mdp'), '', 'secret', { ph: g.secret_defini ? t('inchange') : '' })}</div></div>
      ${champ('al-e', t('expediteur'), a.sender, 'email')}${champ('al-d', t('destinataires'), a.recipients.join(', '))}
      <div class="ligne-champs"><div><label for="al-r">${t('rapport')}</label><select id="al-r">${['off', 'daily', 'weekly'].map(x => `<option value="${x}" ${x === a.report ? 'selected' : ''}>${t('r_' + x)}</option>`).join('')}</select></div>
      <div>${champ('al-rh', t('heure_rapport'), a.report_hour, 'number', { min: 0, max: 23 })}</div></div>
      <div class="actions"><button id="b-al">${t('enregistrer')}</button><button class="second" id="b-at">${t('essai_mail')}</button></div></div>`;
  $('#al-f').onchange = () => { const f = g.fournisseurs[lu('al-f')]; if (f.host) $('#al-h').value = f.host; $('#al-p').value = f.port; $('#al-s').value = f.security; };
  $('#b-al').onclick = () => {
    const c = { enabled: $('#al-on').checked, provider: lu('al-f'), host: lu('al-h'), port: Number(lu('al-p')), security: lu('al-s'), username: lu('al-u'),
      sender: lu('al-e'), recipients: liste(lu('al-d')), report: lu('al-r'), report_hour: Number(lu('al-rh')) };
    if ($('#al-m').value) c.password = $('#al-m').value;
    return essai(() => api('PUT', '/api/v1/alerts', c), t('fait'));
  };
  $('#b-at').onclick = () => essai(() => api('POST', '/api/v1/alerts/test', {}), t('fait'));
};

// ------------------------------------------------------------------ Journaux
P.logs = async () => {
  const g = await api('GET', '/api/v1/logs/syslog'), c = g.config;
  $('#page').innerHTML = `<h1>${t('logs')}</h1><div class="grille">
    <div class="carte"><h2>${t('syslog_titre')}</h2><p class="aide">${t('syslog_aide')}</p>${caseCoche('sl-on', t('actif'), c.enabled)}
      <div class="ligne-champs"><div>${champ('sl-h', t('adresse'), c.host)}</div><div>${champ('sl-p', t('port'), c.port, 'number', { min: 1, max: 65535 })}</div>
      <div><label for="sl-pr">${t('protocole')}</label><select id="sl-pr">${['udp', 'tcp', 'tls'].map(x => `<option value="${x}" ${x === c.protocol ? 'selected' : ''}>${x.toUpperCase()}</option>`).join('')}</select></div></div>
      <label for="sl-ca">${t('ca_pem')}</label><textarea id="sl-ca" class="config court">${esc(c.ca_pem)}</textarea>
      ${g.derniere_erreur ? `<p class="etat-ko">${esc(g.derniere_erreur)}</p>` : ''}
      <div class="actions"><button id="b-sl">${t('enregistrer')}</button><button class="second" id="b-st">${t('essai_syslog')}</button></div></div>
    <div class="carte"><h2>${t('paquet')}</h2><p class="aide">${t('paquet_aide')}</p><div class="actions"><button id="b-p">${t('telecharger')}</button></div></div></div>`;
  $('#b-sl').onclick = () => essai(() => api('PUT', '/api/v1/logs/syslog', { enabled: $('#sl-on').checked, host: lu('sl-h'), port: Number(lu('sl-p')), protocol: lu('sl-pr'), ca_pem: $('#sl-ca').value.trim() }), t('fait'));
  $('#b-st').onclick = () => essai(() => api('POST', '/api/v1/logs/syslog/test'), t('fait'));
  $('#b-p').onclick = () => telecharger('/api/v1/logs/bundle');
};

P.schema = async () => {
  const s = Date.now();
  $('#page').innerHTML = `<h1>${t('schema')}</h1><p>${t('schema_intro')}</p><div class="actions"><button class="second" id="b-r">${t('rafraichir')}</button></div>
    ${['architecture', 'liaisons', 'flux'].map(n => `<div class="schema"><img alt="${n}" src="/api/schemas/${n}.svg?langue=${langue}&amp;theme=${themeEffectif()}&amp;t=${s}"></div>`).join('')}`;
  $('#b-r').onclick = P.schema;
};

// Composant Ports commun (ports-view.js) et données générées (ports-data.js), chargés à la première visite ;
// feuille ports.css chargée par index.html (CSP style-src 'self').
const scripts = {};
const charger = src => scripts[src] ??= new Promise((ok, ko) => {
  const e = document.createElement('script'); e.src = src; e.onload = ok; e.onerror = () => ko(new Error(src)); document.head.append(e);
});
P.ports = async () => {
  const [d] = await Promise.all([api('GET', '/api/ports'), charger('/static/ports-view.js'), charger('/static/ports-data.js')]);
  const tab = (cols, lignes) => `<div class="defile"><table class="ports"><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
    <tbody>${lignes.map(l => `<tr>${l.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  $('#page').innerHTML = `<h1>${t('ports')}</h1>
    <div id="vue-ports"></div>
    <div class="carte mt20"><h2>${t('ports_ouverts')}</h2><span class="badge ok">TCP ${d.ecoutes.tcp.join(', ')}</span> <span class="badge ok">UDP ${d.ecoutes.udp.join(', ')}</span></div>
    <div class="carte" id="releve"><h2>${t('ports_releve')} <button class="second" id="b-releve">${t('rafraichir_releve')}</button></h2><p>${t('ports_releve_p')}</p><div id="releve-corps"></div></div>`;
  window.PortsView.render($('#vue-ports'), window.PORTS_DATA, langue, themeEffectif() === 'sombre' ? 'dark' : 'light');
  const releve = async () => {
    const r = await api('GET', '/api/ports/releve');
    const ecart = (l, cls, k) => l.length ? `<span class="badge ${cls}">${t(k)} : ${l.map(x => `${x.proto} ${x.port}`).join(', ')}</span>` : '';
    const ok = !r.manquants.length && !r.inattendus.length;
    $('#releve-corps').innerHTML = `<p><code>${esc(r.commande)}</code> — ${esc(new Date(r.date * 1000).toLocaleString(langue))}</p>
      <p>${ok ? `<span class="badge ok">${t('releve_conforme')}</span>` : ecart(r.manquants, 'ko', 'releve_manquants') + ' ' + ecart(r.inattendus, 'warn', 'releve_inattendus')}</p>
      ${tab([t('proto'), t('adresse_locale'), t('port'), t('processus')], r.lignes.map(x => [x.proto, x.adresse, x.port, x.processus || '—']))}`;
  };
  $('#b-releve').onclick = () => releve().catch(e => message(e.message, 'erreur'));
  releve().catch(e => message(e.message, 'erreur'));
};

// À propos : accessible sans session (lien du bandeau des BMC simulées).
P.about = async () => {
  const a = await (await fetch('/api/v1/about')).json();
  const ova = a.ova && a.ova.version ? `${esc(a.ova.version)}${a.ova.date ? ` — ${esc(t('ap_construite', a.ova.date))}` : ''}` : '—';
  $('#page').innerHTML = `<h1>${t('about')}</h1><div class="carte apropos">
    <div class="ap-tete"><span class="ap-nom">${esc(a.nom)}</span><span class="ap-version">${esc(a.version)}</span></div>
    <p>${t('ap_desc')}</p>
    <dl class="ap-infos">
      <dt>${t('ap_version')}</dt><dd>${esc(a.version)}</dd>
      <dt>${t('ap_ova')}</dt><dd>${ova}</dd>
      <dt>${t('ap_auteurs')}</dt><dd>${esc(a.auteurs[langue])}
        <blockquote class="ap-slogan"><q>${t('ap_slogan')}</q><span>${t('ap_slogan_detail')}</span></blockquote></dd>
      <dt>${t('ap_licence')}</dt><dd>${esc(a.licence)} — <a href="${esc(a.licence_url)}" target="_blank" rel="noopener">${t('ap_licence_lien')}</a></dd>
      <dt>${t('ap_source')}</dt><dd><a href="${esc(a.source_url)}">${t('ap_source_lien')}</a><div class="ap-aide">${t('ap_source_aide')}</div></dd>
    </dl><p class="ap-aide">${t('ap_non_affil')}</p></div>`;
};
function pageAProposPublique() {
  $('#app').innerHTML = `<header class="entete"><div class="produit">kbmc <small>${esc(PUB.nom || '')} · ${esc(PUB.version || '')}</small></div>
    <div class="droite">${selecteurs()}<a class="bouton" href="#/tableau">${t('connexion')}</a></div></header>
    <main class="seul"><div id="messages"></div><div id="page"></div></main>`;
  brancherSelecteurs(changementPrefs);
  return P.about();
}

// ------------------------------------------------------------------ routeur
async function rendre() {
  document.documentElement.lang = langue;
  $('#pied').textContent = t('pied');
  let [r, arg] = (location.hash.replace(/^#\//, '') || 'tableau').split('/');
  r = ALIAS[r] || r;
  if (!moi) return r === 'about' ? pageAProposPublique() : pageConnexion();
  if (moi.assistant && !ecran) { ecran = { type: 'restaurer', suite: 'machine' }; return pageConnexion(); }
  if (ecran && ['mdp_ovf', 'restaurer', 'machine', 'acces', 'sauvegarde', 'fin'].includes(ecran.type)) return pageConnexion();     // suite du premier démarrage
  const f = P[r] || P.tableau;
  squelette(P[r] ? r : 'tableau');
  try { await f(arg); } catch (e) { if (moi) $('#page').innerHTML = `<div class="message erreur">${esc(e.message)}</div>`; }
}
(async () => {
  PUB = await (await fetch('/api/v1/auth/methods')).json();
  document.title = `kbmc — ${PUB.nom}`;
  try { const r = await fetch('/api/v1/me'); if (r.ok) { moi = await r.json(); csrf = moi.csrf; } } catch (e) { moi = null; }
  window.addEventListener('hashchange', rendre);
  rendre();
})();
