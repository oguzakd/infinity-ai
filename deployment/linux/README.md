# Ubuntu 24.04 deployment files

These scripts prepare a single-worker, loopback-only FastAPI service. They do not connect to a remote host, publish a release, open firewall ports, install Caddy, migrate or seed an existing DB, or change DNS. Review [the operator guide](../../docs/DEPLOYMENT_LINUX.md) before running any privileged command.

The service runs as the dedicated `infinity-ai` user. Release code is root-owned and read-only at runtime; configuration is `/etc/infinity-ai/backend.env`; mutable SQLite and private reports are under `/var/lib/infinity-ai`; backups are under `/var/backups/infinity-ai`; Flutter Web releases are under `/var/www/infinity-ai/releases` with an atomic `current` symlink.
