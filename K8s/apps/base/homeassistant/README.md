# Home Assistant

Home Assistant runs on `k8s-talos-2` and listens at <http://192.168.15.15:8123>.
It uses host networking to reach Home 2 devices and receive LAN discovery traffic.
The `homeassistant/config` local-path claim holds the complete `/config` directory,
including Home Assistant settings, history, and the Zigbee device database.
Back up the claim before node maintenance or storage changes. Flux pruning is
disabled for the claim and namespace. Deleting either manually can remove the
underlying data.

## Zigbee

The Sonoff coordinator (`10c4:ea60`) is passed through from `pve-2` to the
`Talos-2` VM (150) as `usb0`. The Talos overlay mounts the resulting
`/dev/ttyUSB0` character device at the same path inside Home Assistant. If the
pod cannot mount the device, check USB passthrough and the Talos device path.
If another USB serial adapter is added, confirm which path belongs to the
coordinator before restarting Home Assistant.

## Rollback to Docker-2

Scale the Talos Deployment to zero through Flux and wait for its pod to exit.
If retaining changes made since cutover, copy the stopped workload's complete
`/config` back to `/Apps/HomeAssistant` on Docker-2 after backing up the original
directory. Move the coordinator back to `usb0` on VM 101 and confirm that the
Docker VM exposes it as `/dev/ttyUSB-zigbee`.

Restore the Home Assistant app declaration in the [PVE-2 Docker playbook](../../../../Ansible/playbooks/pve-2-docker-apps.yml)
before starting the Compose stack. Restore its PVE-2 change detection entry
if future deploys should run through the [Docker workflow](../../../../.github/workflows/docker-deploy-ansible.yml).
