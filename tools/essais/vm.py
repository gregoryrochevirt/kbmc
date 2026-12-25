#!/usr/bin/env python3
"""VM de test du lab kbmc (« serveurs » pilotés par les BMC simulées) : création, état, suppression.

Garde-fou : noms commençant par KBMC_ESSAI_PREFIXE seulement, sur l'hôte KBMC_ESSAI_HOTE seulement. Identifiants
vCenter et périmètre lus dans l'environnement (KBMC_VC_HOST, KBMC_VC_USER, KBMC_VC_PASSWORD, KBMC_ESSAI_HOTE,
KBMC_ESSAI_DATASTORE, KBMC_ESSAI_RESEAU, KBMC_ESSAI_PREFIXE ; fichier .local/vc.env, non versionné).

  vm.py creer <nom> [--cpu 2] [--ram 4096] [--disque 40] [--firmware efi|bios] [--invite debian12_64Guest]
  vm.py etat <nom> | eteindre <nom> | allumer <nom> | supprimer <nom> | lister
  vm.py deployer-ova <fichier.ova> <nom> [--prop cle=valeur ...]   (propriétés OVF kbmc.*, VM allumée ensuite)
"""
import argparse
import os
import ssl
import sys
import tarfile
import threading
import time
import urllib.request

from pyVim.connect import SmartConnect
from pyVim.task import WaitForTask
from pyVmomi import vim

HOTE = os.environ.get('KBMC_ESSAI_HOTE', '')                 # hôte ESXi (nom dans l'inventaire vCenter)
DS = os.environ.get('KBMC_ESSAI_DATASTORE', '')               # datastore des VM de test
RESEAU = os.environ.get('KBMC_ESSAI_RESEAU', 'VM Network')    # groupe de ports
PREFIXE = os.environ.get('KBMC_ESSAI_PREFIXE', 'kbmc-essai-')  # seules VM que l'outil touche


def connecter():
    return SmartConnect(host=os.environ['KBMC_VC_HOST'], user=os.environ['KBMC_VC_USER'],
                        pwd=os.environ['KBMC_VC_PASSWORD'], sslContext=ssl._create_unverified_context())


def garde(nom):
    if not HOTE or not DS:
        sys.exit('KBMC_ESSAI_HOTE et KBMC_ESSAI_DATASTORE attendus')
    if not nom.startswith(PREFIXE) or nom != nom.lower():
        sys.exit(f'refusé : {nom} ({PREFIXE}* en minuscules seulement)')


def trouver(c, nom):
    v = c.viewManager.CreateContainerView(c.rootFolder, [vim.VirtualMachine], True)
    for x in v.view:
        if x.name == nom:
            if x.runtime.host.name != HOTE:
                sys.exit(f'refusé : {nom} n\'est pas sur {HOTE}')
            return x
    return None


def creer(c, a):
    garde(a.nom)
    if trouver(c, a.nom):
        sys.exit('existe déjà')
    h = next(x for x in c.viewManager.CreateContainerView(c.rootFolder, [vim.HostSystem], True).view
             if x.name == HOTE)
    dc = h.parent
    while not isinstance(dc, vim.Datacenter):
        dc = dc.parent
    net = next(n for n in h.network if n.name == RESEAU)
    if isinstance(net, vim.dvs.DistributedVirtualPortgroup):
        back = vim.vm.device.VirtualEthernetCard.DistributedVirtualPortBackingInfo(
            port=vim.dvs.PortConnection(portgroupKey=net.key, switchUuid=net.config.distributedVirtualSwitch.uuid))
    else:
        back = vim.vm.device.VirtualEthernetCard.NetworkBackingInfo(deviceName=RESEAU, network=net)
    dev = [
        vim.vm.device.VirtualDeviceSpec(operation='add', device=vim.vm.device.ParaVirtualSCSIController(
            key=1000, busNumber=0, sharedBus='noSharing')),
        vim.vm.device.VirtualDeviceSpec(operation='add', fileOperation='create', device=vim.vm.device.VirtualDisk(
            key=-2, controllerKey=1000, unitNumber=0, capacityInKB=a.disque * 1024 * 1024,
            backing=vim.vm.device.VirtualDisk.FlatVer2BackingInfo(diskMode='persistent', thinProvisioned=True))),
        vim.vm.device.VirtualDeviceSpec(operation='add', device=vim.vm.device.VirtualAHCIController(
            key=15000, busNumber=0)),
        vim.vm.device.VirtualDeviceSpec(operation='add', device=vim.vm.device.VirtualCdrom(
            key=-3, controllerKey=15000, unitNumber=0,
            backing=vim.vm.device.VirtualCdrom.RemotePassthroughBackingInfo(deviceName='', exclusive=False),
            connectable=vim.vm.device.VirtualDevice.ConnectInfo(startConnected=False, connected=False,
                                                                allowGuestControl=True))),
        vim.vm.device.VirtualDeviceSpec(operation='add', device=vim.vm.device.VirtualVmxnet3(
            key=-4, backing=back, addressType='generated',
            connectable=vim.vm.device.VirtualDevice.ConnectInfo(startConnected=True, connected=True))),
    ]
    spec = vim.vm.ConfigSpec(name=a.nom, numCPUs=a.cpu, memoryMB=a.ram, guestId=a.invite, firmware=a.firmware,
                             files=vim.vm.FileInfo(vmPathName=f'[{DS}]'), deviceChange=dev,
                             nestedHVEnabled=a.hv, annotation='Lab kbmc : serveur piloté par une BMC simulée')
    if a.firmware == 'efi':
        spec.bootOptions = vim.vm.BootOptions(efiSecureBootEnabled=False)
    WaitForTask(dc.vmFolder.CreateVM_Task(config=spec, pool=h.parent.resourcePool, host=h))
    v = trouver(c, a.nom)
    print(v._moId, v.name, v.config.uuid)


