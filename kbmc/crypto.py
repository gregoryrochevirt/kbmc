"""Primitives : hash de mot de passe (scrypt), TOTP, chiffrement au repos (clé maître de l'appliance), certificats."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import ipaddress
import os
import secrets
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


# --------------------------------------------------------------------------------------------- mots de passe
def hash_password(mdp: str, salt: bytes | None = None) -> str:
    """Format « scrypt$15$8$1$<sel b64>$<hash b64> » (N=2^15, r=8, p=1, 32 octets)."""
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(mdp.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 << 20, dklen=32)
    return f'scrypt$15$8$1${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}'


def check_password(mdp: str, h: str | None) -> bool:
    if not h:
        return False
    try:
        algo, n, r, p, salt, attendu = h.split('$')
        if algo != 'scrypt':
            return False
        calc = hashlib.scrypt(mdp.encode(), salt=base64.b64decode(salt), n=2 ** int(n), r=int(r), p=int(p),
                              maxmem=128 << 20, dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, base64.b64decode(attendu))


def password_policy(mdp: str) -> str | None:
    """Mot de passe de l'administrateur de l'appliance : 12 caractères minimum."""
    if len(mdp) < 12:
        return 'Mot de passe : 12 caractères minimum.'
    if len(mdp) > 256:
        return 'Mot de passe : 256 caractères maximum.'
    return None


def random_password(n: int = 16) -> str:
    """Mot de passe de compte de BMC (≤ 20 caractères, sans caractère ambigu ni spécial de shell)."""
    alpha = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    while True:
        s = ''.join(secrets.choice(alpha) for _ in range(n))
        if any(c.isdigit() for c in s) and any(c.isupper() for c in s) and any(c.islower() for c in s):
            return s


# --------------------------------------------------------------------------------------------- TOTP (RFC 6238)
def totp_secret() -> str:
    return base64.b32encode(os.urandom(20)).decode().rstrip('=')


def totp_code(secret: str, t: float | None = None, pas: int = 30) -> str:
    cle = base64.b32decode(secret + '=' * (-len(secret) % 8))
    c = int((t if t is not None else time.time()) // pas)
    h = hmac.new(cle, c.to_bytes(8, 'big'), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    v = (int.from_bytes(h[o:o + 4], 'big') & 0x7FFFFFFF) % 1_000_000
    return f'{v:06d}'


def totp_check(secret: str, code: str, derive: int = 1) -> bool:
    code = (code or '').strip().replace(' ', '')
    if not code.isdigit() or len(code) != 6:
        return False
    t = time.time()
    return any(hmac.compare_digest(totp_code(secret, t + 30 * d), code) for d in range(-derive, derive + 1))


def totp_uri(secret: str, compte: str, hote: str) -> str:
    """URI otpauth commune aux appliances : otpauth://totp/kbmc (<hôte>):<compte>?secret=…&issuer=kbmc&…"""
    from urllib.parse import quote
    return (f'otpauth://totp/{quote(f"kbmc ({hote}):{compte}")}?secret={secret}&issuer=kbmc'
            '&algorithm=SHA1&digits=6&period=30')


def qr_svg(donnees: str) -> str:
    """QR code SVG généré côté serveur (paquet Debian python3-qrcode) ; bibliothèque absente = erreur explicite,
    jamais un écran sans QR code."""
    import io

    import qrcode
    import qrcode.image.svg
    img = qrcode.make(donnees, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    b = io.BytesIO()
    img.save(b)
    t = b.getvalue().decode()
    return t[t.index('<svg'):]


# --------------------------------------------------------------------------------------------- chiffrement au repos
class Coffre:
    """Chiffre les secrets stockés dans la base avec la clé maître de l'appliance (fichier 0600, 32 octets)."""

    def __init__(self, chemin: str):
        self.chemin = chemin
        if not os.path.exists(chemin):
            os.makedirs(os.path.dirname(chemin), exist_ok=True)
            fd = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(os.urandom(32))
        with open(chemin, 'rb') as f:
            self._cle = f.read()
        if len(self._cle) != 32:
            raise RuntimeError(f'clé maître {chemin} invalide')

    def chiffrer(self, texte: str, aad: str) -> str:
        n = os.urandom(12)
        return base64.b64encode(n + AESGCM(self._cle).encrypt(n, texte.encode(), aad.encode())).decode()

    def dechiffrer(self, blob: str, aad: str) -> str:
        b = base64.b64decode(blob)
        return AESGCM(self._cle).decrypt(b[:12], b[12:], aad.encode()).decode()

    def signer(self, donnees: bytes) -> str:
        return base64.urlsafe_b64encode(hmac.new(self._cle, b'sig:' + donnees, hashlib.sha256).digest()).decode()


# --------------------------------------------------------------------------------------------- certificats
def certificat_autosigne(cn: str, ip: str | None = None, dns: list[str] | None = None, jours: int = 3650,
                         organisation: str = 'kbmc simulated BMC', rsa_bits: int | None = 2048) -> tuple[str, str]:
    """(certificat PEM, clé privée PEM). RSA 2048 par défaut (clients anciens), sinon ECDSA P-256."""
    k = rsa.generate_private_key(public_exponent=65537, key_size=rsa_bits) if rsa_bits else \
        ec.generate_private_key(ec.SECP256R1())
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn[:64]),
                     x509.NameAttribute(NameOID.ORGANIZATION_NAME, organisation)])
    san = [x509.DNSName(d) for d in (dns or [])]
    if ip:
        san.append(x509.IPAddress(ipaddress.ip_address(ip)))
    t = dt.datetime.now(dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(t - dt.timedelta(minutes=5))
         .not_valid_after(t + dt.timedelta(days=jours))
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False))
    if san:
        b = b.add_extension(x509.SubjectAlternativeName(san), critical=False)
    c = b.sign(k, hashes.SHA256())
    return (c.public_bytes(serialization.Encoding.PEM).decode(),
            k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode())


def infos_certificat(pem: str) -> dict:
    c = x509.load_pem_x509_certificate(pem.encode())
    der = c.public_bytes(serialization.Encoding.DER)
    h = hashlib.sha256(der).hexdigest().upper()
    try:
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        noms = [str(x.value) for x in san]
    except x509.ExtensionNotFound:
        noms = []
    return {'sujet': c.subject.rfc4514_string(), 'emetteur': c.issuer.rfc4514_string(),
            'debut': c.not_valid_before_utc.isoformat(), 'fin': c.not_valid_after_utc.isoformat(),
            'serie': format(c.serial_number, 'X'), 'san': noms,
            'empreinte_sha256': ':'.join(h[i:i + 2] for i in range(0, 64, 2))}


def verifier_paire(cert_pem: str, cle_pem: str) -> None:
    """Lève ValueError si la clé ne correspond pas au certificat."""
    c = x509.load_pem_x509_certificate(cert_pem.encode())
    k = serialization.load_pem_private_key(cle_pem.encode(), password=None)
    pub = lambda x: x.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)  # noqa: E731
    if pub(c.public_key()) != pub(k.public_key()):
        raise ValueError('la clé privée ne correspond pas au certificat')


def nouveau_jeton() -> str:
    """Jeton d'API : « kbmc_ » + 40 caractères aléatoires ; seule son empreinte est gardée."""
    return 'kbmc_' + secrets.token_urlsafe(30)


def empreinte_jeton(valeur: str) -> str:
    return hashlib.sha256(valeur.encode()).hexdigest()
