# tools/fleet

Fleet-wide daemons and orchestration for a small Rail compute fleet
(Macs and a Raspberry Pi).

## Fleet agents: two targets, not two versions

Each file is the agent for one platform. None replaces another.

| File | Runs on | Why it exists |
|---|---|---|
| `fleet_agent_v3.rail` | The Macs (launchd `com.ledatic.fleet`, binary `~/.fleet/fleet_agent_v3`) | Direct TCP control plane, current. |
| `fleet_agent.rail` (v2, CGI handler) | The Pi | v3 cannot be built on the Pi (cross-compile duplicate symbols, too little RAM). Security fixes made to v3 must be ported here by hand, as 710cd72 was. |

## tb_autojoin: walk-away Thunderbolt bridge reconciler

`tb_autojoin.sh` + `com.ledatic.tb_autojoin.plist.example`.

Runs as root under launchd every 30 s on each TB-cabled node. Enumerates
`en<N>` interfaces, classifies each as a real TB peer or a stub (USB-C
Ethernet dongle, Apple's shadow adapters), and reconciles `bridge0`:

- Ensures `bridge0` exists with the node's IP from `~/.fleet/tb-ip`
- Adds any real peer not yet in `bridge0`
- Removes any stale member that isn't a real peer
- Toggles the Thunderbolt Bridge service if `bridge0` is `inactive`
  but real peers are present

Plug a cable: the fabric self-joins within 30 s. Unplug: the stub is cleaned
within 30 s. Walk-away.

### Install (per node)

```bash
echo "10.42.0.X" > ~/.fleet/tb-ip           # one address per node on the bridge subnet
# the example names /Users/YOU/projects/rail: point it at this checkout first
sed "s|/Users/YOU/projects/rail|$PWD|" tools/fleet/com.ledatic.tb_autojoin.plist.example \
  | sudo tee /Library/LaunchDaemons/com.ledatic.tb_autojoin.plist >/dev/null
sudo chown root:wheel /Library/LaunchDaemons/com.ledatic.tb_autojoin.plist
sudo chmod 644        /Library/LaunchDaemons/com.ledatic.tb_autojoin.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.ledatic.tb_autojoin.plist
```

Immediate dry-run (before installing the plist) to confirm idempotence:

```bash
sudo bash tools/fleet/tb_autojoin.sh
sudo bash tools/fleet/tb_autojoin.sh    # second pass should be a no-op
tail -20 /var/log/tb_autojoin.log
```

### Opt out

```bash
rm ~/.fleet/tb-ip                       # next pass logs no-ip-configured, exits
```

### Uninstall

```bash
sudo launchctl bootout system/com.ledatic.tb_autojoin
sudo rm /Library/LaunchDaemons/com.ledatic.tb_autojoin.plist
```

### Observe

- `/var/log/tb_autojoin.log`: one line per interface classified +
  summary line per pass (rotated at 1 MiB to `.prev`)
- `/var/log/tb_autojoin.launchd.out|.err`: launchd-captured stdio
  (should stay empty)
- `sudo launchctl print system/com.ledatic.tb_autojoin`: launchd state