def deployer_ova(c, a):
    garde(a.nom)
    if trouver(c, a.nom):
        sys.exit('existe déjà')
    h = next(x for x in c.viewManager.CreateContainerView(c.rootFolder, [vim.HostSystem], True).view
             if x.name == HOTE)
    dc = h.parent
    while not isinstance(dc, vim.Datacenter):
        dc = dc.parent
    ds = next(d for d in h.datastore if d.name == DS)
    net = next(n for n in h.network if n.name == RESEAU)
    tar = tarfile.open(a.ova)
    ovf_nom = next(m.name for m in tar.getmembers() if m.name.endswith('.ovf'))
    descr = tar.extractfile(ovf_nom).read().decode()
    props = [vim.KeyValue(key=k, value=v) for k, v in (x.split('=', 1) for x in a.prop)]
    params = vim.OvfManager.CreateImportSpecParams(
        entityName=a.nom, diskProvisioning='thin', propertyMapping=props,
        networkMapping=[vim.OvfManager.NetworkMapping(name='VM Network', network=net)])
    om = c.ovfManager
    r = om.CreateImportSpec(descr, h.parent.resourcePool, ds, params)
    if r.error:
        sys.exit('; '.join(e.localizedMessage for e in r.error))
    lease = h.parent.resourcePool.ImportVApp(r.importSpec, dc.vmFolder, h)
    while lease.state == vim.HttpNfcLease.State.initializing:
        time.sleep(1)
    if lease.state != vim.HttpNfcLease.State.ready:
        sys.exit(f'bail : {lease.state} {lease.error}')
    total = sum(fi.size for fi in r.fileItem)
    fait = [0]

    def progression():
        while lease.state == vim.HttpNfcLease.State.ready and fait[0] < total:
            lease.HttpNfcLeaseProgress(int(fait[0] * 100 / total))
            time.sleep(5)
    threading.Thread(target=progression, daemon=True).start()
    ctx = ssl._create_unverified_context()
    for fi in r.fileItem:
        url = next(d.url for d in lease.info.deviceUrl if d.importKey == fi.deviceId).replace('*', HOTE)
        f = tar.extractfile(fi.path)

        class Flux:
            def read(self, n=-1):
                b = f.read(1 << 20 if n < 0 else n)
                fait[0] += len(b)
                return b
        req = urllib.request.Request(url, data=Flux(), method='POST', headers={
            'Content-Type': 'application/x-vnd.vmware-streamVmdk', 'Content-Length': str(fi.size)})
        urllib.request.urlopen(req, context=ctx).read()
    lease.HttpNfcLeaseComplete()
    v = trouver(c, a.nom)
    WaitForTask(v.PowerOnVM_Task())
    print(v._moId, v.name, 'allumée')


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest='cmd', required=True)
    cr = s.add_parser('creer')
    cr.add_argument('nom')
    cr.add_argument('--cpu', type=int, default=2)
    cr.add_argument('--ram', type=int, default=4096)
    cr.add_argument('--disque', type=int, default=40)
    cr.add_argument('--firmware', choices=('efi', 'bios'), default='efi')
    cr.add_argument('--invite', default='debian12_64Guest')
    cr.add_argument('--hv', action='store_true', help='virtualisation imbriquée (ESXi invité)')
    d = s.add_parser('deployer-ova')
    d.add_argument('ova')
    d.add_argument('nom')
    d.add_argument('--prop', action='append', default=[])
    for n in ('etat', 'eteindre', 'allumer', 'supprimer'):
        s.add_parser(n).add_argument('nom')
    s.add_parser('lister')
    a = p.parse_args()
    c = connecter().content
    if a.cmd == 'creer':
        return creer(c, a)
    if a.cmd == 'deployer-ova':
        return deployer_ova(c, a)
    if a.cmd == 'lister':
        for x in c.viewManager.CreateContainerView(c.rootFolder, [vim.VirtualMachine], True).view:
            if x.name.startswith(PREFIXE):
                print(x.name, x._moId, x.runtime.powerState, x.runtime.host.name)
        return
    garde(a.nom)
    v = trouver(c, a.nom)
    if v is None:
        sys.exit('introuvable')
    if a.cmd == 'etat':
        print(v.name, v.runtime.powerState, v.config.firmware, [d.deviceInfo.label for d in v.config.hardware.device])
    elif a.cmd == 'eteindre':
        if v.runtime.powerState == 'poweredOn':
            WaitForTask(v.PowerOffVM_Task())
        print('éteinte')
    elif a.cmd == 'allumer':
        if v.runtime.powerState != 'poweredOn':
            WaitForTask(v.PowerOnVM_Task())
        print('allumée')
    elif a.cmd == 'supprimer':
        if v.runtime.powerState == 'poweredOn':
            WaitForTask(v.PowerOffVM_Task())
        WaitForTask(v.Destroy_Task())
        print('supprimée')


if __name__ == '__main__':
    main()
