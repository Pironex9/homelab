# December Fleet Update: VPS, Docker Engines and a Host Reboot

**Date:** 2026-12-30
**Hosts:** the VPS, pve (192.168.0.109) and all eleven LXCs

## Status: done, one physical fix needed

A wave of attacks on Slovak and Czech organisations was the reason to run this now. [45 - Fleet-Wide Package Updates](./45_Fleet_Wide_Package_Updates.md) covers the package procedure and still holds. This page covers what that run did not have: the VPS, the Docker engines on every host, and a planned reboot of the hypervisor.

Two things went wrong. The Immich database did not start after the Docker upgrade, and a USB data disk was missing after the host reboot. Neither lost data.

| | Before | After |
|---|---|---|
| pve-manager / running kernel | 9.2.11 / 7.0.14-3 | 9.3.1 / 7.0.14-37 |
| VPS kernel | 6.8.0-106 | 6.8.0-163 |
| Docker, VPS | 29.3.0 | 29.10.2 |
| Docker, LXC 100 / 106 / 113 | 29.7.2 | 29.10.2 |
| Docker, LXC 105 (Alpine) | 29.5.3 | 29.9.3 |
| AdGuard Home | 0.107.79 | 1.0.3 |
| Caddy, LXC 110 | 2.11.4 | 2.11.9 |
| n8n | 2.14.2 | 2.50.22 |

Major versions that migrate a database (Komodo 2.4, Pocket ID 3) and the Alpine 3.25 release were left for separate sessions.

## Order

1. Same-day `vzdump` of every guest that would change, plus copies of what `vzdump` does not reach (next section).
2. OS packages in the guests, then the Docker engine as a separate step.
3. VPS packages, engine, then its reboot. Public sites were down for about 40 seconds.
4. The hypervisor's `dist-upgrade`, detached from the SSH session.
5. A snapshot of the working state: container states, 37 `.lan` and 13 public HTTP codes.
6. The host reboot, last, because it also ends the session doing the work.

The snapshot in step 5 is what made the check after the reboot a comparison instead of a feeling.

### What vzdump does not contain

- **Bind mounts.** Immich's Postgres data sits on `/mnt/storage`, outside the LXC 100 backup. It was copied cold, with the database stopped, and compared with `diff -rq`.
- **The VPS.** Its Pangolin and Uptime Kuma databases were copied with SQLite's backup API and checked with `integrity_check`.
- **The hypervisor itself.** `/etc` and `/var/lib/pve-cluster/config.db` were saved separately.

### Stopping containers before an engine upgrade

Applications first, databases last, with `docker stop -t 60`. Exit codes need reading, not just comparing with zero:

| Code | Meaning here |
|---|---|
| 0 | clean stop |
| 143 | ended by SIGTERM, normal for many images |
| 1 or 2 | Pangolin (an npm wrapper) and ntfy end this way on SIGTERM |
| 137 | killed. Look at `OOMKilled` and the database log before going on |

## Problem 1: Immich Postgres, permission denied

After the engine upgrade on LXC 100, `immich_postgres` restarted in a loop:

```
find: '/var/lib/postgresql/data': Permission denied
```

The data directory is mode 0700, owned by uid 999, on MergerFS. The image starts as root and drops to uid 999 later. Root inside an unprivileged LXC could not traverse that directory, uid 999 could. The same image had started on the same mount two months earlier, and why it worked then is not known.

The fix is to start as the owner from the beginning:

```yaml
  database:
    container_name: immich_postgres
    user: "999:999"
```

It has to be in the repository's compose file. A local override works until Komodo next recreates the stack. After the host reboot the database came up on the first try.

## Problem 2: a USB disk missing after the reboot

The host was back in about two and a half minutes. All guests were running and every HTTP code matched the snapshot, but disk3 was missing:

```
usb 2-2: device not accepting address 5, error -62
usb usb2-port2: unable to enumerate USB device
```

This is the disk from [54 - The Reboot That Looked Like a Hang](./54_The_Reboot_That_Looked_Like_A_Hang.md). In October it stopped the boot in emergency mode. This time `nofail` let the host start without it.

Power-cycling only that port from software, for 8 and then 25 seconds, did not help:

```bash
P=/sys/bus/usb/devices/usb2/2-0:1.0/usb2-port2
echo 1 > $P/disable; sleep 25; echo 0 > $P/disable
```

Unplugging the disk and plugging it back in did. `disk3-watchdog` then mounted it and started `nfs-server`, which depends on that mount, within a minute. MergerFS picked the branch up without a remount.

SMART is clean, so the USB-SATA adapter is the suspect. That is a guess, and replacing the adapter is the test.

## Before rebooting the host

- **Check what other sessions are doing.** A manual backup sync to the desktop had been running for more than two and a half hours when the updates finished. The reboot waited for it.
- **Let the timer check again.** The reboot ran from a one-shot timer, and its script refused to go on while a copy, backup or package job was running:

```bash
systemd-run --unit=planned-reboot --on-calendar='2026-12-30 21:33:00' /root/planned-reboot.sh
```

- **Expect DNS to go down too.** AdGuard runs on this host, so the LAN has no name resolution until it is back.

## Pangolin and Newt hardening, same evening

- **Newt no longer runs as root**, and its secret is out of the process list and the unit file. The unit is in [the VPS setup guide](../vps/01_Hetzner_VPS_Pangolin_Jellyfin_Setup.md#create-systemd-service).
- **HSTS** is sent for every public host from one Traefik entrypoint middleware. See [the security guide](../vps/02_Security_Configuration_Guide.md#hsts-http-strict-transport-security).
- **GeoIP database** replaced. It was almost a year old, and 125 of 2,021 logged addresses changed country. Nothing refreshes it automatically.
- **Request log** kept for 30 days instead of 14. **`config.yml`, `key` and the database** are readable by root only.
- **MCP server.** Pangolin serves one by default at `/api/v1/integration/mcp` on the dashboard domain. It refuses anonymous calls and is now registered in Claude Code. On a host without a browser, `claude mcp login pangolin --no-browser` prints the sign-in link.

!!! warning "`newt --help` prints the live secret"

    Newt shows its configured values as the defaults in its help text, secret included. Run as root on a configured host, that puts the secret in the terminal, and in any log of it. It happened here, and the secret was rotated the same evening. The old one now gets `Secret is incorrect`.

## Takeaways

- **Test a database container's start after an engine upgrade, not only its stop.** The shutdown was clean and the start still failed.
- **A fix outside the repository is not finished.** The next redeploy removes it.
- **`nofail` was worth it.** The same fault cost a boot in October and one unplugged cable in December.
