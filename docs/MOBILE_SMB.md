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
