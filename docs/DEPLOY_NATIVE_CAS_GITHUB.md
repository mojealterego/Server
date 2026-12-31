# GitHub deployment — Native CAS VPS

Deployment is performed by `.github/workflows/deploy-native-cas.yml`.

Configure these GitHub **Environment `production` secrets**:

- `VPS_HOST` — VPS IPv4/hostname;
- `VPS_USER` — SSH user with passwordless `sudo`;
- `VPS_SSH_PRIVATE_KEY` — dedicated deployment key, never committed;
- `VPS_KNOWN_HOSTS` — pre-verified host-key lines collected independently.

Workflow inputs provide the domain, ACME email, data mount, separate backup
mount and port. It refuses equal data/backup paths, invalid paths/ports and
missing host-key material. The provisioning script installs the service
account, ACME certificate, UFW rules, systemd unit, Ed25519 receipt key and
rotating SHA-256 verified backups.

Before running it, mount two separate filesystems, create the DNS record and
allow SSH plus the selected CAS port. Secrets never enter the repository.

