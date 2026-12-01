# Mobile FTPS (explicit opt-in)

To install the optional loopback FTPS adapter and start the unified stack, run:

    bash termux/install-termux.sh --start --with-ftps

Later: `python termux/omega_node.py run --with-ftps`.

FTPS uses 127.0.0.1:2121, passive ports 50000–50007, account omega-ftps, an interactive separate password, TLS >=1.2 and required control/data encryption. It shares the existing SFTP/WebDAV data directory, not the SMB-specific shares or model directory. Use explicit FTPS, passive mode, and trust only the generated certificate at ~/omega-node/ftps-tls/cert.pem (or the configured root). The private key must never be copied to clients. A certificate expires after 365 days; planned offline rotation is required. All local services share one Android UID; this is not multi-tenant isolation.

The adapter uses pyftpdlib and PyOpenSSL pinned to PyPI artifact hashes; native cryptography comes from Termux. If setuptools is missing it is installed with a pinned wheel hash. Package installation and live TLS transfer have not run on the target device. The launcher refuses readiness if the local FTPS probe fails. No plaintext FTP or public exposure. The existing base profile is unchanged when --with-ftps is absent.

References: https://pyftpdlib.readthedocs.io/en/latest/tutorial.html , https://pypi.org/project/pyftpdlib/ , https://pypi.org/project/pyOpenSSL/ .

# Integrated mobile startup

As of MOBILE-SMB-02, use the existing supervisor instead of launching Samba separately:

    bash termux/install-termux.sh --start

On an already initialized checkout with Samba installed:

    python termux/omega_node.py run

In another Termux session:

    python termux/omega_node.py status

This starts authenticated SMB on 127.0.0.1:1445 after its mandatory live probe, then key-only SFTP on 2022 and authenticated WebDAV on 8081. For optional model inference, supply the existing --model and (when applicable) --mmproj flags. Use --without-smb to opt out. For private LAN only, explicitly supply --allow-lan --smb-bind with the actual assigned private IPv4; SFTP uses its separate --sftp-bind. Pass the same bind/port to status. Status tests TCP only. Stop with Ctrl-C; do not start a second standalone Samba process. SMB failure stops the stack and requires an interactive restart; there is no password persistence in argv or automatic restart. Existing SMB writable shares remain separate from SFTP/WebDAV data. No automatic migration or cloud activation.

The local focused tests passed with simulated protocol boundaries; S24 Ultra execution and full repository regression remain unverified.

---

Historical standalone instructions follow (use for troubleshooting only; do not run concurrently with the integrated supervisor).

# Mobile SMB — native Termux (2026-11-30)

Install official Termux packages on Android, no root, no VPS:

    pkg update
    pkg install python git samba
    termux-setup-storage

After granting storage access, clone the repository into Termux home (or update existing checkout).

    git clone --branch main https://github.com/mojealterego/Server.git
    cd Server
    python termux/mobile_smb.py

The existing shared folder 1.GGUF-UNCENSORED must exist. The script does not move or modify model weights. Enter a unique 16–128 character alphanumeric password twice in the terminal; use the username printed after the successful local wire probe. Each start sets the same account password to the supplied value. Do not paste passwords in chat. Keep the session open. Ctrl-C stops the managed process.

Default endpoint: 127.0.0.1:1445. For another trusted client, an explicitly assigned private LAN/VPN IPv4 may be selected with --bind and --allow-network. Do not expose the port to the Internet. Client must accept a custom TCP port and the required protection.

Shares: omega-compat (SMB2 signing), omega-secure (SMB3 encryption), omega-models (SMB3 encryption, read-only model directory). Writable shares reside under ~/.omega-mobile-smb. They are not shared with the Docker variant. All shares use one Termux UID/account; no tenant isolation. Existing SFTP/WebDAV supervisor remains independent. This is not a combined installer. No Android background persistence guarantee.

Official package source: https://github.com/termux/termux-packages/tree/master/packages/samba . Termux build disables several VFS modules and ACL support, so the VPS configuration cannot simply be copied. Install only from the official repository and verify package security updates before network exposure.

Local evidence: nine unittest cases passed on Python 3.13.5, compileall passed. Controlled client adapter tests, not actual SMB. Android hardware, Samba configuration parsing and actual wire tests NOT_RUN here. The mobile command itself performs a live probe before printing PASS; failure stops the managed Samba process. A failed model write-denial probe may leave a randomly named empty test directory requiring inspection. Do not claim production certification.
