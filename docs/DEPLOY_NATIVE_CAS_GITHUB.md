# GitHub deployment — Native CAS VPS

Deployment is performed by `.github/workflows/deploy-native-cas.yml`.

Configure these GitHub **Environment `production` secrets**:

- `VPS_HOST` — VPS IPv4/hostname;
- `VPS_USER` — SSH user with passwordless `sudo`;
- `VPS_SSH_PRIVATE_KEY` — dedicated deployment key, never committed;
- `VPS_KNOWN_HOSTS` — pre-verified host-key lines collected independently.

Workflow inputs provide the domain, ACME email, ACME staging flag, SSH port, data mount, separate backup
mount and CAS port. deploy/validate_acme_inputs.py rejects literal IPs, malformed DNS labels,
invalid email addresses, traversal paths, equal roots and invalid ports. The workflow refuses
missing host-key material and verifies both filesystem mounts before any mutation. The provisioning script installs the service
account, ACME certificate, UFW rules, systemd unit, Ed25519 receipt key and
rotating SHA-256 verified backups.

Before running it, mount two separate filesystems, create the DNS record and
allow SSH plus the selected CAS port. Secrets never enter the repository.


## ACME operating modes

Use acme_staging=true for a rehearsal. Certbot then uses the Let's Encrypt
staging hierarchy and the certificate must not be used by production clients.
Set it to false only after DNS, firewall, SSH, both mounts and the email have
been verified. The workflow never prints the private key or the ACME account
credentials.

After provisioning, omega-native-cas-backup.timer runs hourly and stores
SHA-256 verified archives on the separate backup mount.

The VPS firewall must permit TCP/80 for ACME HTTP-01 issuance and renewal; the provisioning script adds this rule together with the CAS port.
