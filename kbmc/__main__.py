"""Ligne de commande de kbmc.

  python3 -m kbmc serve                       service (administration + BMC simulées)
  python3 -m kbmc firstboot                   premier démarrage de l'appliance (propriétés OVF, fichier de configuration)
  python3 -m kbmc hash-password               empreinte scrypt d'un mot de passe (champ admin.password_hash)
  python3 -m kbmc check-config FICHIER        valide un fichier de configuration (format kbmc-config)
  python3 -m kbmc schema                      schéma JSON du fichier de configuration
  python3 -m kbmc ctl …                       commandes de console (installées dans l'appliance : /usr/sbin/kbmc-ctl)
"""
import getpass
import json
import sys


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else 'serve'
    if cmd == 'serve':
        from .server import lancer
        lancer()
    elif cmd == 'firstboot':
        from .firstboot import principal
        sys.exit(principal(a[1:]))
    elif cmd == 'hash-password':
        from .crypto import hash_password, password_policy
        m = getpass.getpass('Mot de passe : ')
        if getpass.getpass('Confirmation : ') != m:
            sys.exit('les deux saisies diffèrent')
        p = password_policy(m)
        if p:
            sys.exit(p)
        print(hash_password(m))
    elif cmd == 'check-config':
        from . import configfile as cf
        if len(a) < 2:
            sys.exit('usage : kbmc check-config FICHIER')
        try:
            c = cf.load(open(a[1], encoding='utf-8').read())
        except (OSError, cf.ConfigError) as e:
            sys.exit(f'invalide : {e}')
        print(f'valide : {len(c.hypervisors)} hyperviseur(s), {len(c.bmcs)} BMC simulée(s)')
    elif cmd == 'ctl':
        from .ctl import main as ctl
        sys.exit(ctl(a[1:]))
    elif cmd == 'schema':
        from . import configfile as cf
        print(json.dumps(cf.json_schema(), indent=2, ensure_ascii=False))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
